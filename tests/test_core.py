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
    assert slug == "perfumeria-dona-ana" and len(clave) == 12
    n = r.listar()[0]
    assert n["activo"] and n["color"] == "#0F766E" and clave not in base64.b64decode(gh.contenido).decode()
    r.activar(slug, False)
    assert r.listar()[0]["activo"] is False
    antes = r.listar()[0]["clave_hash"]
    r.nueva_clave(slug)
    assert r.listar()[0]["clave_hash"] != antes
    assert json.loads(base64.b64decode(gh.contenido))["version"] == 1


def test_no_duplica_ni_acepta_datos_malos():
    r = registro(GitHubFalso())
    r.crear("Ana", "", "general")
    for args in [("Ana", "", "general"), ("", "", "general"), ("X", "admin", "general"), ("X", "", "general", "rojo")]:
        with pytest.raises(core.MasterError):
            r.crear(*args)
    assert len(r.listar()) == 1


def test_token_sin_permiso_no_es_base_vacia():
    with pytest.raises(core.MasterError):
        registro(GitHubFalso(visible=False)).listar()


def test_reintenta_si_hay_choque():
    gh = GitHubFalso()
    gh.choques = 2
    registro(gh).crear("Ana", "", "general")
    assert len(registro(gh).listar()) == 1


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
