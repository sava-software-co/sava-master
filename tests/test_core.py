import base64
import json

import pytest

import core


class Resp:
    def __init__(self, status, datos=None):
        self.status_code, self._datos = status, datos

    def json(self):
        return self._datos


class GitHubFalso:
    def __init__(self, visible=True):
        self.contenido, self.sha, self.visible, self.choques = None, 0, visible, 0

    def get(self, url, **_):
        if not url.endswith(".json"):
            return Resp(200 if self.visible else 404)
        if self.contenido is None:
            return Resp(404)
        return Resp(200, {"content": self.contenido, "sha": str(self.sha)})

    def put(self, url, json=None, **_):
        if self.choques:
            self.choques -= 1
            return Resp(409)
        self.contenido, self.sha = json["content"], self.sha + 1
        return Resp(200)


def registro(gh):
    return core.Registro("sava/base", "token-de-prueba", session=gh)


def test_crear_suspender_y_cambiar_clave():
    gh = GitHubFalso()
    r = registro(gh)
    slug, clave = r.crear("Perfumería Doña Ana", "", "perfumeria", "#0f766e")
    clave = clave["Clave"]
    assert slug == "perfumeria-dona-ana" and len(clave) == 12
    n = r.negocios(r.leer()[0])[0]
    assert n["activo"] and n["color"] == "#0F766E" and clave not in base64.b64decode(gh.contenido).decode()
    r.activar(slug, False)
    assert r.negocios(r.leer()[0])[0]["activo"] is False
    antes = r.leer()[0]["negocios"][0]["clave_hash"]
    r.nueva_clave(slug)
    assert r.leer()[0]["negocios"][0]["clave_hash"] != antes
    assert json.loads(base64.b64decode(gh.contenido))["version"] == 1


def test_no_duplica_ni_acepta_datos_malos():
    r = registro(GitHubFalso())
    r.crear("Ana", "", "general")
    for args in [("Ana", "", "general"), ("", "", "general"), ("X", "admin", "general"), ("X", "", "general", "rojo")]:
        with pytest.raises(core.MasterError):
            r.crear(*args)
    assert len(r.negocios(r.leer()[0])) == 1


def test_token_sin_permiso_no_es_base_vacia():
    with pytest.raises(core.MasterError):
        registro(GitHubFalso(visible=False)).leer()


def test_reintenta_si_hay_choque():
    gh = GitHubFalso()
    gh.choques = 2
    registro(gh).crear("Ana", "", "general")
    assert len(registro(gh).leer()[0]["negocios"]) == 1


def test_candado_bloquea_tras_cinco_fallos():
    ahora = [0.0]
    c = core.Candado(reloj=lambda: ahora[0])
    for _ in range(5):
        assert not c.probar("mala", "clave-correcta")
    assert not c.probar("clave-correcta", "clave-correcta") and c.minutos_bloqueado() == 15
    ahora[0] = 901
    assert c.probar("clave-correcta", "clave-correcta")


def test_catalogo_agrega_marca_y_quita_sin_perder_datos():
    c = core.Catalogo("sava/base", "token-de-prueba", session=GitHubFalso())
    c.agregar("Demo", "Demos", "https://ejemplo.test/a", "para probar")
    c.marcar("SAVA Basic/ana", "prospecto")
    datos = c.leer()[0]
    assert datos["etapas"] == {"SAVA Basic/ana": "prospecto"} and len(datos["enlaces"]) == 1
    for url in ["http://x.test", "javascript:alert(1)", "https://ejemplo.test/a", "https://a b"]:
        with pytest.raises(core.MasterError):
            c.agregar("Otro", "Demos", url)
    c.quitar("https://ejemplo.test/a")
    assert c.leer()[0]["enlaces"] == [] and c.leer()[0]["etapas"]


def test_leer_todo_une_programas_y_sigue_si_uno_falla():
    basic, cat = GitHubFalso(), GitHubFalso()
    registro(basic).crear("Tienda Uno", "", "general", "#0F766E")
    c = core.Catalogo("sava/base", "token-de-prueba", session=cat)
    c.marcar("SAVA Basic/tienda-uno", "prospecto")
    datos = core.leer_todo({"SAVA Basic": registro(basic), "SAVA Stock": registro(GitHubFalso(visible=False))}, c)
    uno = datos["clientes"][0]
    assert uno["url"].endswith("/?n=tienda-uno") and core.estado(uno) == "Prospecto"
    assert "clave_hash" not in uno
    assert len(datos["errores"]) == 1 and datos["errores"][0].startswith("SAVA Stock")


