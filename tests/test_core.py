import base64
import hashlib
import io
import json

import pytest
from PIL import Image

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


def verificar(pin, guardado):
    """Misma comprobación que hace SAVA Fidelización (check_pin_hash en sava_loyalty/tenants.py)."""
    algoritmo, vueltas, sal, resumen = guardado.split("$")
    calculado = core.hashlib.pbkdf2_hmac("sha256", pin.encode(), base64.b64decode(sal), int(vueltas))
    return algoritmo == "pbkdf2_sha256" and calculado == base64.b64decode(resumen)


def fidelizacion(gh):
    return core.RegistroFidelizacion("sava/base", "token-de-prueba", session=gh)


def test_cambiar_un_pin_no_toca_el_otro():
    r = fidelizacion(GitHubFalso())
    slug, _ = r.crear("Barbería Uno", "", elegidos={"mostrador": "840275", "administracion": "73519046"})
    antes = r.leer()[0]["tenants"][0]
    assert verificar("840275", antes["staff_pin_hash"]) and verificar("73519046", antes["admin_pin_hash"])
    assert r.cambiar_pin(slug, ["mostrador"], {"mostrador": " 905172 "}) == {"PIN del mostrador": "905172"}
    despues = r.leer()[0]["tenants"][0]
    assert verificar("905172", despues["staff_pin_hash"]) and not verificar("840275", despues["staff_pin_hash"])
    assert {k: v for k, v in despues.items() if k != "staff_pin_hash"} == {
        k: v for k, v in antes.items() if k != "staff_pin_hash"}
    with pytest.raises(core.MasterError):
        r.cambiar_pin(slug, [])


@pytest.mark.parametrize("pin", ["12345", "1234567890123", "12a456", "111111", "123456", "987654", "٤٥٦٧٨٩"])
def test_pin_malo_no_se_guarda(pin):
    gh = GitHubFalso()
    r = fidelizacion(gh)
    r.crear("Barbería Uno", "")
    antes = gh.sha
    with pytest.raises(core.MasterError):
        r.cambiar_pin("barberia-uno", ["mostrador"], {"mostrador": pin})
    assert gh.sha == antes


def test_solo_los_demos_vuelven_al_pin_de_la_app():
    r = fidelizacion(GitHubFalso())
    for nombre, slug in [("Perfumes", "perfumes-demo"), ("Barbería Uno", "")]:
        r.crear(nombre, slug)
    r.usar_pin_compartido("perfumes-demo")
    demo, cliente = r.negocios(r.leer()[0])
    assert set(demo["acceso"].values()) == {"compartido"} and set(cliente["acceso"].values()) == {"fuerte"}
    with pytest.raises(core.MasterError):
        r.usar_pin_compartido("barberia-uno")


def test_nivel_y_revision_de_accesos():
    assert core.nivel_hash("") == "sin" and core.nivel_hash("texto-plano") == "debil"
    assert core.nivel_hash("pbkdf2$1000$aa$bb") == "debil" and core.nivel_hash(core.hashear("x")) == "fuerte"
    base = {"programa": "SAVA Fidelización"}
    r = core.revisar_clientes([
        base | {"nombre": "A", "acceso": {"mostrador": "debil", "administracion": "fuerte"}},
        base | {"nombre": "B", "acceso": {"mostrador": "sin", "administracion": "sin"}},
        base | {"nombre": "C", "acceso": {"mostrador": "compartido", "administracion": "compartido"}}])
    assert [(h["titulo"], h["nivel"]) for h in r] == [("B", "riesgo"), ("A", "atencion")]


def test_revisar_base_avisa_publica_y_permiso_por_vencer():
    ahora = core.datetime(2026, 12, 29, tzinfo=core.UTC)
    info = {"privada": False, "historial": True, "cambios": [], "vence": core.leer_vencimiento("2027-01-10 05:00:00 UTC")}
    assert [h["nivel"] for h in core.revisar_base("SAVA Basic", info, ahora)] == ["riesgo", "atencion"]
    bien = info | {"privada": True, "vence": core.leer_vencimiento("2027-03-22 00:00:00 -0500")}
    assert core.peor(h["nivel"] for h in core.revisar_base("SAVA Basic", bien, ahora)) == "ok"
    assert core.leer_vencimiento("") is None


