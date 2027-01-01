"""Recorre las pantallas de SAVA Master sin GitHub: entra, cambia de pantalla y guarda un cambio."""

import time
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import core

CLAVE = "clave-de-prueba-larga"
DATOS = {
    "clientes": [
        {"slug": "tienda-demo", "nombre": "Tienda Demo", "color": "#1D4ED8", "perfil": "general", "activo": True, "acceso": {"clave": "fuerte"},
         "programa": "SAVA Basic", "tipo": "Tienda general", "etapa": "prospecto",
         "url": "https://sava-basic.streamlit.app/?n=tienda-demo"},
        {"slug": "la-esquina", "nombre": "La Esquina", "color": "", "perfil": "general", "activo": False, "acceso": {"clave": "fuerte"},
         "programa": "SAVA Basic", "tipo": "Tienda general", "etapa": "cliente",
         "url": "https://sava-basic.streamlit.app/?n=la-esquina"},
    ],
    "enlaces": [{"nombre": "Página de pagos", "categoria": "SAVA", "url": "https://example.com/pagar", "detalle": "Bre-B"}],
    "errores": [],
}


@pytest.fixture(autouse=True)
def sin_cache():
    st.cache_data.clear()  # las lecturas se guardan 5 minutos y pasarían de una prueba a otra


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    at = AppTest.from_file(str(Path(__file__).parent.parent / "app.py"), default_timeout=30)
    at.secrets.update({"MASTER_PASSWORD": CLAVE, "GITHUB_TOKEN": "token-de-prueba", "REPO_BASIC": "sava/base"})
    return at


def html(at) -> str:
    return " ".join(str(getattr(e, "proto", "")) for e in at.get("html"))


FID = {"slug": "barberia-uno", "nombre": "Barbería Uno", "color": "", "perfil": "sellos", "activo": True,
       "acceso": {"mostrador": "fuerte", "administracion": "sin"}, "programa": "SAVA Fidelización",
       "tipo": "Tarjeta de sellos", "etapa": "cliente", "url": "https://sava-fidelizacion.streamlit.app/?n=barberia-uno"}


def directo(monkeypatch, llamada: str):
    """Dibuja una sola pantalla o ventana: AppTest solo cambia de página entre archivos."""
    import sys

    monkeypatch.delitem(sys.modules, "app", raising=False)
    raiz = str(Path(__file__).parent.parent)
    at = AppTest.from_string(f"import sys\nsys.path.insert(0, {raiz!r})\nimport app\n{llamada}\n", default_timeout=30)
    at.secrets.update({"MASTER_PASSWORD": CLAVE, "GITHUB_TOKEN": "token-de-prueba", "REPO_BASIC": "sava/base",
                       "REPO_FIDELIZACION": "sava/fid", "GITHUB_TOKEN_FIDELIZACION": "token-de-prueba"})
    at.session_state["ultimo"] = time.time()
    return at.run()


def ficha(monkeypatch, cliente: dict):
    negocio = core.agrupar([cliente], [])[0]
    return directo(monkeypatch, f"app.ventana_negocio({negocio!r})")


def entrar(at):
    at.run()
    at.text_input[0].input(CLAVE)
    at.button[0].click().run()
    assert not at.exception
    return at


def test_entrada_pide_clave_y_muestra_el_lema(app):
    app.run()
    assert not app.exception
    assert "SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer" in html(app)
    app.text_input[0].input("mala-clave-123")
    app.button[0].click().run()
    assert any("Clave incorrecta" in e.value for e in app.error)


def test_pantallas_abren_sin_errores(app):
    at = entrar(app)
    assert "Base conectada" in html(at)
    assert "Software + IA" not in html(at) and "bajo control" not in html(at)
    assert "Para un prospecto o un cliente, en tres pasos." in html(at)


def test_crear_abre_sin_errores(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    at = directo(monkeypatch, "app.crear()")
    assert not at.exception and "Elige el programa" in html(at)


def test_reactivar_avisa_cambio_guardado(monkeypatch):
    hechos = []
    monkeypatch.setattr(core.Registro, "activar", lambda self, slug, activo: hechos.append((slug, activo)))
    at = ficha(monkeypatch, DATOS["clientes"][1])
    at.segmented_control[0].set_value("Estado").run()
    next(b for b in at.button if b.label == "Reactivar programa").click().run()
    assert hechos == [("la-esquina", True)]
    assert not at.exception and any(t.value.startswith("Cambio guardado") for t in at.toast)
    assert at.segmented_control[0].value == "Estado"  # la ventana sigue abierta en la misma sección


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
    assert "Todo lo vendido a cada negocio" in texto and "Enlaces de SAVA" in texto and "Página de pagos" in texto
    assert [b.label for b in at.button].count("Administrar") == 2
    assert any(b.label == "Agregar" for b in at.button)


PAGO = {"nombre": "Barbería Uno", "categoria": "Páginas de pago", "url": "https://example.com/pagar-uno", "detalle": "Buga"}


def test_clientes_muestra_tambien_las_paginas_de_pago(monkeypatch):
    otra = PAGO | {"nombre": "Zapatería Dos", "url": "https://example.com/pagar-dos"}
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: {"clientes": [FID], "enlaces": [PAGO, otra], "errores": []})
    at = directo(monkeypatch, "app.pantalla_clientes()")
    texto = html(at)
    assert not at.exception
    assert [b.label for b in at.button].count("Administrar") == 2  # la barbería sale una vez, con sus dos productos
    assert "https://example.com/pagar-uno" in texto and "https://example.com/pagar-dos" in texto


