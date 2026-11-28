# Servicios de ATLAS ONU en el mini PC

> **Vigente de nuevo desde el 28-11-2026.** La búsqueda en vivo, el índice de texto completo, las preguntas con IA
> (Codex CLI primero y Gemini vía `agy` como respaldo), el contador de visitas y la tanda semanal de traducciones se
> trasladaron desde `sk-atlas` al mini PC (`dignityos`), donde corren como **unidades de usuario de systemd**
> (`scripts/mini_pc/systemd/`), publicados con Tailscale Funnel en `https://dignityos.tailaa1f76.ts.net:8443`.
> La revisión diaria de datos sigue en GitHub Actions y la web estática sigue en GitHub Pages.

## Despliegue vigente (28-11-2026)

El mini PC (7 GB de RAM compartidos con DignityOS, Ollama y Mi empleo) ejecuta tres piezas como servicios de usuario
(`systemctl --user`, con `%h` en todas las unidades y `loginctl enable-linger`):

| Unidad | Qué hace | Horario / límites |
|---|---|---|
| `atlas-busqueda.service` | Búsqueda en vivo (`/buscar`, `/texto`, `/preguntar`, `/visitas`, `/salud`) en `127.0.0.1:8787`, publicada con Tailscale Funnel en el puerto `8443` | Permanente (`RuntimeMaxSec=1d`, `MemoryHigh=700M`, `MemoryMax=1G`, `Nice=5`) |
| `atlas-textos.service` + `.timer` | Descarga PDF oficiales, extrae texto e indexa (`scripts/texto_completo.py todo`) | Diario a las `03:30` (`MemoryHigh=1G`, `MemoryMax=2G`, `Nice=15`, `IOSchedulingClass=idle`) |
| `atlas-trad.service` + `.timer` | Tanda semanal de traducciones locales con Qwen3-4B y `llama-server` (`scripts/traducir_tanda.sh`); se salta si `atlas-textos.service` está activo | Domingos `14:30` (`CPUQuota=300%`, `CPUWeight=20`, `MemoryMax=4G`, `Nice=19`) |

- **Instalación paso a paso:** `scripts/mini_pc/systemd/INSTALAR.txt`.
- **Dependencias de Python fijadas:** `scripts/mini_pc/requirements.txt` (entorno en `~/.local/share/atlas-onu/venv`).
- **Datos persistentes:** `~/.local/share/atlas-onu/{textos,modelos,trad,visitas.json,ia-uso.json}` y directorios de
  aislamiento `codex-home`, `codex-vacio` y `agy-vacio`.
- **Exposición:** `tailscale funnel --bg --https=8443 http://127.0.0.1:8787` → `https://dignityos.tailaa1f76.ts.net:8443`.

---

## Historia: revisión diaria de fuentes desde el mini PC (retirada el 06-11-2026)

> La revisión diaria de fuentes (`atlas-onu.timer`) pasó el 06-11-2026 a GitHub Actions (`.github/workflows/actualizar-datos.yml`) y no hace falta reinstalarla en el mini PC. Lo que sigue queda solo como referencia histórica.

### Papel antiguo del mini PC

El mini PC es el **ejecutor principal** de la actualización: a las **12:00 y 00:00 (hora local, España)** revisa las fuentes oficiales de la ONU, valida los datos y publica en `main` solo si todo está bien. Sale por tu conexión doméstica, así que la Biblioteca Digital de la ONU no lo limita como a los servidores de GitHub.

El flujo de GitHub Actions (12:17 y 00:17 UTC) queda como **respaldo**: si el mini PC estaba apagado o falló, repite la revisión; si el mini PC ya publicó, GitHub ve que no hay nada nuevo.

> Hoy el mini PC solo ejecuta la **tarea programada**; el sitio sigue siendo estático en GitHub Pages. Si el proyecto llega a tener una API propia, se decide y documenta aparte.

## Requisitos

- Mini PC con Linux (Debian/Ubuntu o similar) con `systemd`, encendido y con internet a las 12:00 y 00:00. Desactiva la suspensión.
- Hora correcta: `timedatectl` debe mostrar tu zona (por ejemplo `Europe/Madrid`).
- Programas: `git python3 nodejs poppler-utils util-linux` y `openpyxl` de Python.

```bash
sudo apt install -y git python3 python3-openpyxl nodejs poppler-utils util-linux
```

## Pasos

1. **Crea un token de GitHub solo para este repositorio** (GitHub → Settings → Developer settings → Fine-grained tokens → *Generate new token*): repositorio `sukima-labs/atlasonu`, permiso **Contents: Read and write**, caducidad de 90 días. Cópialo; no lo compartas ni lo subas al repositorio.
2. **Clona en una carpeta dedicada** (no edites nada ahí a mano, porque cada revisión la deja idéntica a lo publicado):
   ```bash
   git clone https://TU_USUARIO:TU_TOKEN@github.com/sukima-labs/atlasonu.git ~/atlas-onu
   ```
3. **Instala el temporizador:**
   ```bash
   cd ~/atlas-onu && bash scripts/mini_pc/instalar.sh
   sudo loginctl enable-linger "$USER"     # para que corra aunque no haya sesión abierta
   ```
4. **Prueba ahora mismo** (tarda unos 8–10 minutos):
   ```bash
   systemctl --user start atlas-onu.service
   journalctl --user -u atlas-onu.service -f
   ```
5. **Comprueba el calendario:** `systemctl --user list-timers atlas-onu.timer`.

## Cómo saber si funciona

- Registros: `~/atlas-onu-logs/revision-AAAA-MM-DD.log`.
- En GitHub, los commits del mini PC aparecen como «Actualización automática (mini PC)» o «Revisión de fuentes (mini PC): sin cambios».
- Si algo falla o los datos se degradan, **no se publica nada** (las mismas salvaguardas que en GitHub: `scripts/validar_datos.py` y las pruebas de invariantes).

## Seguridad

- El token solo debe poder escribir en este repositorio y caducar. Si el mini PC se pierde, revócalo en GitHub.
- No guardes el token en el repositorio ni en capturas.
- Para desinstalar: `systemctl --user disable --now atlas-onu.timer` y borra `~/.config/systemd/user/atlas-onu.*`.

## Alternativa: «runner» propio de GitHub

También puedes registrar el mini PC como *self-hosted runner* (Settings → Actions → Runners) y hacer que el mismo flujo corra allí. Es más cómodo de gestionar, pero si el mini PC está apagado la tarea espera sin ejecutarse, por eso aquí se prefiere el temporizador como respaldo del flujo en la nube.