def test_permiso_sin_vencimiento_no_es_alerta():
    """Joseph crea los permisos sin vencimiento: no deben salir como pendiente."""
    info = {"privada": True, "historial": True, "cambios": [], "vence": None}
    hallazgos = core.revisar_base("SAVA Basic", info, core.datetime(2027, 1, 1, tzinfo=core.UTC))
    assert {h["nivel"] for h in hallazgos} == {"ok"}
    assert "sin vencimiento" in hallazgos[-1]["titulo"]


def test_auditar_sigue_si_una_base_falla_y_limpia_el_informe():
    class Base:
        def __init__(self, falla):
            self.falla = falla

        def revisar_base(self):
            if self.falla:
                raise core.MasterError("sin permiso")
            return {"privada": True, "historial": True, "cambios": [], "vence": None}

    class Informe:
        def leer(self):
            return {"fecha": "2026-12-29", "programas": [{"programa": "SAVA Stock", "estado": "raro"}, "basura"]}, "1"

    d = core.auditar({"SAVA Basic": Base(False), "SAVA Stock": Base(True)}, Informe(), core.datetime.now(core.UTC))
    assert d["bases"][1]["revisiones"][0]["titulo"] == "Sin conexión"
    assert [p["estado"] for p in d["informe"]["programas"]] == ["atencion"]


def test_qr_es_una_imagen():
    assert core.qr_png("https://ejemplo.test/?n=uno").startswith(b"\x89PNG")


class GitHubZip:
    def __init__(self, contenido, status=200):
        self.contenido, self.status = contenido, status

    def get(self, url, **_):
        r = Resp(self.status)
        r.content = self.contenido
        return r


def un_zip():
    salida = core.io.BytesIO()
    with core.zipfile.ZipFile(salida, "w") as z:
        z.writestr("data/negocios.json", "{}")
    return salida.getvalue()


def test_respaldo_junta_las_bases_sin_repetir():
    gh = GitHubZip(un_zip())
    datos = core.respaldar({"SAVA Basic": core.Registro("sava/a", "t", session=gh),
                            "SAVA Fidelización": core.RegistroFidelizacion("sava/b", "t", session=gh),
                            "Catálogo": core.Catalogo("sava/a", "t", session=gh)})
    with core.zipfile.ZipFile(core.io.BytesIO(datos)) as z:
        assert z.namelist() == ["sava-basic.zip", "sava-fidelizacion.zip"]
        assert z.read("sava-basic.zip") == un_zip()


@pytest.mark.parametrize("malo", [GitHubZip(b"", 404), GitHubZip(b"no es un zip")])
def test_respaldo_incompleto_no_se_entrega(malo):
    with pytest.raises(core.MasterError, match="No se hizo el respaldo. SAVA Stock"):
        core.respaldar({"SAVA Basic": core.Registro("sava/a", "t", session=GitHubZip(un_zip())),
                        "SAVA Stock": core.Registro("sava/b", "t", session=malo)})


