"""Recorre las pantallas de SAVA Master sin GitHub: entra, cambia de pantalla y guarda un cambio."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import core

CLAVE = "clave-de-prueba-larga"
DATOS = {
    "clientes": [
        {"slug": "tienda-demo", "nombre": "Tienda Demo", "color": "#1D4ED8", "perfil": "general", "activo": True,
         "programa": "SAVA Basic", "tipo": "Tienda general", "etapa": "prospecto",
         "url": "https://sava-basic.streamlit.app/?n=tienda-demo"},
        {"slug": "la-esquina", "nombre": "La Esquina", "color": "", "perfil": "general", "activo": False,
         "programa": "SAVA Basic", "tipo": "Tienda general", "etapa": "cliente",
         "url": "https://sava-basic.streamlit.app/?n=la-esquina"},
    ],
    "enlaces": [{"nombre": "Página de pagos", "categoria": "SAVA", "url": "https://example.com/pagar", "detalle": "Bre-B"}],
    "errores": [],
}


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    at = AppTest.from_file(str(Path(__file__).parent.parent / "app.py"), default_timeout=30)
    at.secrets.update({"MASTER_PASSWORD": CLAVE, "GITHUB_TOKEN": "token-de-prueba", "REPO_BASIC": "sava/base"})
    return at


def html(at) -> str:
    return " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))


def entrar(at):
    at.run()
    at.text_input[0].input(CLAVE)
    at.button[0].click().run()
    assert not at.exception
    return at


def test_entrada_pide_clave_y_muestra_el_lema(app):
    app.run()
    assert not app.exception
    assert "En SAVA llevamos la tecnología a tu negocio para hacerlo crecer" in html(app)
    app.text_input[0].input("mala-clave-123")
    app.button[0].click().run()
    assert any("Clave incorrecta" in e.value for e in app.error)


def test_pantallas_abren_sin_errores(app):
    at = entrar(app)
    assert "Base conectada" in html(at)
    assert "Software + IA" not in html(at) and "bajo control" not in html(at)
    next(b for b in at.button if b.label == "Crear programa").click().run()
    assert not at.exception
    assert "Elige el programa" in html(at)


def test_suspender_avisa_cambio_guardado(app, monkeypatch):
    hechos = []
    monkeypatch.setattr(core.Registro, "activar", lambda self, slug, activo: hechos.append((slug, activo)))
    at = entrar(app)
    reactivar = next(b for b in at.button if b.label == "Reactivar")
    reactivar.click().run()
    assert hechos == [("la-esquina", True)]
    assert any("Cambio guardado" in t.value for t in at.toast)


def test_sesion_vence_sin_uso(app, monkeypatch):
    at = entrar(app)
    at.session_state["ultimo"] = 0.0
    at.run()
    assert any("30 minutos" in i.value for i in at.info)


def test_clientes_y_productos_abren(monkeypatch):
    """Las pantallas se llaman directo: AppTest solo cambia de página entre archivos."""
    import sys

    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    monkeypatch.delitem(sys.modules, "app", raising=False)
    raiz = str(Path(__file__).parent.parent)
    at = AppTest.from_string(f"import sys\nsys.path.insert(0, {raiz!r})\nimport app\napp.pantalla_clientes()\n"
                             "app.pantalla_productos()\n", default_timeout=30)
    at.secrets.update({"MASTER_PASSWORD": CLAVE, "GITHUB_TOKEN": "token-de-prueba", "REPO_BASIC": "sava/base"})
    at.run()  # sin sesión abre la entrada; las dos pantallas se dibujan debajo
    assert not at.exception
    texto = html(at)
    assert "Clientes y prospectos" in texto and "Productos en línea" in texto and "Página de pagos" in texto
    assert [b.label for b in at.button].count("Gestionar") == 0  # «Gestionar» es un menú, no un botón
    assert any(b.label == "Agregar" for b in at.button)