def test_ficha_de_pagina_de_pago_muestra_la_llave_oficial(monkeypatch):
    monkeypatch.setattr(core, "leer_datos_pago", lambda *_a: {PAGO["url"]: {"llave": "@uno123", "titular": "Persona de Prueba"}})
    negocio = core.agrupar([FID], [PAGO])[0]
    at = directo(monkeypatch, f"app.ventana_negocio({negocio!r})")
    assert not at.exception and "@uno123" not in html(at)
    at.pills[0].set_value(PAGO["url"]).run()
    assert not at.exception and "@uno123" in html(at)
    assert any(PAGO["url"] in c.value for c in at.code)


def test_pin_se_cambia_y_se_muestra_una_vez(monkeypatch):
    pedidos = []
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS | {"clientes": [FID]})
    monkeypatch.setattr(core.RegistroFidelizacion, "cambiar_pin", lambda self, slug, roles, elegidos: pedidos.append(
        (slug, list(roles), elegidos)) or {"PIN del mostrador": "840275"})
    at = directo(monkeypatch, "app.pantalla_pin()")
    assert not at.exception
    next(b for b in at.button if b.label == "Cambiar PIN del mostrador").click().run()
    assert pedidos == [("barberia-uno", ["mostrador"], {})]
    assert any("PIN del mostrador: 840275" in c.value for c in at.code)
    next(b for b in at.button if b.label == "Ya lo copié").click().run()
    assert not at.exception and not at.code


def test_pin_escrito_malo_no_guarda(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS | {"clientes": [FID]})
    monkeypatch.setattr(core.RegistroFidelizacion, "_cambiar", lambda *_a, **_k: pytest.fail("no debía guardar"))
    at = directo(monkeypatch, "app.pantalla_pin()")
    next(s for s in at.segmented_control if s.label == "¿Cómo lo quieres?").set_value("propio").run()
    boton = "Cambiar PIN del mostrador"
    assert next(b for b in at.button if b.label == boton).disabled
    next(t for t in at.text_input if t.label == "PIN del mostrador").input("123456").run()
    next(b for b in at.button if b.label == boton).click().run()
    assert any("fácil de adivinar" in e.value for e in at.error)


def test_seguridad_muestra_lo_pendiente(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS | {"clientes": [FID]})
    monkeypatch.setattr(core, "auditar", lambda *_a: {"bases": [{"programa": "SAVA Basic", "revisiones": [
        core.hallazgo("ok", "Base privada", "bien")], "cambios": [
            {"fecha": "2026-12-29T23:00:00Z", "texto": "negocios: alta de x"}]}], "informe": {}})
    at = directo(monkeypatch, "app.pantalla_seguridad()")
    texto = html(at)
    assert not at.exception
    assert "Hay algo urgente" in texto and "Falta el PIN de administraci" in texto and "29/12/2026 18:00" in texto


def test_sin_fidelizacion_dice_que_falta(app):
    at = entrar(app)
    assert any("REPO_FIDELIZACION" in i.value and "GITHUB_TOKEN_FIDELIZACION" in i.value for i in at.info)


def test_guardar_con_la_sesion_vencida_no_cambia_nada(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS | {"clientes": [FID]})
    monkeypatch.setattr(core.RegistroFidelizacion, "cambiar_pin", lambda *_a, **_k: pytest.fail("sesión vencida"))
    at = directo(monkeypatch, "app.pantalla_pin()")
    at.session_state["ultimo"] = 0.0
    next(b for b in at.button if b.label == "Cambiar PIN del mostrador").click().run()
    assert not at.exception and not at.code


def test_respaldo_exige_la_clave_maestra(monkeypatch):
    hechos = []
    monkeypatch.setattr(core, "respaldar", lambda fuentes: hechos.append(list(fuentes)) or b"zip")
    at = directo(monkeypatch, "app.ventana_respaldo()")
    for clave in ("mala-clave-123", CLAVE):
        assert hechos == []
        next(t for t in at.text_input if t.label.startswith("Vuelve")).input(clave)
        next(b for b in at.button if b.label == "Preparar respaldo").click().run()
        if clave != CLAVE:
            assert any("Clave incorrecta" in e.value for e in at.error)
    assert not at.exception and hechos == [["SAVA Basic", "SAVA Fidelización", "Catálogo"]]