def test_agrupar_junta_todo_lo_vendido_a_cada_negocio():
    base = {"slug": "uno", "nombre": "Tienda Uno", "color": "#0F766E", "programa": "SAVA Basic", "tipo": "Tienda general"}
    clientes = [base | {"url": "https://a.test/?n=uno", "activo": False, "etapa": "cliente"},
                base | {"slug": "x-demo", "nombre": "X Demo", "url": "https://a.test/?n=x-demo", "activo": True, "etapa": "prospecto"}]
    pago = {"categoria": "Páginas de pago", "detalle": "Celulares"}
    enlaces = [pago | {"nombre": "TIENDA ÚNO", "url": "https://p.test/uno"},
               pago | {"nombre": "Dos Norte", "url": "https://p.test/norte", "negocio": "Dos"},
               pago | {"nombre": "Dos Sur", "url": "https://p.test/sur", "negocio": "Dos"},
               {"nombre": "Web", "categoria": "SAVA", "url": "https://web.test"},
               pago | {"nombre": "Malo", "url": "javascript:alert(1)"}]
    grupos = {g["nombre"]: g for g in core.agrupar(clientes, enlaces)}
    assert list(grupos) == ["Dos", "Tienda Uno", "X Demo"]
    uno, dos = grupos["Tienda Uno"], grupos["Dos"]
    assert len(uno["piezas"]) == 2 and uno["estado"] == "Cliente" and uno["suspendido"]
    assert grupos["X Demo"]["estado"] == "Prospecto"
    assert [core.nombre_pieza(p, uno) for p in uno["piezas"]] == ["Basic", "Página de pago"]
    assert [core.nombre_pieza(p, dos) for p in dos["piezas"]] == ["Página de pago: Dos Norte", "Página de pago: Dos Sur"]
    assert [g["nombre"] for g in core.buscar(list(grupos.values()), "celulares norte")] == ["Dos"]


def test_agregar_guarda_el_cliente_solo_si_es_vendido():
    c = core.Catalogo("sava/base", "token-de-prueba", session=GitHubFalso())
    c.agregar("Dos Sur", "Páginas de pago", "https://p.test/sur", "", " Dos ")
    c.agregar("Web", "SAVA", "https://web.test", "", "Dos")
    assert [e.get("negocio") for e in c.leer()[0]["enlaces"]] == ["Dos", None]
    with pytest.raises(core.MasterError):
        c.agregar("Tres", "Páginas de pago", "https://p.test/tres", "", "x" * 61)


def test_datos_de_pago_si_fallan_no_rompen_nada():
    pagina = {"url": "https://p.test/uno", "llave": "@uno123", "titular": "Persona de Prueba"}

    class Sesion:
        def __init__(self, respuesta):
            self.respuesta = respuesta

        def get(self, *_a, **_k):
            return self.respuesta

    assert core.leer_datos_pago(Sesion(Resp(200, {"paginas": [pagina]}))) == {"https://p.test/uno": pagina}
    assert core.leer_datos_pago(Sesion(Resp(404))) == {} and core.leer_datos_pago(Sesion(Resp(200, {}))) == {}


def test_sesion_sobrevive_a_recargar_y_vence():
    s = core.Sesiones(minutos=30, horas=6)
    ficha = s.abrir("clave-maestra", 0)
    assert "clave" not in ficha and len(ficha) == 64
    assert s.usar(ficha, "clave-maestra", 29 * 60)
    assert s.usar(ficha, "clave-maestra", 58 * 60)  # cada uso la renueva
    assert not s.usar(ficha, "clave-maestra", 89 * 60)  # 31 minutos sin uso
    assert not s.usar(ficha, "clave-maestra", 58 * 60)  # y ya no vuelve
    assert not s.usar(None, "clave-maestra", 0) and not s.usar("inventada", "clave-maestra", 0)


def test_sesion_muere_al_salir_al_cambiar_la_clave_y_a_las_seis_horas():
    s = core.Sesiones(minutos=30, horas=6)
    ficha = s.abrir("clave-maestra", 0)
    s.cerrar(ficha)
    assert not s.usar(ficha, "clave-maestra", 1)
    assert not s.usar(s.abrir("clave-maestra", 0), "otra-clave", 1)
    assert not s.usar(s.abrir("", 0), "", 1)
    ficha = s.abrir("clave-maestra", 0)
    assert all(s.usar(ficha, "clave-maestra", m * 60) for m in range(20, 360, 20))
    assert not s.usar(ficha, "clave-maestra", 360 * 60)


def test_una_vez_guarda_una_sola_vez_y_deja_reintentar_un_fallo():
    una, hechas = core.UnaVez(limite=2), []
    assert una.hacer("a", lambda: hechas.append(1) or "clave") == "clave"
    assert una.hacer("a", lambda: hechas.append(1) or "otra") == "clave"
    una.olvidar("a")
    assert una.hacer("a", lambda: "nueva") == "nueva"

    def falla():
        raise core.MasterError("sin red")

    with pytest.raises(core.MasterError):
        una.hacer("b", falla)
    assert una.hacer("b", lambda: 2) == 2 and una.hacer("c", lambda: 3) == 3
    assert una.hacer("a", lambda: "limpio") == "limpio"  # solo recuerda las últimas
    assert hechas == [1]


