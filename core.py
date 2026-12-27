"""Lógica de SAVA Master: crear, suspender y cambiar la clave de los clientes (sin interfaz).

Solo toca el registro de negocios del repositorio privado de datos de cada programa, con el formato
que lee cada app: `negocios/_registro.json` en SAVA Basic y Stock (`core/tenants.py`) y
`data/negocios.json` en SAVA Fidelización (`sava_loyalty/tenants.py`).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import itertools
import json
import math
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import requests

RUTA_REGISTRO = "negocios/_registro.json"
RUTA_CATALOGO = "master/catalogo.json"  # enlaces de todo lo vendido: vive en una base privada, nunca en el código
CATEGORIAS = ["SAVA", "Programas de clientes", "Páginas de pago", "Demos", "Código"]
ETAPAS = ["cliente", "prospecto"]
MAX_RECOMENDADO = 3  # negocios por repositorio de datos (límite de consultas a GitHub)
CLAVE_MIN = 10  # mínimo de la clave maestra
SESION_MIN = 30  # minutos sin uso antes de pedir otra vez la clave maestra
_ESPERAS_S = (0.4, 1.2)  # pausas antes de cada reintento de lectura, para no trabar la pantalla
_PASAJEROS = {429, 500, 502, 503, 504}  # respuestas de GitHub que suelen pasar solas
_ITERACIONES = 600_000
_ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_HEX = re.compile(r"^#[0-9A-F]{6}$")
_RESERVADOS = {"admin", "negocios", "registro", "sava", "api", "static", "app", "demo", "perfumes-demo"}

# SAVA Fidelización tiene sus propias reglas de enlace y de PIN.
_SLUG_FID = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}[a-z0-9]$")
_RESERVADOS_FID = {"sava", "admin", "administracion", "api", "app", "cliente", "clientes", "mostrador", "negocio",
                   "negocios", "nfc", "principal", "prueba-sava", "sava-software", "seguimiento", "static", "soporte"}

PROGRAMAS = {
    "SAVA Basic": {
        "secreto": "REPO_BASIC",
        "url": "https://sava-basic.streamlit.app",
        "perfiles": {"general": "Tienda general", "perfumeria": "Perfumería"},
    },
    "SAVA Stock": {
        "secreto": "REPO_STOCK",
        "url": "https://sava-stock.streamlit.app",
        "perfiles": {"general": "Tienda general", "estanco": "Estanco o licorera"},
    },
    "SAVA Fidelización": {
        "secreto": "REPO_FIDELIZACION",
        "token": "GITHUB_TOKEN_FIDELIZACION",  # la base está en la organización: necesita su propio token
        "url": "https://sava-fidelizacion.streamlit.app",
        "perfiles": {"sellos": "Tarjeta de sellos"},
        "admin": "&vista=admin",  # allí se ponen el color, el logo, la regla y el premio
    },
}


class MasterError(ValueError):
    """Mensaje listo para mostrar en pantalla."""


def slugify(texto: str) -> str:
    tabla = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return re.sub(r"[^a-z0-9]+", "-", texto.translate(tabla).lower()).strip("-")[:40].strip("-")


def generar_clave() -> str:
    return "".join(secrets.choice(_ALFABETO) for _ in range(12))


def hashear(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, _ITERACIONES)
    return f"pbkdf2${_ITERACIONES}${sal.hex()}${h.hex()}"


class Candado:
    """Bloquea el acceso tras 5 claves malas, para todo el servidor, durante 15 minutos."""

    def __init__(self, intentos: int = 5, espera_s: int = 900, reloj=time.monotonic) -> None:
        self.intentos, self.espera_s, self._reloj = intentos, espera_s, reloj
        self._fallos: list[float] = []

    def minutos_bloqueado(self) -> int:
        ahora = self._reloj()
        self._fallos = [t for t in self._fallos if ahora - t < self.espera_s]
        if len(self._fallos) < self.intentos:
            return 0
        return math.ceil((self.espera_s - (ahora - self._fallos[0])) / 60)

    def probar(self, clave: str, correcta: str) -> bool:
        if self.minutos_bloqueado() or not correcta:
            return False
        if hmac.compare_digest(clave.encode(), correcta.encode()):
            self._fallos.clear()
            return True
        self._fallos.append(self._reloj())
        return False


class ArchivoJson:
    """Un archivo JSON de un repositorio privado, vía la API de contenidos de GitHub."""

    ruta = ""

    def __init__(self, repo: str, token: str, branch: str = "main", session=None) -> None:
        if "/" not in (repo or "") or not token:
            raise MasterError("Falta el repositorio de datos o el GITHUB_TOKEN en Secrets.")
        self._repo_url = f"https://api.github.com/repos/{repo}"
        self._url = f"{self._repo_url}/contents/{self.ruta}"
        self._branch = branch
        self._http = session or requests.Session()
        self._headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    def _pedir(self, metodo: str, url: str, **extra):
        """Las lecturas se reintentan dos veces si la red o GitHub fallan un momento.

        Las escrituras no: un envío que pareció fallar pudo haberse guardado, y repetirlo sin leer de
        nuevo podría duplicar el cambio. `actualizar` ya vuelve a leer antes de cada intento.
        """
        intentos = 1 + (len(_ESPERAS_S) if metodo == "get" else 0)
        for intento in range(intentos):
            try:
                r = getattr(self._http, metodo)(url, headers=self._headers, timeout=15, **extra)
            except requests.RequestException as error:
                if intento + 1 == intentos:
                    raise MasterError("Sin conexión con GitHub. Intente de nuevo.") from error
            else:
                if r.status_code not in _PASAJEROS or intento + 1 == intentos:
                    return r
            self._dormir(_ESPERAS_S[intento])
        raise MasterError("Sin conexión con GitHub. Intente de nuevo.")  # no se llega aquí

    _dormir = staticmethod(time.sleep)

    def leer(self) -> tuple[dict, str | None]:
        r = self._pedir("get", self._url, params={"ref": self._branch})
        if r.status_code == 404:
            # Un 404 también sale si el token perdió el permiso: se confirma que el repositorio se ve
            # antes de tratar el archivo como vacío, para no sobrescribir datos.
            if self._pedir("get", self._repo_url).status_code != 200:
                raise MasterError("No se puede ver el repositorio de datos. Revise el token y su permiso.")
            return {}, None
        if r.status_code != 200:
            raise MasterError(f"GitHub respondió {r.status_code} al leer los datos.")
        datos = r.json()
        return json.loads(base64.b64decode(datos["content"]).decode("utf-8")), datos["sha"]

    def actualizar(self, cambio, mensaje: str) -> None:
        for _ in range(3):
            contenido, sha = self.leer()
            cambio(contenido)
            contenido["version"] = 1
            texto = json.dumps(contenido, ensure_ascii=False, indent=2)
            cuerpo = {"message": mensaje, "branch": self._branch,
                      "content": base64.b64encode(texto.encode()).decode()}
            if sha:
                cuerpo["sha"] = sha
            r = self._pedir("put", self._url, json=cuerpo)
            if r.status_code in (200, 201):
                return
            if r.status_code not in (409, 422):
                raise MasterError(f"GitHub respondió {r.status_code}: no se guardó nada.")
        raise MasterError("Los datos cambiaron mientras se guardaba. Intente de nuevo.")


class Registro(ArchivoJson):
    """Clientes de un programa (SAVA Basic o SAVA Stock)."""

    ruta = RUTA_REGISTRO

    def negocios(self, datos: dict) -> list[dict]:
        """Los negocios del archivo con los mismos campos en todos los programas, sin claves."""
        return [{"slug": n["slug"], "nombre": n["nombre"], "color": n.get("color", ""),
                 "perfil": n.get("perfil", ""), "activo": n.get("activo", True)} for n in datos.get("negocios", [])]

    def crear(self, nombre: str, slug: str, perfil: str, color: str = "") -> tuple[str, dict[str, str]]:
        nombre = " ".join(nombre.split())
        if not nombre or len(nombre) > 60:
            raise MasterError("Escriba el nombre del negocio (máximo 60 caracteres).")
        slug = (slug or slugify(nombre)).strip().lower()
        if not _SLUG.match(slug) or slug in _RESERVADOS:
            raise MasterError("Ese enlace no sirve: use minúsculas, números y guiones, sin palabras reservadas.")
        color = color.strip().upper()
        if color and not _HEX.match(color):
            raise MasterError("El color debe tener la forma #RRGGBB.")
        clave = generar_clave()
        nuevo = {"slug": slug, "nombre": nombre, "perfil": perfil, "es_demo": False,
                 "clave_hash": hashear(clave), "color": color, "logo": "", "activo": True}

        def cambio(datos: dict) -> None:
            negocios = datos.setdefault("negocios", [])
            if any(n["slug"] == slug for n in negocios):
                raise MasterError(f"Ya existe un cliente con el enlace «{slug}».")
            negocios.append(nuevo)

        self.actualizar(cambio, f"Crea negocio {slug}")
        return slug, {"Clave": clave}

    def _cambiar(self, slug: str, mensaje: str, **campos) -> None:
        def cambio(datos: dict) -> None:
            negocios = datos.get("negocios", [])
            actual = next((n for n in negocios if n["slug"] == slug), None)
            if actual is None:
                raise MasterError("Ese cliente no existe.")
            actual.update(campos)

        self.actualizar(cambio, mensaje)

    def activar(self, slug: str, activo: bool) -> None:
        self._cambiar(slug, f"{'Activa' if activo else 'Pausa'} {slug}", activo=activo)

    def nueva_clave(self, slug: str) -> dict[str, str]:
        clave = generar_clave()
        self._cambiar(slug, f"Nueva clave de {slug}", clave_hash=hashear(clave))
        return {"Clave": clave}


def generar_pin(digitos: int) -> str:
    """PIN al azar, sin patrones fáciles (111111, 123456, 987654)."""
    while True:
        pin = "".join(str(secrets.randbelow(10)) for _ in range(digitos))
        if {int(b) - int(a) for a, b in itertools.pairwise(pin)} not in ({0}, {1}, {-1}):
            return pin


def hashear_pin(pin: str) -> str:
    sal = secrets.token_bytes(16)
    resumen = hashlib.pbkdf2_hmac("sha256", pin.encode(), sal, _ITERACIONES)
    return f"pbkdf2_sha256${_ITERACIONES}${base64.b64encode(sal).decode()}${base64.b64encode(resumen).decode()}"


class RegistroFidelizacion(ArchivoJson):
    """Negocios de SAVA Fidelización: dos PIN (mostrador y administración) en vez de una clave."""

    ruta = "data/negocios.json"

    def negocios(self, datos: dict) -> list[dict]:
        return [{"slug": t["slug"], "nombre": t["name"], "color": "", "perfil": "sellos",
                 "activo": t.get("active", True)} for t in datos.get("tenants", [])]

    @staticmethod
    def _pines() -> tuple[dict[str, str], dict[str, str]]:
        mostrador, administracion = generar_pin(6), generar_pin(8)
        return ({"PIN del mostrador": mostrador, "PIN de administración": administracion},
                {"staff_pin_hash": hashear_pin(mostrador), "admin_pin_hash": hashear_pin(administracion)})

    def crear(self, nombre: str, slug: str, perfil: str = "", color: str = "") -> tuple[str, dict[str, str]]:
        nombre = " ".join(nombre.split())
        if not 2 <= len(nombre) <= 60:
            raise MasterError("Escriba el nombre del negocio (2 a 60 caracteres).")
        slug = (slug or slugify(nombre)[:32].strip("-")).strip().lower()
        if not _SLUG_FID.match(slug) or slug in _RESERVADOS_FID:
            raise MasterError("Ese enlace no sirve: use 3 a 32 minúsculas, números o guiones, sin palabras reservadas.")
        pines, hashes = self._pines()
        nuevo = {"slug": slug, "name": nombre, "data_path": f"data/negocios/{slug}.xlsx", **hashes,
                 "nfc_enabled": True, "active": True, "created_at": datetime.now(UTC).isoformat()}

        def cambio(datos: dict) -> None:
            negocios = datos.setdefault("tenants", [])
            if any(t["slug"] == slug for t in negocios):
                raise MasterError(f"Ya existe un cliente con el enlace «{slug}».")
            negocios.append(nuevo)

        self.actualizar(cambio, f"negocios: alta de {slug}")
        return slug, pines

    def _cambiar(self, slug: str, mensaje: str, **campos) -> None:
        def cambio(datos: dict) -> None:
            actual = next((t for t in datos.get("tenants", []) if t["slug"] == slug), None)
            if actual is None:
                raise MasterError("Ese cliente no existe.")
            actual.update(campos)

        self.actualizar(cambio, mensaje)

    def activar(self, slug: str, activo: bool) -> None:
        self._cambiar(slug, f"negocios: {'activa' if activo else 'pausa'} {slug}", active=activo)

    def nueva_clave(self, slug: str) -> dict[str, str]:
        pines, hashes = self._pines()
        self._cambiar(slug, f"negocios: nuevos PIN de {slug}", **hashes)
        return pines


def abrir_registro(programa: str, repo: str, token: str, branch: str = "main", session=None):
    clase = RegistroFidelizacion if programa == "SAVA Fidelización" else Registro
    return clase(repo, token, branch, session)


class Catalogo(ArchivoJson):
    """Enlaces de todo lo que SAVA tiene en línea y qué programas son de prospectos."""

    ruta = RUTA_CATALOGO

    def agregar(self, nombre: str, categoria: str, url: str, detalle: str = "") -> None:
        nombre, url, detalle = " ".join(nombre.split()), url.strip(), " ".join(detalle.split())
        if not nombre or len(nombre) > 60:
            raise MasterError("Escriba el nombre (máximo 60 caracteres).")
        if categoria not in CATEGORIAS:
            raise MasterError("Elija una categoría de la lista.")
        if not url.startswith("https://") or any(c.isspace() for c in url):
            raise MasterError("El enlace debe empezar por https:// y no llevar espacios.")

        def cambio(datos: dict) -> None:
            enlaces = datos.setdefault("enlaces", [])
            if any(e["url"] == url for e in enlaces):
                raise MasterError("Ese enlace ya está guardado.")
            enlaces.append({"nombre": nombre, "categoria": categoria, "url": url, "detalle": detalle})

        self.actualizar(cambio, "Agrega un enlace")

    def quitar(self, url: str) -> None:
        def cambio(datos: dict) -> None:
            datos["enlaces"] = [e for e in datos.get("enlaces", []) if e["url"] != url]

        self.actualizar(cambio, "Quita un enlace")

    def marcar(self, clave: str, etapa: str) -> None:
        """`clave` = «programa/enlace». Se guarda aquí porque los programas reescriben su registro."""
        if etapa not in ETAPAS:
            raise MasterError("Etapa desconocida.")

        def cambio(datos: dict) -> None:
            datos.setdefault("etapas", {})[clave] = etapa

        self.actualizar(cambio, "Marca etapa")


def leer_todo(registros: dict[str, ArchivoJson], catalogo: Catalogo) -> dict:
    """Clientes de todos los programas y enlaces guardados, leídos en paralelo para que la app no espere.

    Si un repositorio falla, lo demás se muestra igual y el fallo queda en `errores`.
    """
    fuentes = {**registros, "Catálogo": catalogo}
    with ThreadPoolExecutor(max_workers=len(fuentes)) as grupo:
        tareas = {nombre: grupo.submit(fuente.leer) for nombre, fuente in fuentes.items()}
    leidos, errores = {}, []
    for nombre, tarea in tareas.items():
        try:
            leidos[nombre] = tarea.result()[0]
        except MasterError as error:
            leidos[nombre] = {}
            errores.append(f"{nombre}: {error}")
    datos = leidos.pop("Catálogo")
    etapas = datos.get("etapas", {})
    clientes = []
    for programa, contenido in leidos.items():
        info = PROGRAMAS[programa]
        for n in registros[programa].negocios(contenido):
            # Los negocios «…-demo» son de muestra aunque nadie los haya marcado.
            defecto = "prospecto" if n["slug"].endswith("-demo") else "cliente"
            clientes.append({**n, "programa": programa, "tipo": info["perfiles"].get(n["perfil"], "Tienda"),
                             "etapa": etapas.get(f"{programa}/{n['slug']}", defecto),
                             "url": f"{info['url']}/?n={n['slug']}"})
    return {"clientes": clientes, "enlaces": datos.get("enlaces", []), "errores": errores}


def estado(cliente: dict) -> str:
    if not cliente["activo"]:
        return "Suspendido"
    return "Prospecto" if cliente["etapa"] == "prospecto" else "Cliente"


def productos(clientes: list[dict], enlaces: list[dict]) -> list[dict]:
    """Enlaces guardados más los programas creados aquí, sin repetir una misma dirección."""
    guardados = {e["url"]: e for e in enlaces}
    creados = [{"nombre": c["nombre"], "url": c["url"],
                "detalle": guardados.get(c["url"], {}).get("detalle") or f"{c['programa']} · {estado(c)}",
                "categoria": "Demos" if c["etapa"] == "prospecto" else "Programas de clientes"} for c in clientes]
    propios = {c["url"] for c in creados}
    todos = creados + [e for e in enlaces if e["url"] not in propios and e["url"].startswith("https://")]
    return sorted(todos, key=lambda e: CATEGORIAS.index(e["categoria"]) if e["categoria"] in CATEGORIAS else 99)


def buscar(elementos: list[dict], texto: str) -> list[dict]:
    """Coincide por nombre, detalle, programa o tipo, sin importar tildes ni mayúsculas."""
    palabras = slugify(texto).split("-")
    campos = ("nombre", "detalle", "programa", "tipo", "slug")

    def contenido(e: dict) -> str:
        return " ".join(slugify(str(e.get(c, ""))) for c in campos)

    return [e for e in elementos if all(p in contenido(e) for p in palabras)]


def sesion_vigente(ultimo_uso: float | None, ahora: float, minutos: int = SESION_MIN) -> bool:
    """La sesión se cierra sola tras `minutos` sin uso, por si el equipo queda abierto."""
    return ultimo_uso is not None and 0 <= ahora - ultimo_uso < minutos * 60


def aviso_guardado(detalle: str = "") -> str:
    """Texto del aviso corto que sale tras cada guardado."""
    detalle = " ".join(detalle.split())
    return f"Cambio guardado · {detalle}" if detalle else "Cambio guardado"


def saludo(hora: int) -> str:
    return "Buenos días" if 5 <= hora < 12 else "Buenas tardes" if 12 <= hora < 19 else "Buenas noches"


def texto_sobre(color: str) -> str:
    """Blanco o grafito: el que mejor se lea encima del color (contraste WCAG)."""
    if not _HEX.match(color.upper()):
        return "#FFFFFF"
    canales = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lineal = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    luz = 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]
    return "#FFFFFF" if 1.05 / (luz + 0.05) >= 4.5 else "#0D1117"
