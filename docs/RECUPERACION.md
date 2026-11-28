# Copias de seguridad y recuperación (T45)

## Hoy (desde el 28-11-2026)
- **El código y los datos** están en GitHub (`sukima-labs/atlasonu`, público). Cualquier clon es una copia completa.
- **El mini PC (`dignityos`)**, donde corren la búsqueda en vivo, el índice de texto completo, las preguntas con IA y la tanda semanal de traducciones como unidades de usuario de systemd (`scripts/mini_pc/systemd/`), guarda sus datos locales en `~/.local/share/atlas-onu/` (el contador de visitas es `~/.local/share/atlas-onu/visitas.json` y el tope diario de IA es `~/.local/share/atlas-onu/ia-uso.json`).
- **Restaurar:** en un equipo nuevo se siguen los pasos de `scripts/mini_pc/systemd/INSTALAR.txt`, se restaura `~/.local/share/atlas-onu/visitas.json` desde la copia y el índice de texto completo se reconstruye solo con `atlas-textos.service`.
- El temporizador diario de actualización de fuentes del mini PC (`atlas-onu.timer`) sigue retirado: la revisión diaria corre en GitHub Actions.

Lo que sigue es **historia**: cómo se copiaba antes (y durante la etapa anterior en el mini PC). Sirve para recuperar una copia antigua cifrada con `age`.

## Antes: qué se copiaba y dónde (mini PC)
Cada domingo a las 03:00 (`atlas-respaldo.timer`, también al encender si estaba apagado) el mini PC crea `~/atlas-onu-respaldos/atlas-onu-AAAA-MM-DD.tar.age` y conserva las últimas 8. Contiene, **cifrado con `age`**:
- `repositorio.bundle`: todo el repositorio con todas las ramas (`git clone repositorio.bundle`).
- `extra/visitas/`: el contador de visitas (`~/.local/share/atlas-onu`).
- `extra/atlas-epu-privado/`: la copia privada de «Prepara tu EPU».

El cifrado usa una clave **pública** (`~/.config/atlas-onu/respaldo-publica.txt`). Sin la clave **privada** nadie abre la copia.

## Antes: lo que había que hacer una vez
1. **Guardar la clave privada fuera del mini PC** (gestor de contraseñas o tu otro equipo): `~/.config/atlas-onu/respaldo-privada.txt`. Hoy está también en el mini PC para poder probar la restauración; cuando la tengas a salvo, bórrala de allí. Si la pierdes y se pierde el disco, las copias no se pueden abrir.
2. **Llevar las copias a otro dispositivo** (el disco del mini PC no cuenta como copia aparte): copia `~/atlas-onu-respaldos/` a un USB o a tu otro equipo de vez en cuando (por ejemplo con `scp` por Tailscale). Los archivos ya van cifrados, así que pueden viajar sin riesgo.

## Antes: restaurar una copia del mini PC
```bash
age -d -i respaldo-privada.txt atlas-onu-AAAA-MM-DD.tar.age | tar -x     # saca repositorio.bundle y extra/
git clone repositorio.bundle ~/Documentos/atlas-onu
mkdir -p ~/.local/share/atlas-onu && cp -a extra/visitas/. ~/.local/share/atlas-onu/
cp -a extra/atlas-epu-privado ~/atlas-epu-privado
```
Después, apunta el clon al remoto (`git remote set-url origin https://github.com/sukima-labs/atlasonu.git`) y reinstala servicios y temporizadores: `bash scripts/mini_pc/instalar.sh` y `sudo loginctl enable-linger "$USER"` (detalles en `docs/MINI_PC.md`; el token de GitHub se crea de nuevo, no se copia).

## Funnel (búsqueda y contador desde fuera)
Desde el 28-11-2026 la búsqueda, el texto completo, las preguntas con IA y el contador corren en el mini PC (`atlas-busqueda.service`, `127.0.0.1:8787`), publicados con Funnel en `https://dignityos.tailaa1f76.ts.net:8443` (puerto 8443). Para activarlo: `tailscale funnel --bg --https=8443 http://127.0.0.1:8787`; para apagarlo: `tailscale funnel --https=8443 off`. Decisión de los socios (T44, 08-11-2026): sigue expuesto.

## Antes: probar que la copia sirve
`age -d -i respaldo-privada.txt <archivo> | tar -tf -` debe listar `repositorio.bundle` y `extra/`. Hecho el 31-10-2026.

## Antes: aviso
El 31-10-2026 la revisión de las 12:00 falló por «Could not resolve host: github.com» (red caída); la de las 00:00 y el respaldo de GitHub Actions la cubren. Si se repite varios días, mira `~/atlas-onu-logs/`.