class BaseFalsa:
    """Repositorio con varios archivos: el registro y los logos."""

    def __init__(self, sin_logo=False):
        self.archivos, self.sin_logo = {}, sin_logo

    def get(self, url, **_):
        ruta = url.partition("/contents/")[2]
        if ruta not in self.archivos:
            return Resp(200 if not ruta else 404)
        return Resp(200, {"content": self.archivos[ruta], "sha": str(len(self.archivos[ruta]))})

    def put(self, url, json=None, **_):
        ruta = url.partition("/contents/")[2]
        if self.sin_logo and ruta.endswith(".png"):
            return Resp(403)
        assert (ruta in self.archivos) == ("sha" in json)  # reemplazar exige la versión actual
        self.archivos[ruta] = json["content"]
        return Resp(200)


def imagen(tamano=(900, 300), formato="PNG"):
    salida = io.BytesIO()
    Image.new("RGB", tamano, "red").save(salida, formato)
    return salida.getvalue()


@pytest.mark.parametrize(("clase", "ruta"), [
    (core.Registro, "negocios/cafe-luna/logo.png"),
    (core.RegistroFidelizacion, "data/negocios/cafe-luna-logo.png"),
])
def test_el_logo_queda_donde_lo_lee_cada_programa(clase, ruta):
    base = BaseFalsa()
    r = clase("sava/base", "token-de-prueba", session=base)
    slug, _ = r.crear("Café Luna", "", "general")
    png = core.preparar_logo(imagen(formato="JPEG"), r.tamano_logo)
    r.guardar_logo(slug, png)
    r.guardar_logo(slug, png)  # un doble toque deja lo mismo
    assert base64.b64decode(base.archivos[ruta]) == png
    guardada = Image.open(io.BytesIO(png))
    assert guardada.format == "PNG" and guardada.size[0] == r.tamano_logo[0]
    if clase is core.Registro:
        assert r.leer()[0]["negocios"][0]["logo"] == hashlib.sha256(png).hexdigest()[:16]


@pytest.mark.parametrize("crudo", [b"", b"no es una imagen", b"x" * (core.LOGO_MAXIMO + 1)])
def test_un_archivo_que_no_es_logo_se_rechaza(crudo):
    with pytest.raises(core.MasterError):
        core.preparar_logo(crudo, (480, 240))


def test_si_el_logo_falla_el_registro_no_lo_anuncia():
    r = core.Registro("sava/base", "token-de-prueba", session=BaseFalsa(sin_logo=True))
    slug, _ = r.crear("Café Luna", "", "general")
    with pytest.raises(core.MasterError):
        r.guardar_logo(slug, core.preparar_logo(imagen(), r.tamano_logo))
    assert r.leer()[0]["negocios"][0]["logo"] == ""


def test_clave_maestra_cifrada_abre_y_la_huella_no_sirve_de_clave():
    linea = core.linea_secreto("maestra-inventada-7", "maestra-inventada-7")
    huella = linea.removeprefix('MASTER_PASSWORD = "').removesuffix('"')
    assert "inventada" not in linea and core.nivel_hash(huella) == "fuerte"
    assert core.Candado().probar("maestra-inventada-7", huella)
    assert not core.Candado().probar("maestra-inventada-8", huella)
    assert not core.Candado().probar(huella, huella)
    assert not core.clave_maestra_valida("maestra-inventada-7", "pbkdf2$600000$zz$zz")


@pytest.mark.parametrize("clave,repetida", [("corta", "corta"), ("maestra-inventada-7", "otra"), (" con-espacio-77", " con-espacio-77")])
def test_linea_secreto_rechaza(clave, repetida):
    with pytest.raises(ValueError):
        core.linea_secreto(clave, repetida)
