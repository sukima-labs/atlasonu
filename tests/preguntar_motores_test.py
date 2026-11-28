#!/usr/bin/env python3
"""Pruebas de la cadena de motores de scripts/preguntar.py (Codex CLI y Gemini vía agy), sin red ni llamadas reales.
  python3 -I tests/preguntar_motores_test.py"""
import atexit, contextlib, io, json, os, shutil, sqlite3, stat, subprocess, sys, tempfile, time, unittest

_MOD_TMP = tempfile.mkdtemp(prefix="atlas-motores-init-")
atexit.register(shutil.rmtree, _MOD_TMP, True)
os.environ["ATLAS_AGY_BASE"] = os.path.join(_MOD_TMP, "agy-base")
os.environ["ATLAS_IA_USO"] = os.path.join(_MOD_TMP, "ia-uso.json")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

import texto_completo as tc  # noqa: E402
import preguntar as pg  # noqa: E402

DOC_ES = (
    "1. Exhorta a los Estados a que cooperen con el Grupo de Trabajo y respondan favorablemente "
    "a sus solicitudes de visitas a los países sin demora.\n\n"
    "2. Pide a los Gobiernos que garanticen la investigación pronta e imparcial de toda desaparición "
    "forzada denunciada en su territorio.\n"
)


def _escribir_exe(ruta, codigo):
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(codigo)
    os.chmod(ruta, os.stat(ruta).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class PruebasMotores(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="atlas-motores-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

        self.textos_dir = os.path.join(self.tmp, "textos")
        os.makedirs(os.path.join(self.textos_dir, "txt"), exist_ok=True)
        with open(os.path.join(self.textos_dir, "txt", "A_HRC_RES_16_16-es.txt"), "w", encoding="utf-8") as f:
            f.write(DOC_ES)
        tc.indexar(d=self.textos_dir)
        self.con = sqlite3.connect(tc.ruta_db(self.textos_dir))
        self.addCleanup(self.con.close)

        self.codex_bin = os.path.join(self.tmp, "codex-falso")
        self.agy_bin = os.path.join(self.tmp, "agy-falso")
        self.codex_home = os.path.join(self.tmp, "codex-home")
        self.codex_vacio = os.path.join(self.tmp, "codex-vacio")
        self.agy_base = os.path.join(self.tmp, "agy-base")
        self.uso_json = os.path.join(self.tmp, "ia-uso.json")
        self.real_auth = os.path.join(self.tmp, "real-auth.json")
        os.makedirs(self.codex_home, exist_ok=True)
        with open(self.real_auth, "w", encoding="utf-8") as f:
            f.write("{}")
        os.symlink(self.real_auth, os.path.join(self.codex_home, "auth.json"))

        self._env_orig = dict(os.environ)
        os.environ.update({
            "ATLAS_TEXTOS_DIR": self.textos_dir,
            "ATLAS_CODEX": self.codex_bin,
            "ATLAS_CODEX_HOME": self.codex_home,
            "ATLAS_CODEX_VACIO": self.codex_vacio,
            "ATLAS_MODELO_IA": "gpt-6-luna",
            "ATLAS_AGY": self.agy_bin,
            "ATLAS_AGY_MODELO": "gemini-4-hydrogen-low",
            "ATLAS_AGY_BASE": self.agy_base,
            "ATLAS_CUOTA_MAX": "85",
            "ATLAS_IA_MAX_DIA": "60",
            "ATLAS_IA_USO": self.uso_json,
        })
        self.addCleanup(self._restaurar_env)

        self._orig_limites = (
            pg.PRESUPUESTO, pg.TIMEOUT_CODEX, pg.TIMEOUT_CODEX_CON_RESPALDO,
            pg.RESERVA_GEMINI, pg.MIN_RESTANTE_GEMINI, pg.TIMEOUT_CUOTA,
        )
        self.addCleanup(self._restaurar_estado)
        pg._cache.clear()
        pg._veces.clear()
        pg._cuota_cache.clear()
        pg._agy_limpiadas.clear()

    def _restaurar_env(self):
        os.environ.clear()
        os.environ.update(self._env_orig)

    def _restaurar_estado(self):
        (
            pg.PRESUPUESTO, pg.TIMEOUT_CODEX, pg.TIMEOUT_CODEX_CON_RESPALDO,
            pg.RESERVA_GEMINI, pg.MIN_RESTANTE_GEMINI, pg.TIMEOUT_CUOTA,
        ) = self._orig_limites
        pg._cache.clear()
        pg._veces.clear()
        pg._cuota_cache.clear()
        pg._agy_limpiadas.clear()

    def _poner_codex(self, pct5=10, pct_sem=20, exec_rc=0, exec_out="Los Estados deben aceptar visitas [1].",
                     exec_err="", dump_dir=None, cuota_falla=False, cuota_log=None):
        py = sys.executable
        dump_lit = repr(dump_dir)
        cuota_log_lit = repr(cuota_log)
        codigo = f"""#!{py} -I
import json, os, sys
if len(sys.argv) > 1 and sys.argv[1] == "app-server":
    if {cuota_log_lit} is not None:
        with open({cuota_log_lit}, "a", encoding="utf-8") as f:
            f.write(json.dumps({{"cwd": os.getcwd()}}) + "\\n")
    if {cuota_falla!r}:
        sys.exit(1)
    for linea in sys.stdin:
        try:
            m = json.loads(linea)
        except Exception:
            continue
        if m.get("id") == 2:
            print(json.dumps({{"jsonrpc": "2.0", "id": 2, "result": {{"rateLimits": {{
                "primary": {{"usedPercent": {pct5!r}}},
                "secondary": {{"usedPercent": {pct_sem!r}}}
            }}}}}}), flush=True)
            break
    sys.exit(0)
datos = sys.stdin.read()
if {dump_lit} is not None:
    os.makedirs({dump_lit}, exist_ok=True)
    with open(os.path.join({dump_lit}, "argv.json"), "w", encoding="utf-8") as f:
        json.dump(sys.argv, f)
    with open(os.path.join({dump_lit}, "stdin.txt"), "w", encoding="utf-8") as f:
        f.write(datos)
    with open(os.path.join({dump_lit}, "env.json"), "w", encoding="utf-8") as f:
        json.dump(dict(os.environ), f)
    with open(os.path.join({dump_lit}, "llamadas.log"), "a", encoding="utf-8") as f:
        f.write("exec\\n")
if {exec_err!r}:
    sys.stderr.write({exec_err!r} + "\\n")
if {exec_out!r}:
    sys.stdout.write({exec_out!r} + "\\n")
sys.exit({exec_rc!r})
"""
        _escribir_exe(self.codex_bin, codigo)

    def _poner_agy(self, rc=0, out="Respuesta desde Gemini [1].", err="", registro_home=None, dump_dir=None):
        py = sys.executable
        reg_lit = repr(registro_home)
        dump_lit = repr(dump_dir)
        codigo = f"""#!{py} -I
import json, os, sys
if {reg_lit} is not None:
    home = os.environ.get("HOME", "")
    with open({reg_lit}, "w", encoding="utf-8") as f:
        f.write(home)
    os.makedirs(os.path.join(home, ".gemini"), exist_ok=True)
    with open(os.path.join(home, ".gemini", "sesion.json"), "w", encoding="utf-8") as f:
        f.write("{{\\"temporal\\": true}}")
if {dump_lit} is not None:
    os.makedirs({dump_lit}, exist_ok=True)
    with open(os.path.join({dump_lit}, "argv.json"), "w", encoding="utf-8") as f:
        json.dump(sys.argv, f)
    with open(os.path.join({dump_lit}, "env.json"), "w", encoding="utf-8") as f:
        json.dump(dict(os.environ), f)
if {err!r}:
    sys.stderr.write({err!r} + "\\n")
if {out!r}:
    sys.stdout.write({out!r} + "\\n")
sys.exit({rc!r})
"""
        _escribir_exe(self.agy_bin, codigo)

    def test_codex_exito_y_prompt_nunca_en_argv(self):
        dump = os.path.join(self.tmp, "dump-codex")
        cuota_log = os.path.join(self.tmp, "cuota.jsonl")
        os.environ.update({
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/falso-dbus",
            "XDG_RUNTIME_DIR": "/tmp/falso-xdg",
            "DISPLAY": ":99",
            "WAYLAND_DISPLAY": "wayland-99",
        })
        self._poner_codex(
            exec_out="Los Estados deben responder a las solicitudes de visitas [1].",
            dump_dir=dump,
            cuota_log=cuota_log,
        )
        self._poner_agy()
        self.assertTrue(pg.disponible())
        pregunta = "¿qué se pide sobre las visitas a los países?"
        r = pg.responder(self.con, pregunta)
        self.assertEqual(r["modelo"], "codex:gpt-6-luna")
        self.assertEqual(r["citas"], [1])
        self.assertIn("visitas", r["respuesta"])

        with open(os.path.join(dump, "argv.json"), encoding="utf-8") as f:
            argv = json.load(f)
        with open(os.path.join(dump, "stdin.txt"), encoding="utf-8") as f:
            stdin_txt = f.read()
        with open(os.path.join(dump, "env.json"), encoding="utf-8") as f:
            env = json.load(f)
        with open(cuota_log, encoding="utf-8") as f:
            cuota_calls = [json.loads(line) for line in f if line.strip()]

        self.assertEqual(len(cuota_calls), 1)
        self.assertEqual(os.path.realpath(cuota_calls[0]["cwd"]), os.path.realpath(self.codex_vacio))
        self.assertNotIn(pregunta, " ".join(argv))
        self.assertNotIn("A/HRC/RES/16/16", " ".join(argv))
        self.assertIn(pregunta, stdin_txt)
        self.assertIn("A/HRC/RES/16/16", stdin_txt)
        self.assertEqual(env["HOME"], self.codex_vacio)
        self.assertEqual(env["CODEX_HOME"], self.codex_home)
        for prohibida in ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "DISPLAY", "WAYLAND_DISPLAY"):
            self.assertNotIn(prohibida, env)
        self.assertEqual(argv[1:3], ["exec", "-m"])
        self.assertEqual(argv[-1], "-")

        pares_c = [(argv[i], argv[i + 1]) for i in range(len(argv) - 1) if argv[i] == "-c"]
        esperadas = (
            "features.shell_tool=false",
            "features.unified_exec=false",
            "features.apps=false",
            "features.browser_use=false",
            "features.browser_use_external=false",
            "features.computer_use=false",
            "features.in_app_browser=false",
            "features.image_generation=false",
            "features.plugins=false",
            "features.remote_plugin=false",
            "features.view_image=false",
            "features.skill_search=false",
            "features.tool_suggest=false",
            'web_search="disabled"',
        )
        for opt in esperadas:
            self.assertIn(("-c", opt), pares_c)
            self.assertLess(argv.index(opt), len(argv) - 1)
        for i in range(0, len(pg.CODEX_SIN_HERRAMIENTAS), 2):
            self.assertIn((pg.CODEX_SIN_HERRAMIENTAS[i], pg.CODEX_SIN_HERRAMIENTAS[i + 1]), pares_c)

    def test_gemini_entorno_y_sin_skip_permissions(self):
        os.unlink(os.path.join(self.codex_home, "auth.json"))
        dump = os.path.join(self.tmp, "dump-agy")
        os.environ.update({
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/falso-dbus",
            "XDG_RUNTIME_DIR": "/tmp/falso-xdg",
            "DISPLAY": ":99",
            "WAYLAND_DISPLAY": "wayland-99",
        })
        self._poner_agy(out="Gemini sin permisos peligrosos [1].", dump_dir=dump)
        r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "gemini:gemini-4-hydrogen-low")
        with open(os.path.join(dump, "argv.json"), encoding="utf-8") as f:
            argv = json.load(f)
        with open(os.path.join(dump, "env.json"), encoding="utf-8") as f:
            env = json.load(f)
        self.assertNotIn("--dangerously-skip-permissions", argv)
        self.assertIn("--sandbox", argv)
        self.assertEqual(env.get("XDG_RUNTIME_DIR"), "/tmp/falso-xdg")
        self.assertEqual(env.get("DBUS_SESSION_BUS_ADDRESS"), "unix:path=/tmp/falso-dbus")
        self.assertNotIn("DISPLAY", env)
        self.assertNotIn("WAYLAND_DISPLAY", env)

    def test_codex_falla_con_cuota_y_siguiente_salta_sin_consultar(self):
        dump = os.path.join(self.tmp, "dump-codex-cuota")
        cuota_log = os.path.join(self.tmp, "cuota-calls.jsonl")
        self._poner_codex(
            exec_rc=1, exec_out="",
            exec_err="Error 429 usage limit SECRETO_NO_FILTRAR_999",
            dump_dir=dump, cuota_log=cuota_log,
        )
        self._poner_agy(out="Según los documentos deben cooperar con las visitas [1].")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            r1 = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r1["modelo"], "gemini:gemini-4-hydrogen-low")
        self.assertEqual(r1["citas"], [1])
        self.assertIn("Codex falló: cuota", buf.getvalue())
        self.assertNotIn("SECRETO_NO_FILTRAR_999", buf.getvalue())

        # La segunda pregunta (no cacheada) debe saltar Codex directo por caché de cuota agotada, sin consultar app-server ni exec
        buf2 = io.StringIO()
        with contextlib.redirect_stderr(buf2):
            r2 = pg.responder(self.con, "¿qué se pide sobre desaparición forzada?")
        self.assertEqual(r2["modelo"], "gemini:gemini-4-hydrogen-low")
        self.assertIn("Codex omitido: cuota alta", buf2.getvalue())
        with open(cuota_log, encoding="utf-8") as f:
            self.assertEqual(len([l for l in f if l.strip()]), 1, "No debía volver a consultar app-server")
        with open(os.path.join(dump, "llamadas.log"), encoding="utf-8") as f:
            self.assertEqual(len([l for l in f if l.strip()]), 1, "No debía volver a ejecutar codex exec")

    def test_guardia_cuota_falla_cachea_solo_60s(self):
        cuota_log = os.path.join(self.tmp, "cuota-falla.jsonl")
        self._poner_codex(cuota_falla=True, exec_out="Codex sigue funcionando si falla la consulta [1].", cuota_log=cuota_log)
        self._poner_agy()
        offset = [0.0]
        orig_mono = pg.time.monotonic
        pg.time.monotonic = lambda: orig_mono() + offset[0]
        self.addCleanup(setattr, pg.time, "monotonic", orig_mono)

        r1 = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r1["modelo"], "codex:gpt-6-luna")
        with open(cuota_log, encoding="utf-8") as f:
            self.assertEqual(len([l for l in f if l.strip()]), 1)

        # A los 30 s sigue en caché (no reconsulta)
        offset[0] += 30.0
        pg.responder(self.con, "¿qué se pide sobre desaparición forzada?")
        with open(cuota_log, encoding="utf-8") as f:
            self.assertEqual(len([l for l in f if l.strip()]), 1)

        # Pasados 60 s (no 300 s) caduca y vuelve a consultar
        offset[0] += 35.0
        pg.responder(self.con, "¿qué se pide sobre investigación imparcial?")
        with open(cuota_log, encoding="utf-8") as f:
            self.assertEqual(len([l for l in f if l.strip()]), 2)

    def test_auth_json_no_es_enlace_salta_codex(self):
        dump = os.path.join(self.tmp, "dump-no-ejecutar")
        os.unlink(os.path.join(self.codex_home, "auth.json"))
        with open(os.path.join(self.codex_home, "auth.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self._poner_codex(dump_dir=dump)
        self._poner_agy(out="Gemini sin pasar por Codex [1].")
        r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "gemini:gemini-4-hydrogen-low")
        self.assertFalse(os.path.exists(dump), "Codex no debía ejecutarse si auth.json no es un enlace simbólico")

    def test_disponible_con_enlace_roto_es_falso(self):
        self._poner_codex()
        os.environ["ATLAS_AGY"] = os.path.join(self.tmp, "no-existe-agy")
        self.assertTrue(pg.disponible())

        # Enlace simbólico roto (destino inexistente) -> False
        os.unlink(self.real_auth)
        self.assertTrue(os.path.islink(os.path.join(self.codex_home, "auth.json")))
        self.assertFalse(pg.disponible())

        # Si agy sí es ejecutable, disponible() vuelve a ser True
        os.environ["ATLAS_AGY"] = self.agy_bin
        self._poner_agy()
        self.assertTrue(pg.disponible())

    def test_guardia_cuota_alta_salta_codex(self):
        dump = os.path.join(self.tmp, "dump-cuota-alta")
        self._poner_codex(pct5=85, pct_sem=40, dump_dir=dump)
        self._poner_agy(out="Gemini por cuota alta de Codex [1].")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "gemini:gemini-4-hydrogen-low")
        self.assertFalse(os.path.exists(dump), "Codex exec no debía ejecutarse con cuota >= ATLAS_CUOTA_MAX")

    def test_guardia_cuota_falla_trata_como_ok(self):
        self._poner_codex(cuota_falla=True, exec_out="Codex sigue funcionando si falla la consulta [1].")
        self._poner_agy()
        r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "codex:gpt-6-luna")

    def test_gemini_borra_home_temporal_y_limpia_huerfanos(self):
        os.unlink(os.path.join(self.codex_home, "auth.json"))
        viejo = os.path.join(self.agy_base, "h-huerfano-viejo")
        reciente = os.path.join(self.agy_base, "h-huerfano-reciente")
        os.makedirs(viejo, exist_ok=True)
        os.makedirs(reciente, exist_ok=True)
        hace_12m = time.time() - 720
        os.utime(viejo, (hace_12m, hace_12m))

        reg = os.path.join(self.tmp, "agy-home.txt")
        self._poner_agy(out="Gemini limpio [1].", registro_home=reg)
        r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "gemini:gemini-4-hydrogen-low")
        with open(reg, encoding="utf-8") as f:
            home_usado = f.read().strip()
        self.assertTrue(home_usado.startswith(os.path.join(self.agy_base, "h-")), home_usado)
        self.assertFalse(os.path.exists(home_usado), "El HOME temporal de Gemini debía borrarse al terminar")
        self.assertFalse(os.path.exists(viejo), "Debía borrar h-* con más de 10 min")
        self.assertTrue(os.path.exists(reciente), "Debía conservar h-* reciente (< 10 min)")

    def test_timeout_codex_con_constantes_reales_corre_gemini(self):
        self.assertEqual(pg.PRESUPUESTO, 44.0)
        self.assertEqual(pg.TIMEOUT_CODEX, 35.0)
        self.assertEqual(pg.TIMEOUT_CODEX_CON_RESPALDO, 28.0)
        self.assertEqual(pg.RESERVA_GEMINI, 12.0)
        self.assertEqual(pg.MIN_RESTANTE_GEMINI, 10.0)
        self.assertEqual(pg.TIMEOUT_CUOTA, 5.0)

        self._poner_codex()
        agy_dump = os.path.join(self.tmp, "dump-agy-tras-timeout")
        self._poner_agy(out="Gemini rescata tras timeout de Codex [1].", dump_dir=agy_dump)

        offset = [0.0]
        orig_mono = pg.time.monotonic
        orig_popen = pg.subprocess.Popen
        pg.time.monotonic = lambda: orig_mono() + offset[0]
        self.addCleanup(setattr, pg.time, "monotonic", orig_mono)
        self.addCleanup(setattr, pg.subprocess, "Popen", orig_popen)

        timeouts_codex = []

        class _CodexTimeoutProc:
            pid = 0
            stdin = stdout = stderr = None
            returncode = -9

            def __init__(self, argv):
                self._argv = argv

            def communicate(self, input=None, timeout=None):
                timeouts_codex.append(timeout)
                offset[0] += timeout + 0.5
                raise subprocess.TimeoutExpired(self._argv, timeout)

            def wait(self, timeout=None):
                return self.returncode

        def popen_envuelto(argv, *a, **kw):
            if len(argv) >= 2 and argv[0] == self.codex_bin and argv[1] == "exec":
                return _CodexTimeoutProc(argv)
            return orig_popen(argv, *a, **kw)

        pg.subprocess.Popen = popen_envuelto

        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            r = pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertEqual(r["modelo"], "gemini:gemini-4-hydrogen-low")
        self.assertEqual(r["citas"], [1])
        self.assertEqual(len(timeouts_codex), 1)
        self.assertLessEqual(timeouts_codex[0], 28.0)
        self.assertGreater(timeouts_codex[0], 20.0)
        self.assertIn("Codex falló: tiempo agotado", buf.getvalue())
        self.assertTrue(os.path.exists(os.path.join(agy_dump, "argv.json")))

        # Sin agy ejecutable, Codex recibe hasta min(35, restante)
        os.environ["ATLAS_AGY"] = os.path.join(self.tmp, "no-existe-agy")
        timeouts_codex.clear()
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(pg.ErrorMotor):
                pg.responder(self.con, "¿qué se pide sobre desaparición forzada?")
        self.assertEqual(len(timeouts_codex), 1)
        self.assertGreater(timeouts_codex[0], 30.0)
        self.assertLessEqual(timeouts_codex[0], 35.0)

    def test_semaforo_saturado_lanza_limite_sin_gastar_contadores(self):
        self._poner_codex(exec_out="Respuesta válida [1].")
        self._poner_agy()
        r1 = pg.responder(self.con, "¿qué se pide sobre visitas a los países?")
        self.assertEqual(r1["citas"], [1])
        with open(self.uso_json, encoding="utf-8") as f:
            uso_antes = json.load(f)["n"]
        veces_antes = len(pg._veces)
        self.assertEqual(uso_antes, 1)
        self.assertEqual(veces_antes, 1)

        self.assertTrue(pg._semaforo.acquire(blocking=False))
        self.assertTrue(pg._semaforo.acquire(blocking=False))
        try:
            with self.assertRaises(RuntimeError) as ctx:
                pg.responder(self.con, "¿qué se pide sobre desaparición forzada?")
            self.assertEqual(str(ctx.exception), "limite")
        finally:
            pg._semaforo.release()
            pg._semaforo.release()

        with open(self.uso_json, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["n"], uso_antes, "Saturar concurrencia no debe consumir el tope diario")
        self.assertEqual(len(pg._veces), veces_antes, "Saturar concurrencia no debe consumir el tope por minuto")

    def test_timeout_mata_grupo_de_procesos(self):
        pidfile = os.path.join(self.tmp, "hijo.pid")
        py = sys.executable
        codigo = f"""#!{py} -I
import json, subprocess, sys, time
if len(sys.argv) > 1 and sys.argv[1] == "app-server":
    for linea in sys.stdin:
        if '"id":2' in linea:
            print(json.dumps({{"jsonrpc":"2.0","id":2,"result":{{"rateLimits":{{"primary":{{"usedPercent":1}},"secondary":{{"usedPercent":1}}}}}}}}), flush=True)
            break
    sys.exit(0)
hijo = subprocess.Popen(["/bin/sleep", "60"])
with open({pidfile!r}, "w", encoding="utf-8") as f:
    f.write(str(hijo.pid))
time.sleep(60)
"""
        _escribir_exe(self.codex_bin, codigo)
        os.environ["ATLAS_AGY"] = os.path.join(self.tmp, "no-existe-agy")
        pg.PRESUPUESTO = 1.2
        pg.TIMEOUT_CODEX = 0.8
        pg.MIN_RESTANTE_GEMINI = 10.0

        t0 = time.monotonic()
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            with self.assertRaises(pg.ErrorMotor):
                pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        self.assertLess(time.monotonic() - t0, 10.0)
        self.assertTrue(os.path.exists(pidfile))
        with open(pidfile, encoding="utf-8") as f:
            hijo_pid = int(f.read().strip())
        # Espera breve por si el kernel tarda milisegundos en recoger el proceso
        muerto = False
        for _ in range(20):
            try:
                os.kill(hijo_pid, 0)
                time.sleep(0.05)
            except ProcessLookupError:
                muerto = True
                break
        self.assertTrue(muerto, f"El proceso hijo {hijo_pid} siguió vivo tras el timeout")

    def test_stderr_nunca_aparece_en_error_ni_salida(self):
        self._poner_codex(exec_rc=1, exec_out="", exec_err="FATAL SECRETO_CODEX_PRIVADO_12345 401 unauthorized")
        self._poner_agy(rc=1, out="", err="FATAL SECRETO_AGY_PRIVADO_67890 something weird")
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            with self.assertRaises(pg.ErrorMotor) as ctx:
                pg.responder(self.con, "¿qué se pide sobre las visitas a los países?")
        msg = str(ctx.exception)
        err_log = buf.getvalue()
        for secreto in ("SECRETO_CODEX_PRIVADO_12345", "SECRETO_AGY_PRIVADO_67890", "visitas a los países"):
            self.assertNotIn(secreto, msg)
            self.assertNotIn(secreto, err_log)
        self.assertIn("Codex falló: sesión", err_log)
        self.assertIn("Gemini falló: otro", err_log)
        self.assertNotIsInstance(ctx.exception, RuntimeError)

    def test_tope_diario_cuenta_llamadas_reales_y_lanza_limite(self):
        os.environ["ATLAS_IA_MAX_DIA"] = "2"
        self._poner_codex(exec_out="Respuesta válida [1].")
        self._poner_agy()
        def leer_n():
            with open(self.uso_json, encoding="utf-8") as f:
                return json.load(f)["n"]

        r1 = pg.responder(self.con, "¿qué se pide sobre visitas a los países?")
        self.assertEqual(r1["modelo"], "codex:gpt-6-luna")
        self.assertEqual(leer_n(), 1)

        # La misma pregunta sale de la caché y no consume tope diario
        r1_cache = pg.responder(self.con, "¿qué se pide sobre visitas a los países?")
        self.assertEqual(r1_cache["respuesta"], r1["respuesta"])
        self.assertEqual(leer_n(), 1)

        r2 = pg.responder(self.con, "¿qué se pide sobre desaparición forzada?")
        self.assertEqual(r2["citas"], [1])
        self.assertEqual(leer_n(), 2)

        with self.assertRaises(RuntimeError) as ctx:
            pg.responder(self.con, "¿qué se pide sobre investigación imparcial?")
        self.assertEqual(str(ctx.exception), "limite")


if __name__ == "__main__":
    unittest.main(verbosity=2)
