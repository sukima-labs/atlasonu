#!/usr/bin/env python3
"""Preguntar a los documentos (fase 4): respuesta redactada por IA, solo con párrafos de la ONU y con su cita.

1. Busca los párrafos más pertinentes en el índice de texto completo (palabras + significado, texto_completo.py).
2. Se los pasa a una cadena de motores locales de CLI —Codex CLI primero y Gemini vía Antigravity CLI (`agy`) como
   respaldo— con la orden de responder SOLO con esos extractos y citar cada afirmación con [n]. Si no bastan, debe decirlo.
3. Comprueba la respuesta: se quitan las citas a párrafos que no se le dieron; sin ninguna cita válida, no se da
   la respuesta y se muestran solo los párrafos.

Qué sale del servidor: la pregunta y párrafos públicos de la ONU, hacia OpenAI (Codex) o Google (Gemini) bajo las
cuentas de Jeisson. Ni IP, ni cookies, ni nada de quien pregunta. La web solo pregunta cuando la persona pulsa el botón
y le avisa antes. Sin ningún binario ejecutable disponible, la función no está disponible.
  python3 scripts/preguntar.py "¿Pueden los relatores visitar un país sin invitación?"
"""
import datetime, json, math, os, re, select, shutil, signal, sqlite3, subprocess, sys, tempfile, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import texto_completo as tc  # noqa: E402

ENV_PERMITIDAS = (
    "PATH", "LANG", "LC_ALL", "USER", "LOGNAME",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
)
# agy guarda su sesión en el llavero del escritorio; necesita XDG_RUNTIME_DIR y DBUS_SESSION_BUS_ADDRESS
# (medido el 28-11-2026), nunca DISPLAY ni WAYLAND_DISPLAY. Codex se autentica con auth.json y no necesita ninguno.
ENV_PERMITIDAS_AGY = ENV_PERMITIDAS + ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")

# 28-11-2026: en prueba real con -s read-only, una inyección en una pregunta anónima exfiltró /etc/hostname y un
# listado de /home usando las herramientas de agente de Codex (shell, navegador, apps…). Se desactivan todas y web_search.
CODEX_SIN_HERRAMIENTAS = (
    "-c", "features.shell_tool=false",
    "-c", "features.unified_exec=false",
    "-c", "features.apps=false",
    "-c", "features.browser_use=false",
    "-c", "features.browser_use_external=false",
    "-c", "features.computer_use=false",
    "-c", "features.in_app_browser=false",
    "-c", "features.image_generation=false",
    "-c", "features.plugins=false",
    "-c", "features.remote_plugin=false",
    "-c", "features.view_image=false",
    "-c", "features.skill_search=false",
    "-c", "features.tool_suggest=false",
    "-c", 'web_search="disabled"',
)

MAX_BYTES_PROMPT = 120000
PRESUPUESTO = 44.0                             # presupuesto total por pregunta (el navegador corta a los 50 s)
TIMEOUT_CODEX = 35.0
TIMEOUT_CODEX_CON_RESPALDO = 28.0
RESERVA_GEMINI = 12.0
MIN_RESTANTE_GEMINI = 10.0
TIMEOUT_CUOTA = 5.0
CUOTA_TTL = 300.0                              # caché de la consulta de cuota (~5 min)
CUOTA_FALLO_TTL = 60.0                         # caché si la consulta de cuota falla (60 s)
EDAD_HUERFANOS_AGY = 600.0                     # solo borrar carpetas h-* huérfanas con más de 10 min

MAX_POR_MIN = 10                               # preguntas nuevas por minuto, todas las visitas juntas
MAX_CONCURRENTES = 2
TTL, MAX_CACHE, N_PARRAFOS = 3600, 300, 8
_cache, _veces, _lock = {}, [], threading.Lock()
_semaforo = threading.BoundedSemaphore(MAX_CONCURRENTES)
_cuota_cache, _cuota_lock = {}, threading.Lock()
_agy_limpiadas, _agy_lock = set(), threading.Lock()