def test_un_doble_toque_al_crear_no_pierde_la_clave(monkeypatch):
    creados = []
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    monkeypatch.setattr(core.Registro, "crear", lambda self, *_a: creados.append(1) or ("cafe", {"Clave": f"clave-{len(creados)}"}))
    monkeypatch.setattr(core.Catalogo, "marcar", lambda *_a: None)
    at = directo(monkeypatch, "app.crear()")
    next(t for t in at.text_input if t.label == "Nombre del negocio").input("Café").run()
    at.session_state["ficha-crear"] = "misma"
    import app
    app.una_vez().hacer("misma", lambda: core.Registro.crear(None))  # el primer toque ya había guardado
    next(b for b in at.button if b.label == "Crear programa").click().run()
    assert not at.exception and len(creados) == 1
    assert at.session_state["nuevo"]["claves"] == {"Clave": "clave-1"}


def test_filtros_y_datos_escritos_no_se_reinician(monkeypatch):
    datos = {"clientes": [DATOS["clientes"][0], DATOS["clientes"][1]], "enlaces": [], "errores": []}
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: datos)
    at = directo(monkeypatch, "app.pantalla_clientes()")
    at.pills(key="clientes_filtro").set_value("Suspendidos").run()
    datos["clientes"] = [DATOS["clientes"][0], DATOS["clientes"][1], FID | {"activo": False}]
    st.cache_data.clear()
    at.run()  # el grupo pasa de 1 a 2 y el filtro sigue donde estaba
    assert at.pills(key="clientes_filtro").value == "Suspendidos"
    at = directo(monkeypatch, "app.crear()")
    next(t for t in at.text_input if t.key == "crear_slug").input("mi-enlace").run()
    next(t for t in at.text_input if t.key == "crear_nombre").input("Otro nombre").run()
    assert next(t for t in at.text_input if t.key == "crear_slug").value == "mi-enlace"


def test_salir_borra_la_sesion_del_navegador(app):
    at = entrar(app)
    ficha = at.session_state["ficha_sesion"]
    assert CLAVE not in ficha
    next(b for b in at.button if b.label == "Salir").click().run()
    assert not at.exception and at.session_state["dentro"] is False
    assert "max-age=0" in html(at)


def test_prepara_la_linea_cifrada_sin_mostrar_la_clave(monkeypatch):
    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    at = directo(monkeypatch, "app.panel_clave_maestra()")
    campos = {t.label: t for t in at.text_input}
    campos["Clave maestra nueva"].input("maestra-inventada-7")
    campos["Repítela"].input("maestra-inventada-7")
    next(b for b in at.button if b.label == "Preparar la línea").click().run()
    assert not at.exception
    assert at.code[0].value.startswith('MASTER_PASSWORD = "pbkdf2$600000$') and "inventada" not in at.code[0].value


def recargada(ficha):
    """Otra visita del mismo navegador: Streamlit Cloud no entrega cookies, responde el lector."""
    at = AppTest.from_file(str(Path(__file__).parent.parent / "app.py"), default_timeout=30)
    at.secrets.update({"MASTER_PASSWORD": CLAVE, "GITHUB_TOKEN": "token-de-prueba", "REPO_BASIC": "sava/base"})
    at.session_state["lector"] = {"respuesta": {"ficha": ficha}}
    return at.run()


def test_recargar_no_pide_la_clave_y_salir_si_cierra(app, monkeypatch):
    del_servidor = core.Sesiones()  # una sola memoria para todas las visitas, como en el servidor
    monkeypatch.setattr(core, "Sesiones", lambda: del_servidor)
    at = entrar(app)
    ficha = at.session_state["ficha_sesion"]
    otra = recargada(ficha)
    assert not otra.exception and otra.session_state["dentro"] is True
    assert recargada("inventada").session_state["dentro"] is False
    assert recargada("").session_state["dentro"] is False
    next(b for b in otra.button if b.label == "Salir").click().run()
    assert recargada(ficha).session_state["dentro"] is False


@pytest.mark.parametrize("falla", [False, True])
def test_crear_con_logo(monkeypatch, falla):
    from tests.test_core import imagen

    guardados = []

    def guardar(self, slug, png):
        if falla:
            raise core.MasterError("no")
        guardados.append((slug, png[:4]))

    monkeypatch.setattr(core, "leer_todo", lambda *_a, **_k: DATOS)
    monkeypatch.setattr(core.Registro, "crear", lambda self, *_a: ("cafe", {"Clave": "clave-1"}))
    monkeypatch.setattr(core.Registro, "guardar_logo", guardar)
    monkeypatch.setattr(core.Catalogo, "marcar", lambda *_a: None)
    at = directo(monkeypatch, "app.crear()")
    next(t for t in at.text_input if t.label == "Nombre del negocio").input("Café").run()
    at.get("file_uploader")[0].set_value(("logo.png", imagen(), "image/png")).run()
    next(b for b in at.button if b.label == "Crear programa").click().run()
    assert not at.exception and at.session_state["nuevo"]["claves"] == {"Clave": "clave-1"}
    assert at.session_state["nuevo"]["logo"] == ("no" if falla else "si")
    assert guardados == ([] if falla else [("cafe", b"\x89PNG")])
    assert any("el logo no se guardó" in w.value for w in at.warning) is falla