def test_productos_no_repite_y_busca_sin_tildes():
    cliente = {"slug": "uno", "nombre": "Panadería Uno", "url": "https://a.test/?n=uno", "programa": "SAVA Basic",
               "tipo": "Tienda general", "activo": True, "etapa": "cliente"}
    enlaces = [{"nombre": "Repetido", "categoria": "Demos", "url": "https://a.test/?n=uno"},
               {"nombre": "Web", "categoria": "SAVA", "url": "https://web.test", "detalle": "Prospectos"},
               {"nombre": "Malo", "categoria": "SAVA", "url": "javascript:alert(1)"}]
    todos = core.productos([cliente], enlaces)
    assert [e["nombre"] for e in todos] == ["Web", "Panadería Uno"]
    assert [e["nombre"] for e in core.buscar(todos, "PANADERIA basic")] == ["Panadería Uno"]
    assert len(core.buscar(todos, "")) == 2 and core.buscar(todos, "nada") == []


def test_texto_legible_y_saludo():
    assert core.texto_sobre("#1D4ED8") == "#FFFFFF" and core.texto_sobre("#FDE047") == "#0D1117"
    assert [core.saludo(h) for h in (6, 12, 19, 2)] == ["Buenos días", "Buenas tardes", "Buenas noches", "Buenas noches"]


def test_fidelizacion_crea_con_dos_pin_y_conserva_lo_que_habia():
    gh = GitHubFalso()
    r = core.abrir_registro("SAVA Fidelización", "sava/base", "token-de-prueba", session=gh)
    previo = {"slug": "muestra-demo", "name": "Muestra", "active": True, "nfc_enabled": True, "otro": 1}
    r.actualizar(lambda d: d.update(tenants=[previo]), "inicio")
    slug, pines = r.crear("Barbería Uno", "")
    assert slug == "barberia-uno" and [len(p) for p in pines.values()] == [6, 8]
    guardado = base64.b64decode(gh.contenido).decode()
    assert not any(p in guardado for p in pines.values())
    datos = r.leer()[0]
    assert datos["tenants"][0] == previo and datos["tenants"][1]["data_path"] == "data/negocios/barberia-uno.xlsx"
    antes = datos["tenants"][1]["admin_pin_hash"]
    r.activar(slug, False)
    r.nueva_clave(slug)
    despues = r.leer()[0]["tenants"][1]
    assert despues["active"] is False and despues["admin_pin_hash"] != antes
    for malo in ("mostrador", "a", "Con Espacio"):
        with pytest.raises(core.MasterError):
            r.crear("Otro", malo)
    c = core.Catalogo("sava/base", "token-de-prueba", session=GitHubFalso())
    clientes = core.leer_todo({"SAVA Fidelización": r}, c)["clientes"]
    assert [core.estado(x) for x in clientes] == ["Prospecto", "Suspendido"]


class GitHubInestable(GitHubFalso):
    """Falla las primeras lecturas como lo haría una red lenta o un GitHub ocupado."""

    def __init__(self, fallos):
        super().__init__()
        self.fallos, self.lecturas = list(fallos), 0

    def get(self, url, **extra):
        self.lecturas += 1
        if self.fallos:
            fallo = self.fallos.pop(0)
            if fallo == "red":
                raise core.requests.ConnectionError("corte")
            return Resp(fallo)
        return super().get(url, **extra)


def test_lectura_se_recupera_de_fallos_pasajeros(monkeypatch):
    monkeypatch.setattr(core.ArchivoJson, "_dormir", staticmethod(lambda _s: None))
    gh = GitHubInestable(["red", 503])
    gh.contenido = base64.b64encode(json.dumps({"negocios": []}).encode()).decode()
    assert registro(gh).leer() == ({"negocios": []}, "0")
    assert gh.lecturas == 3


def test_lectura_avisa_si_la_falla_sigue(monkeypatch):
    monkeypatch.setattr(core.ArchivoJson, "_dormir", staticmethod(lambda _s: None))
    with pytest.raises(core.MasterError, match="Sin conexión"):
        registro(GitHubInestable(["red", "red", "red"])).leer()
    with pytest.raises(core.MasterError, match="502"):
        registro(GitHubInestable([502, 502, 502])).leer()


def test_escritura_no_se_repite_sola(monkeypatch):
    monkeypatch.setattr(core.ArchivoJson, "_dormir", staticmethod(lambda _s: None))

    class SinRed(GitHubFalso):
        envios = 0

        def put(self, url, json=None, **_):
            self.envios += 1
            raise core.requests.Timeout("lento")

    gh = SinRed()
    with pytest.raises(core.MasterError, match="Sin conexión"):
        registro(gh).crear("Tienda La Esquina", "", "general")
    assert gh.envios == 1


def test_sesion_y_aviso_de_guardado():
    assert core.sesion_vigente(1000.0, 1000.0 + 29 * 60)
    assert not core.sesion_vigente(1000.0, 1000.0 + 31 * 60)
    assert not core.sesion_vigente(None, 5.0)
    assert not core.sesion_vigente(2000.0, 1000.0)  # reloj hacia atrás: se pide la clave otra vez
    assert core.aviso_guardado("Tienda  quedó activa") == "Cambio guardado · Tienda quedó activa"
    assert core.aviso_guardado() == "Cambio guardado"