_PETICION_CUOTA = (
    '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"clientInfo":{"name":"guardia","version":"1"}}}\n'
    '{"jsonrpc":"2.0","method":"initialized"}\n'
    '{"jsonrpc":"2.0","id":2,"method":"account/rateLimits/read"}\n'
).encode("utf-8")

_ERR_CUOTA = re.compile(r"usage limit|quota|rate limit|resource.?exhausted|429", re.I)
_ERR_SESION = re.compile(r"sign in|login|auth|unauthenticated|401|403", re.I)

SISTEMA = """Eres el asistente documental de ATLAS ONU. Respondes en español, con claridad y en pocas frases, a partir
EXCLUSIVAMENTE de los extractos numerados de documentos oficiales de la ONU que se te dan.
Reglas:
- Cada afirmación lleva su cita con el número del extracto entre corchetes, por ejemplo [2] o [1][3].
- No uses nada que no esté en los extractos: ni memoria, ni suposiciones, ni otros documentos.
- Si los extractos no bastan para responder, dilo en una frase y no inventes.
- Si un extracto está en inglés, tradúcelo al citarlo.
- No des consejos jurídicos personales; describe lo que dicen los documentos.
- No hagas preguntas ni ofrezcas seguir la conversación: quien lee no puede contestarte."""
MAX_TEXTO = 1200                               # caracteres de cada párrafo que recibe la IA

# Párrafos sin contenido: líneas del índice (con puntos de relleno) y la portada de los informes
# (los primeros párrafos, con «Adición», «Nota de la Secretaría» o solo el título y la autora).
_INDICE = re.compile(r"(\.\s?){6,}|…{3,}")
_PORTADA = re.compile(r"\b(Adición|Addendum|Nota de la Secretaría|Note by the Secretariat|Distr\.|Original:)", re.I)
_TITULO = re.compile(r"^\s*(Informe|Report)\b", re.I)


def _ruta_env(var, defecto):
    val = os.environ.get(var, defecto)
    return os.path.expanduser(val) if val else ""


def _codex_bin():
    return _ruta_env("ATLAS_CODEX", "~/.local/bin/codex")


def _codex_home():
    return _ruta_env("ATLAS_CODEX_HOME", "~/.local/share/atlas-onu/codex-home")


def _codex_vacio():
    return _ruta_env("ATLAS_CODEX_VACIO", "~/.local/share/atlas-onu/codex-vacio")


def _modelo_codex():
    return os.environ.get("ATLAS_MODELO_IA") or "gpt-6-luna"


def _agy_bin():
    return _ruta_env("ATLAS_AGY", "~/.local/bin/agy")


def _modelo_agy():
    return os.environ.get("ATLAS_AGY_MODELO") or "gemini-4-hydrogen-low"


def _agy_base():
    return _ruta_env("ATLAS_AGY_BASE", "~/.local/share/atlas-onu/agy-vacio")


def _cuota_max():
    v = os.environ.get("ATLAS_CUOTA_MAX")
    return float(v) if v not in (None, "") else 85.0


def _max_dia():
    v = os.environ.get("ATLAS_IA_MAX_DIA")
    return int(v) if v not in (None, "") else 60


def _ia_uso():
    return _ruta_env("ATLAS_IA_USO", "~/.local/share/atlas-onu/ia-uso.json")


def _ejecutable(ruta):
    return bool(ruta) and os.path.isfile(ruta) and os.access(ruta, os.X_OK)


def es_relleno(texto, n):
    """True si el párrafo no dice nada por sí mismo: índice, encabezado suelto o portada."""
    t = re.sub(r"\s+", " ", texto).strip()
    if _INDICE.search(t) or len(t) < 60 or (len(t) < 100 and t[-1] not in ".;:"):
        return True   # índice o encabezado suelto («Acceso al agua potable», «Relatora Especial … (solicitada en 2009)»)
    return int(n or 0) <= 3 and (bool(_PORTADA.search(t)) or (_TITULO.match(t) and len(t) < 200))


class NoDisponible(Exception):
    pass


