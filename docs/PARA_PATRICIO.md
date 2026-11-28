# Para Patricio: qué es ATLAS ONU y qué te toca a ti

Documento de referencia de infraestructura del proyecto. Desde el **28-11-2026**, la búsqueda en vivo, el índice de texto completo, las preguntas con IA y la tanda semanal de traducciones corren en el **mini PC (`dignityos`)** como unidades de usuario de systemd (ver `docs/MINI_PC.md` y `scripts/mini_pc/systemd/INSTALAR.txt`). La ficha anterior de `sk-atlas` (`docs/PATRICIO_SK_ATLAS.md`) queda como historia.

## 1. Qué es
**ATLAS ONU – Arqueología documental**: plataforma independiente y sin fines de lucro sobre el sistema de derechos humanos de la ONU (mandatos, tratados y comités, países, historia, siglas). La autoría es solo Sukima-Labs. No es oficial de la ONU. Todo lo oficial se atribuye y se enlaza a la ONU.

Repositorio público: `sukima-labs/atlasonu`. Web: https://sukimalabs.com/atlasonu/

## 2. Qué corre y dónde (desde el 28-11-2026)

| Pieza | Dónde | Quién la lleva | Qué hace |
|---|---|---|---|
| Web (sitio estático) | GitHub Pages | GitHub (nada que mantener) | Sirve `index.html` y `data/` |
| Actualización de datos | GitHub Actions (`.github/workflows/actualizar-datos.yml`) | GitHub; cambios de workflow, por PR | Dos veces al día revisa las fuentes de la ONU, valida y publica solo `data/` en `main` |
| Búsqueda en vivo, texto completo, IA y contador | Mini PC (`dignityos`), unidad de usuario `atlas-busqueda.service` | Operaciones del mini PC | Consulta la Biblioteca Digital de la ONU (CORS), busca en textos, responde con IA (Codex CLI / Gemini `agy`) y cuenta visitas |
| Indexación diaria y traducciones semanales | Mini PC (`dignityos`), `atlas-textos.timer` (03:30) y `atlas-trad.timer` (dom. 14:30) | Operaciones del mini PC | Actualiza el índice de texto completo y traduce lo nuevo con Qwen3-4B local |
| Exposición pública | Tailscale Funnel → `https://dignityos.tailaa1f76.ts.net:8443` (puerto 8443) | Operaciones del mini PC | Publica el servicio local `127.0.0.1:8787` |
| Copias de seguridad | GitHub (código y datos) + respaldo local de `~/.local/share/atlas-onu/visitas.json` | Operaciones del mini PC | Ver `docs/RECUPERACION.md` |

## 3. Lo que es de infraestructura y lo que no
**Infraestructura** es todo lo que se queda corriendo o se expone: servicios y temporizadores de systemd (también los de usuario), cron, servidores o puertos, túneles o Funnel, DNS, configuración de Tailscale, Cloudflare o Supabase, runners de CI, copias de seguridad y secretos.

Los agentes que trabajan en clones **solo tocan git y GitHub**: ramas, commits, PR e issues. No crean ni cambian infraestructura, ni siquiera «para probar». Si algo la necesita, abren un issue con la etiqueta `infra`.

## 4. Archivo que corre en el mini PC
`scripts/mini_pc/busqueda_servicio.py`. **No lo muevas ni le cambies el nombre sin coordinarlo antes**: el despliegue de `atlas-busqueda.service` depende de esa ruta.
- Biblioteca estándar de Python (con el venv de `scripts/mini_pc/requirements.txt` activa además la búsqueda por significado con `fastembed`).
- Escucha solo en `127.0.0.1` (puerto 8787 por defecto, `ATLAS_BUSQUEDA_PUERTO`).
- El archivo del contador se fija con `ATLAS_VISITAS_ARCHIVO` (`~/.local/share/atlas-onu/visitas.json`).
- Al arrancar (`ExecStartPre`), `atlas-busqueda.service` actualiza `~/servidor-atlas` con `git pull --ff-only`; reiniciar el servicio trae el código nuevo de `main`.

## 5. Principios que no se rompen (también para la infraestructura)
1. **Gratis, abierto y privado:** todo a 0 €, código abierto, sin fuga de datos.
2. **Privacidad:** el contador guarda solo dos números agregados (total y por país). Ni IP, ni cookies, ni identificadores, ni registro de búsquedas. No añadas registros de acceso que guarden IP del visitante sin hablarlo antes (ver `docs/PRIVACIDAD.md`). Revisa que el proxy o el Funnel no las guarden más tiempo del necesario.
3. **Nada de secretos en el repositorio**, que es público. Ni tokens, ni correos, ni datos personales.
4. **No se eluden bloqueos de bots** de la ONU: el servicio ya limita el ritmo (20 consultas nuevas por minuto, caché de 1 h) para no saturarla.
5. **Las salvaguardas de datos no se saltan:** si los datos se degradan, la actualización aborta sin publicar.

## 6. Qué mirar de vez en cuando
- `https://dignityos.tailaa1f76.ts.net:8443/salud` responde.
- `systemctl --user status atlas-busqueda.service` y `systemctl --user list-timers 'atlas-*'` están activos en el mini PC.
- Existe copia reciente de `~/.local/share/atlas-onu/visitas.json` (`docs/RECUPERACION.md`).
- Los workflows de GitHub Actions están en verde (pestaña Actions). Si la revisión diaria falla varios días, avisa con un issue.
- Que el token de cualquier cosa que uses caduque y se pueda revocar.

## 7. Decisiones abiertas que te afectan
- **T44:** decidido el 08-11-2026: el Funnel sigue expuesto (ver #138 y `docs/RECUPERACION.md`, apartado Funnel).
- Traslado al mini PC (28-11-2026): unidades de usuario en `scripts/mini_pc/systemd/`.

## 8. Dónde está cada cosa
| Tema | Documento |
|---|---|
| Visión general y reglas | `docs/CONTEXTO_PARA_NUEVAS_SESIONES.md`, `AGENTS.md` |
| Quién publica los datos y cuándo | `docs/OPERACION.md` |
| Copias y restauración | `docs/RECUPERACION.md` |
| Privacidad | `docs/PRIVACIDAD.md` |
| Licencias | `docs/LICENCIA.md` |
| Despliegue vigente en el mini PC | `docs/MINI_PC.md`, `scripts/mini_pc/systemd/INSTALAR.txt` |
| Ficha histórica de `sk-atlas` (no usar) | `docs/PATRICIO_SK_ATLAS.md` |
