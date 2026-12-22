# SAVA Master

Panel de SAVA para crear, suspender y dar clave nueva a los clientes de SAVA Basic y SAVA Stock,
sin abrir un repositorio por cliente. El código no lleva claves ni datos: todo vive en Secrets y en
las bases privadas.

## Desplegar en Streamlit Community Cloud
1. New app → este repositorio → rama `main` → archivo `app.py`.
2. En Secrets, pegue lo de `.streamlit/secrets.toml.example` con sus valores reales.
3. El `GITHUB_TOKEN` debe ser fine-grained, limitado a las bases de datos, con `Contents: Read and write`.
4. `REPO_BASIC` y `REPO_STOCK` son los mismos `GITHUB_REPO` que usa cada programa.

## Probar
`pip install -r requirements.txt pytest ruff && ruff check . && pytest`

## Pendiente
- SAVA Fidelización, logo del cliente y datos de ejemplo.

## Pantallas
Inicio (panel de dirección), Crear (con vista previa), Clientes (suspender, clave nueva, prospecto o cliente) y Productos (enlaces en línea). Diseño claro en `ui.py` y `.streamlit/config.toml`. Las lecturas de GitHub se guardan 5 minutos y se refrescan al guardar un cambio. Los enlaces y las etapas viven en `master/catalogo.json` de un repositorio privado, nunca aquí.

## Programas
SAVA Basic y Stock (clave) y SAVA Fidelización (PIN del mostrador y de administración). Fidelización aparece al agregar `REPO_FIDELIZACION` y `GITHUB_TOKEN_FIDELIZACION` en Secrets.