class ErrorMotor(Exception):
    """Error de ejecución de un motor de IA (no hereda de RuntimeError para distinguirlo del límite 429)."""
    pass


def clasificar_error(stderr):
    """Mapeo fijo de stderr a categoría (nunca se registra ni devuelve el texto de stderr)."""
    s = str(stderr or "")
    if _ERR_CUOTA.search(s):
        return "cuota"
    if _ERR_SESION.search(s):
        return "sesión"
    return "otro"


def _entorno_minimo(home, extra=None, permitidas=ENV_PERMITIDAS):
    e = {"HOME": home}
    for k in permitidas:
        if k in os.environ:
            e[k] = os.environ[k]
    if extra:
        e.update(extra)
    return e


def _matar_grupo(proc):
    if proc and proc.pid:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass


def _cerrar_proceso(proc):
    if proc is None:
        return
    for s in (proc.stdin, proc.stdout, proc.stderr):
        if s is not None:
            try:
                if not s.closed:
                    s.close()
            except OSError:
                pass
    _matar_grupo(proc)
    try:
        proc.wait(timeout=3)
    except Exception:
        pass


def _limpiar_huerfanos_agy(base, crear=False):
    if not base:
        return
    with _agy_lock:
        if crear:
            os.makedirs(base, mode=0o700, exist_ok=True)
        if base in _agy_limpiadas or not os.path.isdir(base):
            return
        corte = time.time() - EDAD_HUERFANOS_AGY
        try:
            for nombre in os.listdir(base):
                if not nombre.startswith("h-"):
                    continue
                ruta = os.path.join(base, nombre)
                try:
                    if os.path.isdir(ruta) and not os.path.islink(ruta) and os.path.getmtime(ruta) < corte:
                        shutil.rmtree(ruta, ignore_errors=True)
                except OSError:
                    pass
        except OSError:
            pass
        _agy_limpiadas.add(base)


def evaluar_cuota(r, maximo=85):
    """Decide si se puede gastar cuota de Codex. Si no se puede medir, devuelve ok=True."""
    def pct(k):
        if not isinstance(r, dict):
            return None
        bloque = r.get(k)
        if not isinstance(bloque, dict):
            return None
        val = bloque.get("usedPercent")
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            return None
        return float(val)

    c5, sem = pct("primary"), pct("secondary")
    if c5 is None and sem is None:
        return {"ok": True, "medido": False}
    ok = (c5 if c5 is not None else 0.0) < maximo and (sem if sem is not None else 0.0) < maximo
    return {"ok": ok, "medido": True, "usado5h": c5, "usadoSemana": sem}


def consultar_cuota(codex_bin, env, tiempo=TIMEOUT_CUOTA, cwd=None):
    """Consulta a Codex (app-server) la cuota real. Devuelve el dict rateLimits o lanza ErrorMotor."""
    proc = None
    dir_trabajo = cwd if cwd is not None else _codex_vacio()
    if dir_trabajo:
        os.makedirs(dir_trabajo, mode=0o700, exist_ok=True)
    try:
        proc = subprocess.Popen(
            [codex_bin, "app-server"],
            cwd=dir_trabajo or None,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
        )
        try:
            proc.stdin.write(_PETICION_CUOTA)
            proc.stdin.flush()
        except OSError:
            pass
        fd = proc.stdout.fileno()
        buf = b""
        fin = time.monotonic() + max(0.1, tiempo)
        while True:
            queda = fin - time.monotonic()
            if queda <= 0:
                raise ErrorMotor("sin respuesta")
            listos, _, _ = select.select([fd], [], [], queda)
            if not listos:
                raise ErrorMotor("sin respuesta")
            trozo = os.read(fd, 4096)
            if not trozo:
                raise ErrorMotor("Codex se cerró")
            buf += trozo
            while b"\n" in buf:
                linea, buf = buf.split(b"\n", 1)
                texto = linea.decode("utf-8", errors="replace").strip()
                if not texto:
                    continue
                try:
                    resp = json.loads(texto)
                except ValueError:
                    continue
                if isinstance(resp, dict) and resp.get("id") == 2 and ("result" in resp or "error" in resp):
                    res = resp.get("result")
                    if isinstance(res, dict) and res.get("rateLimits") is not None:
                        return res["rateLimits"]
                    raise ErrorMotor("respuesta sin cuota")
    except ErrorMotor:
        raise
    except OSError:
        raise ErrorMotor("sin respuesta")
    finally:
        _cerrar_proceso(proc)


