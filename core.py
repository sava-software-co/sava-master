"""Lógica de SAVA Master: crear, suspender y cambiar la clave de los clientes (sin interfaz).

Solo toca `negocios/_registro.json` del repositorio privado de datos de cada programa,
con el mismo formato que leen SAVA Basic y SAVA Stock (`core/tenants.py` de cada app).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor

import requests

RUTA_REGISTRO = "negocios/_registro.json"
RUTA_CATALOGO = "master/catalogo.json"  # enlaces de todo lo vendido: vive en una base privada, nunca en el código
CATEGORIAS = ["SAVA", "Programas de clientes", "Páginas de pago", "Demos", "Código"]
ETAPAS = ["cliente", "prospecto"]
MAX_RECOMENDADO = 3  # negocios por repositorio de datos (límite de consultas a GitHub)
CLAVE_MIN, CLAVE_MAX = 10, 64
_ITERACIONES = 600_000
_ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_HEX = re.compile(r"^#[0-9A-F]{6}$")
_RESERVADOS = {"admin", "negocios", "registro", "sava", "api", "static", "app", "demo", "perfumes-demo"}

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
}


class MasterError(ValueError):
    """Mensaje listo para mostrar en pantalla."""


def slugify(texto: str) -> str:
    tabla = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    return re.sub(r"[^a-z0-9]+", "-", texto.translate(tabla).lower()).strip("-")[:40].strip("-")


def validar_clave(clave: str) -> str:
    if not CLAVE_MIN <= len(clave) <= CLAVE_MAX or clave != clave.strip():
        raise MasterError(f"La clave debe tener {CLAVE_MIN} a {CLAVE_MAX} caracteres, sin espacios en los extremos.")
    return clave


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
        try:
            return getattr(self._http, metodo)(url, headers=self._headers, timeout=20, **extra)
        except requests.RequestException as error:
            raise MasterError("Sin conexión con GitHub. Intente de nuevo.") from error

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

    def listar(self) -> list[dict]:
        return sorted(self.leer()[0].get("negocios", []), key=lambda n: n["nombre"].lower())

    def crear(self, nombre: str, slug: str, perfil: str, color: str = "", clave: str = "") -> tuple[str, str]:
        nombre = " ".join(nombre.split())
        if not nombre or len(nombre) > 60:
            raise MasterError("Escriba el nombre del negocio (máximo 60 caracteres).")
        slug = (slug or slugify(nombre)).strip().lower()
        if not _SLUG.match(slug) or slug in _RESERVADOS:
            raise MasterError("Ese enlace no sirve: use minúsculas, números y guiones, sin palabras reservadas.")
        color = color.strip().upper()
        if color and not _HEX.match(color):
            raise MasterError("El color debe tener la forma #RRGGBB.")
        clave = validar_clave(clave) if clave else generar_clave()
        nuevo = {"slug": slug, "nombre": nombre, "perfil": perfil, "es_demo": False,
                 "clave_hash": hashear(clave), "color": color, "logo": "", "activo": True}

        def cambio(datos: dict) -> None:
            negocios = datos.setdefault("negocios", [])
            if any(n["slug"] == slug for n in negocios):
                raise MasterError(f"Ya existe un cliente con el enlace «{slug}».")
            negocios.append(nuevo)

        self.actualizar(cambio, f"Crea negocio {slug}")
        return slug, clave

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

    def nueva_clave(self, slug: str) -> str:
        clave = generar_clave()
        self._cambiar(slug, f"Nueva clave de {slug}", clave_hash=hashear(clave))
        return clave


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


def leer_todo(registros: dict[str, Registro], catalogo: Catalogo) -> dict:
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
        for n in contenido.get("negocios", []):
            etapa = etapas.get(f"{programa}/{n['slug']}", "cliente")
            clientes.append({
                "slug": n["slug"], "nombre": n["nombre"], "color": n.get("color", ""), "programa": programa,
                "tipo": info["perfiles"].get(n.get("perfil", ""), "Tienda"), "activo": n.get("activo", True),
                "etapa": etapa, "url": f"{info['url']}/?n={n['slug']}",
            })
    return {"clientes": clientes, "enlaces": datos.get("enlaces", []), "errores": errores}


def estado(cliente: dict) -> str:
    if not cliente["activo"]:
        return "Suspendido"
    return "Prospecto" if cliente["etapa"] == "prospecto" else "Cliente"


def productos(clientes: list[dict], enlaces: list[dict]) -> list[dict]:
    """Enlaces guardados más los programas creados aquí, sin repetir una misma dirección."""
    creados = [{"nombre": c["nombre"], "url": c["url"], "detalle": f"{c['programa']} · {estado(c)}",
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
