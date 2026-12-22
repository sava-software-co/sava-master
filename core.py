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

import requests

RUTA_REGISTRO = "negocios/_registro.json"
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


class Registro:
    """Registro de clientes de un programa, vía la API de contenidos de GitHub."""

    def __init__(self, repo: str, token: str, branch: str = "main", session=None) -> None:
        if "/" not in (repo or "") or not token:
            raise MasterError("Falta el repositorio de datos o el GITHUB_TOKEN en Secrets.")
        self._url = f"https://api.github.com/repos/{repo}/contents/{RUTA_REGISTRO}"
        self._repo_url = f"https://api.github.com/repos/{repo}"
        self._branch = branch
        self._http = session or requests.Session()
        self._headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    def _leer(self) -> tuple[list[dict], str | None]:
        r = self._http.get(self._url, params={"ref": self._branch}, headers=self._headers, timeout=20)
        if r.status_code == 404:
            # Un 404 también sale si el token perdió el permiso: se confirma que el repositorio se ve
            # antes de tratar el registro como vacío, para no sobrescribir clientes.
            if self._http.get(self._repo_url, headers=self._headers, timeout=20).status_code != 200:
                raise MasterError("No se puede ver el repositorio de datos. Revise el token y su permiso.")
            return [], None
        if r.status_code != 200:
            raise MasterError(f"GitHub respondió {r.status_code} al leer los clientes.")
        datos = r.json()
        crudo = json.loads(base64.b64decode(datos["content"]).decode("utf-8"))
        return crudo["negocios"], datos["sha"]

    def listar(self) -> list[dict]:
        return sorted(self._leer()[0], key=lambda n: n["nombre"].lower())

    def _escribir(self, cambio, mensaje: str) -> None:
        for _ in range(3):
            negocios, sha = self._leer()
            cambio(negocios)
            texto = json.dumps({"version": 1, "negocios": negocios}, ensure_ascii=False, indent=2)
            cuerpo = {"message": mensaje, "branch": self._branch,
                      "content": base64.b64encode(texto.encode()).decode()}
            if sha:
                cuerpo["sha"] = sha
            r = self._http.put(self._url, json=cuerpo, headers=self._headers, timeout=20)
            if r.status_code in (200, 201):
                return
            if r.status_code not in (409, 422):
                raise MasterError(f"GitHub respondió {r.status_code}: no se guardó nada.")
        raise MasterError("Los datos cambiaron mientras se guardaba. Intente de nuevo.")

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

        def cambio(negocios: list[dict]) -> None:
            if any(n["slug"] == slug for n in negocios):
                raise MasterError(f"Ya existe un cliente con el enlace «{slug}».")
            negocios.append(nuevo)

        self._escribir(cambio, f"Crea negocio {slug}")
        return slug, clave

    def _cambiar(self, slug: str, mensaje: str, **campos) -> None:
        def cambio(negocios: list[dict]) -> None:
            actual = next((n for n in negocios if n["slug"] == slug), None)
            if actual is None:
                raise MasterError("Ese cliente no existe.")
            actual.update(campos)

        self._escribir(cambio, mensaje)

    def activar(self, slug: str, activo: bool) -> None:
        self._cambiar(slug, f"{'Activa' if activo else 'Pausa'} {slug}", activo=activo)

    def nueva_clave(self, slug: str) -> str:
        clave = generar_clave()
        self._cambiar(slug, f"Nueva clave de {slug}", clave_hash=hashear(clave))
        return clave