def _marcar_cuota_agotada(codex_bin, codex_home, maximo):
    clave = (codex_bin, codex_home, maximo)
    with _cuota_lock:
        _cuota_cache[clave] = (time.monotonic() + CUOTA_TTL, {"ok": False, "medido": True})


def _guardia_cuota(codex_bin, codex_home, env, maximo, tiempo, cwd=None):
    clave = (codex_bin, codex_home, maximo)
    with _cuota_lock:
        ahora = time.monotonic()
        hit = _cuota_cache.get(clave)
        if hit and ahora < hit[0]:
            return hit[1]
        try:
            res = evaluar_cuota(consultar_cuota(codex_bin, env, tiempo, cwd=cwd), maximo)
            ttl = CUOTA_TTL if res.get("medido") else CUOTA_FALLO_TTL
        except Exception:
            res = {"ok": True, "medido": False}
            ttl = CUOTA_FALLO_TTL
        _cuota_cache[clave] = (time.monotonic() + ttl, res)
        return res


def _codex_disponible(codex_bin=None, codex_home=None):
    codex_bin = codex_bin if codex_bin is not None else _codex_bin()
    codex_home = codex_home if codex_home is not None else _codex_home()
    auth = os.path.join(codex_home, "auth.json")
    return _ejecutable(codex_bin) and os.path.islink(auth) and os.path.exists(auth)


def disponible():
    return _codex_disponible() or _ejecutable(_agy_bin())


