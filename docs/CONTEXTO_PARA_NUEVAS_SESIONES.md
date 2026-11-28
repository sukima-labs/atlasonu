# Contexto para retomar el proyecto en una sesión nueva

Lee esto primero si abres una sesión de trabajo sobre este repositorio, en cualquier clon.

## Qué es
**ATLAS ONU – Arqueología documental**: plataforma independiente y sin fines de lucro, sobre el sistema de derechos humanos de la ONU (mandatos de procedimientos especiales, tratados y comités, países, historia, siglas). Autoría: Sukima-Labs (es lo único que debe figurar como autor). No es oficial de la ONU.

- **Estado desde el 28-11-2026: el repositorio es público** y la web está en GitHub Pages (https://sukimalabs.com/atlasonu/). La búsqueda en vivo, el índice de texto completo, las preguntas con IA (Codex CLI y Gemini vía `agy`) y la tanda semanal de traducciones corren en el mini PC (`dignityos`, `https://dignityos.tailaa1f76.ts.net:8443`, unidades de usuario en `scripts/mini_pc/systemd/`); la actualización diaria de datos sigue en GitHub Actions. Reglas de infraestructura y para agentes: `AGENTS.md` en la raíz.
- Repositorio: `sukima-labs/atlasonu` (se llamaba `onu-arqueologia-documental` hasta el 08-11-2026; GitHub redirige el nombre viejo y la web vieja reenvía a la nueva desde la portada `sukima-labs.github.io`). Desde el 11-11-2026 la web está en `https://sukimalabs.com/atlasonu/` (dominio propio; `sukima-labs.github.io/atlasonu/` redirige con 301. Flujo habitual: rama de trabajo → PR → fusión en `main`.

## Cómo está hecho
Sitio estático: `index.html` + `data/atlas-data.js` y `data/atlas-actos.js` (generados; el segundo lleva el índice de actos y se carga aparte) + archivos diferidos `data/paises/<ISO>.js` y `data/tratados/<id>.js`. Datos oficiales con Python (`scripts/`), pruebas con Node y Playwright.

| Qué | Dónde |
|---|---|
| Actualización completa de datos | `bash scripts/actualizar_datos.sh` (solo en GitHub Actions, a las 12:17 y 00:17 hora de España en invierno; el temporizador del mini PC se retiró el 06-11-2026) |
| Reconstruir el catálogo | `python3 -I scripts/build_catalog.py data/fuentes/verificacion_simbolos.json <fecha>` |
| Pruebas | `node tests/smoke.cjs` · `node tests/invariantes.cjs` · `node tests/browser.cjs` (Playwright; `ATLAS_URL=<https>` para probar la web publicada) |
| Contenido propio (CC BY 4.0) | `data/siglas.json`, `data/agencias.json`, `data/sistema_onu.json`, `data/historia.json` |
| Textos literales de tratados | `scripts/fetch_tratados_texto.py` → `data/fuentes/tratados_texto.json` |

## Método y tareas pendientes
Ver `docs/COLA_DE_TAREAS.md`: una tarea por sesión, commit y push al terminar, y `/clear` antes de la siguiente.

## Reglas que no se rompen
1. **No inventar datos.** Una ruta sugerida no es un documento recuperado; una resolución no es el informe que la contiene; lo inferido se etiqueta.
2. **Todo lo oficial es de la ONU** y se atribuye y enlaza. Lo de elaboración propia se marca como tal.
3. **Las salvaguardas abortan sin publicar** si falla la red o los datos se degradan (`validar_datos.py`, pruebas de invariantes). No se saltan.
4. **No eludir bloqueos de bots** (por ejemplo, OHCHR bloquea clientes automáticos): no se simula un navegador; se enlaza al original.
5. **Privacidad:** no incluir en el repositorio grabaciones, transcripciones ni resúmenes de clases, ni datos personales de docentes u otras personas.
6. **Licencias:** código AGPL-3.0 con autoría visible obligatoria (`NOTICE.md`), contenido propio CC BY 4.0, datos de la ONU sin relicenciar (`docs/LICENCIA.md`).
7. **Pruebas antes de publicar**, y las cifras del README y de `audit/AUDITORIA.md` se mantienen al día.

## Estado
Pantallas: Panorama (portada), Explorar mandatos, Cómo funciona la ONU (mapa, familia de 41 entidades, ¿ante quién reclamo?, descifrador de símbolos), Su historia (línea de tiempo), Países (196 fichas con documentos oficiales), Tratados y comités (texto literal de 8 instrumentos), Siglas y códigos (una entrada con tres pestañas: siglas (145), Cómo leer un código y tabla de nomenclatura), Arqueología, Recuperar documentos, Otros mecanismos, Selección de titulares, Datos y calidad (cifras del catálogo y novedades; salieron de la portada, T80), Alertas de verificación (con panel de exactitud de números), Fuentes y alcance. El menú va en 5 bloques con título fijo (T78); DIGNITYOS está en su pantalla y como franja al final de la portada.

## Pendiente (por orden de interés)
1. Jurisprudencia: ya están las observaciones/recomendaciones generales con símbolo `…/GC/n` (T35); faltan las anteriores (HRI/GEN/1/Rev.), títulos en español y los dictámenes.
2. Recomendaciones del EPU por país (aceptadas / «tomó nota»).
3. ODS cruzados con tratados; sistemas regionales; Consejo de Seguridad y derechos humanos; financiación; composición del Consejo de Derechos Humanos.
4. Fragmentos literales de resoluciones con página; mandatos extinguidos.
5. Explicaciones en lenguaje sencillo revisadas por un especialista; accesibilidad con lector de pantalla y prueba en teléfonos reales.
6. Comunicaciones individuales de los relatores: la base de OHCHR no permite consulta automática; solo se enlaza.

## Cosas a vigilar
- La Biblioteca Digital de la ONU limita el ritmo de consultas: el verificador reintenta, y si fallan pocas consultas conserva lo ya verificado (aborta si pasan del 3 %).
- El contador de visitas es propio: lo sirve `atlas-busqueda.service` (unidad de usuario en el mini PC, `/visita` suma y `/visitas` lee), y guarda solo total y cifra por país en `~/.local/share/atlas-onu/visitas.json` (sin IP ni cookies); no cuenta en pruebas, en copias locales ni con `?sinvisita`.
- Las capturas de `audit/` solo se regeneran con `ATLAS_CAPTURAS=1 node tests/browser.cjs`.
