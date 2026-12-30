# SAVA Master

Panel de SAVA para crear, suspender y dar clave nueva a los clientes de SAVA Basic, SAVA Stock
y SAVA Fidelización, sin abrir un repositorio por cliente. El código no lleva claves ni datos: todo vive en Secrets y en
las bases privadas.

## Desplegar en Streamlit Community Cloud
1. New app → este repositorio → rama `main` → archivo `app.py`.
2. En Secrets, pegue lo de `.streamlit/secrets.toml.example` con sus valores reales.
3. El `GITHUB_TOKEN` debe ser fine-grained, limitado a las bases de datos, con `Contents: Read and write`.
4. `REPO_BASIC` y `REPO_STOCK` son los mismos `GITHUB_REPO` que usa cada programa.

## Probar
`pip install -r requirements.txt pytest ruff && ruff check . && pytest` (incluye un recorrido de las pantallas sin GitHub)

## Pendiente
- Logo del cliente y datos de ejemplo al crear (los de Fidelización se ponen en Administración del negocio).

## Pantallas
- **Inicio:** las cuatro tareas de siempre y lo que está por atender.
- **Crear:** tres pasos con vista previa. En Fidelización los PIN salen solos o los escribe SAVA.
- **Clientes:** una tarjeta por negocio con todo lo que se le vendió (programas y páginas de pago). «Administrar» abre
  enlace y QR, PIN o clave, suspender, prospecto o cliente y, en las páginas de pago, la llave oficial (solo lectura).
  Se juntan por nombre o por el campo `negocio` de `master/catalogo.json`.
- **PIN y claves:** cambia el PIN del mostrador, el de administración o los dos, y la clave de Basic y Stock.
- **Seguridad:** revisión en vivo de cada base (privada, permiso, últimos cambios) y del cifrado de cada acceso.
  Si existe `master/auditoria.json` en la base privada, muestra también el último informe de auditoría.
- **Respaldo:** en Seguridad, un ZIP con todas las bases conectadas; pide otra vez la clave maestra.
- **Enlaces:** todo lo que está en línea.

El diseño (`ui.py`) sigue la página de pagos de SAVA. La barra de Streamlit va oculta.
Tras cada guardado sale el aviso «Cambio guardado». Seguridad: ver `SECURITY.md`. Las lecturas de GitHub se guardan 5 minutos y se refrescan al guardar un cambio. Los enlaces y las etapas viven en `master/catalogo.json` de un repositorio privado, nunca aquí.

## Programas
SAVA Basic y Stock (clave) y SAVA Fidelización (PIN del mostrador y de administración). Fidelización aparece al agregar `REPO_FIDELIZACION` y `GITHUB_TOKEN_FIDELIZACION` en Secrets.