def _llamar_codex(prompt, tiempo):
    codex_bin = _codex_bin()
    codex_home = _codex_home()
    vacio = _codex_vacio()
    modelo = _modelo_codex()
    os.makedirs(vacio, mode=0o700, exist_ok=True)
    env = _entorno_minimo(vacio, {"CODEX_HOME": codex_home})
    argv = [
        codex_bin, "exec",
        "-m", modelo,
        "-c", "model_reasoning_effort=low",
        "--skip-git-repo-check",
        "-s", "read-only",
        "--ephemeral",
        "-C", vacio,
        "--output-last-message", "/dev/stdout",
        *CODEX_SIN_HERRAMIENTAS,
        "-",
    ]
    proc = None
    try:
        proc = subprocess.Popen(
            argv,
            cwd=vacio,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
        out_b, err_b = proc.communicate(input=prompt.encode("utf-8"), timeout=max(0.1, tiempo))
    except subprocess.TimeoutExpired:
        print("Codex falló: tiempo agotado", file=sys.stderr)
        raise ErrorMotor("Codex falló: tiempo agotado")
    except OSError:
        print("Codex falló: otro", file=sys.stderr)
        raise ErrorMotor("Codex falló: otro")
    finally:
        _cerrar_proceso(proc)
    out = (out_b or b"").decode("utf-8", errors="replace").strip()
    err = (err_b or b"")[-4096:].decode("utf-8", errors="replace")
    if proc.returncode == 0 and out:
        return out, f"codex:{modelo}"
    cat = clasificar_error(err)
    if cat == "cuota":
        _marcar_cuota_agotada(codex_bin, codex_home, _cuota_max())
    print(f"Codex falló: {cat}", file=sys.stderr)
    raise ErrorMotor(f"Codex falló: {cat}")


def _llamar_gemini(prompt, tiempo):
    agy_bin = _agy_bin()
    modelo = _modelo_agy()
    base = _agy_base()
    bruto = str(prompt or "")
    if len(bruto.encode("utf-8")) > MAX_BYTES_PROMPT:
        print("Gemini falló: prompt demasiado largo", file=sys.stderr)
        raise ErrorMotor("Gemini falló: prompt demasiado largo")
    limpio = bruto.replace("\x00", "")
    _limpiar_huerfanos_agy(base, crear=True)
    tmp = tempfile.mkdtemp(prefix="h-", dir=base)
    proc = None
    try:
        print_timeout = max(1, math.ceil(max(1.0, tiempo)))
        # Nunca añadir --dangerously-skip-permissions: sin él, en modo sin interfaz (-p) agy deniega read_file (medido el 28-11-2026).
        argv = [
            agy_bin,
            "-p", limpio,
            "--model", modelo,
            "--output-format", "text",
            "--print-timeout", f"{print_timeout}s",
            "--sandbox",
        ]
        try:
            proc = subprocess.Popen(
                argv,
                cwd=tmp,
                env=_entorno_minimo(tmp, permitidas=ENV_PERMITIDAS_AGY),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            out_b, err_b = proc.communicate(timeout=max(0.1, tiempo))
        except subprocess.TimeoutExpired:
            print("Gemini falló: tiempo agotado", file=sys.stderr)
            raise ErrorMotor("Gemini falló: tiempo agotado")
        except OSError:
            print("Gemini falló: otro", file=sys.stderr)
            raise ErrorMotor("Gemini falló: otro")
        finally:
            _cerrar_proceso(proc)
        out = (out_b or b"").decode("utf-8", errors="replace").strip()
        err = (err_b or b"")[-4096:].decode("utf-8", errors="replace")
        if proc.returncode == 0 and out:
            return out, f"gemini:{modelo}"
        cat = clasificar_error(err)
        print(f"Gemini falló: {cat}", file=sys.stderr)
        raise ErrorMotor(f"Gemini falló: {cat}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _llamar(mensajes, deadline=None):
    if not disponible():
        raise NoDisponible("sin motor")
    prompt = "\n\n".join(m["content"] for m in mensajes)
    if deadline is None:
        deadline = time.monotonic() + PRESUPUESTO

    def restante():
        return deadline - time.monotonic()

    codex_bin = _codex_bin()
    codex_home = _codex_home()
    vacio = _codex_vacio()
    tiene_agy = _ejecutable(_agy_bin())
    intento_codex = False

    if _codex_disponible(codex_bin, codex_home):
        os.makedirs(vacio, mode=0o700, exist_ok=True)
        env_c = _entorno_minimo(vacio, {"CODEX_HOME": codex_home})
        cuota = _guardia_cuota(
            codex_bin, codex_home, env_c, _cuota_max(),
            min(TIMEOUT_CUOTA, max(0.5, restante())),
            cwd=vacio,
        )
        if cuota.get("ok", True):
            rem_c = restante()
            limite_codex = min(TIMEOUT_CODEX_CON_RESPALDO, rem_c - RESERVA_GEMINI) if tiene_agy else min(TIMEOUT_CODEX, rem_c)
            if limite_codex > 0:
                intento_codex = True
                try:
                    return _llamar_codex(prompt, limite_codex)
                except ErrorMotor:
                    pass
            elif not tiene_agy:
                raise ErrorMotor("tiempo agotado")
        else:
            print("Codex omitido: cuota alta", file=sys.stderr)

    if not tiene_agy:
        if intento_codex:
            raise ErrorMotor("Codex falló: sin respaldo")
        raise NoDisponible("sin motor disponible")

    rem_g = restante()
    if rem_g < MIN_RESTANTE_GEMINI:
        print("Gemini omitido: presupuesto agotado", file=sys.stderr)
        raise ErrorMotor("tiempo agotado")
    return _llamar_gemini(prompt, rem_g)


def _leer_uso(ruta, hoy):
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and d.get("dia") == hoy:
            return int(d.get("n", 0))
    except (OSError, ValueError, TypeError):
        pass
    return 0


def _guardar_uso(ruta, hoy, n):
    carpeta = os.path.dirname(ruta) or "."
    os.makedirs(carpeta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=carpeta)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"dia": hoy, "n": n}, f)
        os.replace(tmp, ruta)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def limpiar_citas(texto, n):
    """Quita las citas [k] con k fuera de 1..n. Devuelve (texto, citas válidas usadas en orden)."""
    usadas = []

    def sub(m):
        k = int(m.group(1))
        if 1 <= k <= n:
            if k not in usadas:
                usadas.append(k)
            return m.group(0)
        return ""
    return re.sub(r"\[(\d{1,2})\]", sub, texto).strip(), usadas


def _sin_marcas(t):
    return t.replace(tc.INI, "").replace(tc.FIN, "")


def _recortar(t):
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= MAX_TEXTO else t[:MAX_TEXTO].rsplit(" ", 1)[0] + " …"


def responder(con, pregunta, clave=None):
    t0 = time.monotonic()
    deadline = t0 + PRESUPUESTO
    pregunta = re.sub(r"\s+", " ", pregunta).strip()
    ck = pregunta.lower()
    ahora = time.time()
    with _lock:
        hit = _cache.get(ck)
        if hit and ahora - hit[0] < TTL:
            return hit[1]
    parrafos, vistos = [], set()   # un extracto por documento: el mismo párrafo en es y en gastaría dos citas
    for p in tc.buscar_hibrido(con, pregunta, limite=N_PARRAFOS * 6, por_doc=3, clave=clave):
        if p["simbolo"] in vistos or len(parrafos) >= N_PARRAFOS:
            continue
        fila = con.execute("SELECT texto FROM parrafos WHERE simbolo = ? AND lengua = ? AND n = ?",
                           (p["simbolo"], p["lengua"], p["parrafo"])).fetchone()
        texto = fila[0] if fila else _sin_marcas(p["fragmento"])
        if es_relleno(texto, p["parrafo"]):
            continue
        vistos.add(p["simbolo"])
        parrafos.append(p)
        p["_texto"] = texto
    if not parrafos:
        return {"pregunta": pregunta, "respuesta": "", "citas": [], "parrafos": [], "motivo": "sin_parrafos"}
    if not _semaforo.acquire(blocking=False):
        raise RuntimeError("limite")
    try:
        ahora_llamada = time.time()
        hoy = datetime.date.today().isoformat()
        ruta_uso = _ia_uso()
        with _lock:
            _veces[:] = [t for t in _veces if ahora_llamada - t < 60]
            if len(_veces) >= MAX_POR_MIN:
                raise RuntimeError("limite")
            usadas_dia = _leer_uso(ruta_uso, hoy)
            if usadas_dia >= _max_dia():
                raise RuntimeError("limite")
            _veces.append(ahora_llamada)
            _guardar_uso(ruta_uso, hoy, usadas_dia + 1)
        extractos = "\n\n".join(f"[{i}] {p['simbolo']} ({p.get('tipo') or 'Resolución'}, {p['lengua']}, párrafo {p['parrafo']}): "
                                f"{_recortar(p.pop('_texto'))}" for i, p in enumerate(parrafos, 1))
        res = _llamar([{"role": "system", "content": SISTEMA},
                       {"role": "user", "content": f"Extractos:\n{extractos}\n\nPregunta: {pregunta}"}],
                      deadline=deadline)
    finally:
        _semaforo.release()
    texto, modelo = res if isinstance(res, tuple) else (res, _modelo_codex())
    texto, usadas = limpiar_citas(texto, len(parrafos))
    out = {"pregunta": pregunta, "modelo": modelo, "parrafos": parrafos, "citas": usadas,
           "respuesta": texto if usadas else "", "motivo": "" if usadas else "sin_citas"}
    with _lock:
        if len(_cache) >= MAX_CACHE:
            _cache.clear()
        _cache[ck] = (time.time(), out)
    return out


if __name__ == "__main__":
    db = tc.ruta_db()
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    r = responder(con, " ".join(sys.argv[1:]), clave=os.path.getmtime(db))
    print(r["respuesta"] or f"(sin respuesta: {r['motivo']})")
    for k in r["citas"]:
        p = r["parrafos"][k - 1]
        print(f"  [{k}] {p['simbolo']} [{p['lengua']}] §{p['parrafo']}")
