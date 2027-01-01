"""Lógica de SAVA Master: crear, suspender, cambiar claves y PIN, y revisar la seguridad (sin interfaz).

Solo toca el registro de negocios del repositorio privado de datos de cada programa, con el formato
que lee cada app: `negocios/_registro.json` en SAVA Basic y Stock (`core/tenants.py`) y
`data/negocios.json` en SAVA Fidelización (`sava_loyalty/tenants.py`).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import itertools
import json
import math
import re
import secrets
import threading
import time
import warnings
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import requests
import segno
from PIL import Image

RUTA_REGISTRO = "negocios/_registro.json"
RUTA_CATALOGO = "master/catalogo.json"  # enlaces de todo lo vendido: vive en una base privada, nunca en el código
CATEGORIAS = ["SAVA", "Programas de clientes", "Páginas de pago", "Demos", "Código"]
VENDIDO = ("Programas de clientes", "Páginas de pago")  # categorías que pertenecen a un cliente
ETAPAS = ["cliente", "prospecto"]
# Lista oficial de llaves que vigilan los robots. Aquí solo se lee: Master no puede cambiar una llave.
URL_DATOS_PAGO = "https://raw.githubusercontent.com/GIUSEPPESAN21/sava-web/main/tools/datos_oficiales.json"
MAX_RECOMENDADO = 3  # negocios por repositorio de datos (límite de consultas a GitHub)
CLAVE_MIN = 10  # mínimo de la clave maestra
SESION_MIN = 30  # minutos sin uso antes de pedir otra vez la clave maestra
_ESPERAS_S = (0.4, 1.2)  # pausas antes de cada reintento de lectura, para no trabar la pantalla
_PASAJEROS = {429, 500, 502, 503, 504}  # respuestas de GitHub que suelen pasar solas
_ITERACIONES = 600_000
PIN_MIN, PIN_MAX = 6, 12  # PIN escrito a mano: mismas reglas que SAVA Fidelización
ROLES = {"mostrador": "PIN del mostrador", "administracion": "PIN de administración"}
_CAMPO_PIN = {"mostrador": "staff_pin_hash", "administracion": "admin_pin_hash"}
_DIGITOS_PIN = {"mostrador": 6, "administracion": 8}
# Demos de SAVA que, sin PIN propio, abren con los PIN de la app (SHARED_PIN_SLUGS en sava_loyalty/tenants.py).
DEMOS_COMPARTIDOS = frozenset({"perfumes-demo", "celulares-demo"})
DIAS_AVISO_TOKEN = 21  # con cuánta anticipación avisar que vence el permiso de GitHub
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


BOGOTA = ZoneInfo("America/Bogota")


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


def nivel_hash(guardado: str) -> str:
    """Qué tan bien guardado está un PIN o clave: «fuerte», «debil» (pocas vueltas o formato raro) o «sin»."""
    if not guardado:
        return "sin"
    partes = guardado.split("$")
    valido = len(partes) == 4 and partes[0].startswith("pbkdf2") and partes[1].isdigit() and all(partes[2:])
    return "fuerte" if valido and int(partes[1]) >= _ITERACIONES else "debil"


def clave_maestra_valida(clave: str, guardada: str) -> bool:
    """Contra lo que hay en Secrets: la huella `pbkdf2$…` (recomendado) o el texto. En tiempo constante."""
    if not clave or not guardada or len(clave) > 128:
        return False
    if not guardada.startswith("pbkdf2$"):
        return hmac.compare_digest(clave.encode(), guardada.encode())
    try:
        _, vueltas, sal, esperado = guardada.split("$")
        h = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), int(vueltas))
        return hmac.compare_digest(h, bytes.fromhex(esperado))
    except (ValueError, OverflowError):
        return False


def linea_secreto(clave: str, repetida: str) -> str:
    """La línea lista para pegar en los Secrets de cada programa. Lleva la huella, nunca la clave."""
    if len(clave) < CLAVE_MIN or len(clave) > 128:
        raise ValueError(f"La clave debe tener entre {CLAVE_MIN} y 128 caracteres.")
    if clave != clave.strip():
        raise ValueError("La clave no puede empezar ni terminar con un espacio.")
    if clave != repetida:
        raise ValueError("Las dos claves no coinciden.")
    return f'MASTER_PASSWORD = "{hashear(clave)}"'


class Sesiones:
    """Sesiones abiertas, para que recargar la página no saque de Master.

    El navegador guarda solo un número al azar, nunca la clave. Lo demás vive en la memoria del servidor:
    vence tras 30 minutos sin uso, dura como máximo 6 horas y muere con «Salir» o si cambia la clave maestra.
    """

    def __init__(self, minutos: int = 30, horas: int = 6) -> None:
        self._uso_s, self._tope_s = minutos * 60, horas * 3600
        self._abiertas: dict[str, tuple[float, float, str]] = {}  # ficha -> (inicio, último uso, huella)
        self._candado = threading.Lock()

    @staticmethod
    def _huella(maestra: str) -> str:
        return hashlib.sha256(f"sava-master-sesion:{maestra}".encode()).hexdigest()

    def abrir(self, maestra: str, ahora: float) -> str:
        ficha = secrets.token_hex(32)
        with self._candado:
            self._abiertas = {f: s for f, s in self._abiertas.items() if self._sirve(s, ahora)}
            self._abiertas[ficha] = (ahora, ahora, self._huella(maestra))
        return ficha

    def _sirve(self, sesion: tuple[float, float, str], ahora: float) -> bool:
        inicio, uso, _ = sesion
        return 0 <= ahora - uso < self._uso_s and 0 <= ahora - inicio < self._tope_s

    def usar(self, ficha: str | None, maestra: str, ahora: float) -> bool:
        """¿Sigue abierta? Si sí, cuenta como uso."""
        with self._candado:
            sesion = self._abiertas.get(ficha or "")
            if sesion is None or not maestra:
                return False
            if not self._sirve(sesion, ahora) or not hmac.compare_digest(sesion[2], self._huella(maestra)):
                del self._abiertas[ficha]
                return False
            self._abiertas[ficha] = (sesion[0], ahora, sesion[2])
            return True

    def cerrar(self, ficha: str | None) -> None:
        with self._candado:
            self._abiertas.pop(ficha or "", None)


class UnaVez:
    """Un doble toque manda la misma operación dos veces: se guarda una y las dos reciben la misma respuesta.

    Sin esto, el segundo toque al crear un negocio decía «ya existe» y la clave recién creada se perdía.
    """

    def __init__(self, limite: int = 20) -> None:
        self._hechas: dict[str, object] = {}
        self._limite, self._candado = limite, threading.RLock()

    def hacer(self, ficha: str, accion):
        with self._candado:
            if ficha not in self._hechas:
                resultado = accion()  # si falla no se recuerda, y se puede volver a intentar
                self._hechas[ficha] = resultado
                while len(self._hechas) > self._limite:
                    del self._hechas[next(iter(self._hechas))]
            return self._hechas[ficha]

    def olvidar(self, ficha: str) -> None:
        """La respuesta ya está en pantalla: las claves no se quedan en memoria."""
        with self._candado:
            self._hechas.pop(ficha, None)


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
        if clave_maestra_valida(clave, correcta):
            self._fallos.clear()
            return True
        self._fallos.append(self._reloj())
        return False


def leer_vencimiento(texto: str) -> datetime | None:
    """GitHub manda «2027-03-22 05:00:00 UTC» (o con desfase «-0500»). Vacío: el permiso no vence."""
    for formato in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S %z"):
        try:
            fecha = datetime.strptime(texto, formato)
        except ValueError:
            continue
        return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)
    return None


LOGO_MAXIMO = 2 * 1024 * 1024


def preparar_logo(crudo: bytes, tamano: tuple[int, int]) -> bytes:
    """PNG limpio y liviano. Volver a dibujarlo quita los metadatos y cualquier cosa escondida en el archivo."""
    if len(crudo) > LOGO_MAXIMO:
        raise MasterError("El logo pesa más de 2 MB. Usa una imagen más liviana.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            imagen = Image.open(io.BytesIO(crudo), formats=("PNG", "JPEG")).convert("RGBA")
    except Exception as error:  # Pillow lanza muchos tipos si el archivo está dañado
        raise MasterError("No se pudo leer el logo. Usa una imagen PNG o JPG.") from error
    imagen.thumbnail(tamano, Image.Resampling.LANCZOS)
    salida = io.BytesIO()
    imagen.save(salida, "PNG")
    return salida.getvalue()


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
                    raise MasterError("Sin conexión con GitHub. Intenta de nuevo.") from error
            else:
                if r.status_code not in _PASAJEROS or intento + 1 == intentos:
                    return r
            self._dormir(_ESPERAS_S[intento])
        raise MasterError("Sin conexión con GitHub. Intenta de nuevo.")  # no se llega aquí

    _dormir = staticmethod(time.sleep)

    def leer(self) -> tuple[dict, str | None]:
        r = self._pedir("get", self._url, params={"ref": self._branch})
        if r.status_code == 404:
            # Un 404 también sale si el token perdió el permiso: se confirma que el repositorio se ve
            # antes de tratar el archivo como vacío, para no sobrescribir datos.
            if self._pedir("get", self._repo_url).status_code != 200:
                raise MasterError("No se puede ver el repositorio de datos. Revisa el token y su permiso.")
            return {}, None
        if r.status_code != 200:
            raise MasterError(f"GitHub respondió {r.status_code} al leer los datos.")
        datos = r.json()
        return json.loads(base64.b64decode(datos["content"]).decode("utf-8")), datos["sha"]

    def revisar_base(self) -> dict:
        """Privacidad de la base, vencimiento del permiso y últimos cambios del registro."""
        r = self._pedir("get", self._repo_url)
        if r.status_code != 200:
            raise MasterError("No se puede ver el repositorio de datos. Revisa el token y su permiso.")
        h = self._pedir("get", f"{self._repo_url}/commits",
                        params={"path": self.ruta, "sha": self._branch, "per_page": 8})
        cambios = [] if h.status_code != 200 else [
            {"fecha": c["commit"]["committer"]["date"], "texto": c["commit"]["message"].splitlines()[0]}
            for c in h.json()]
        return {"privada": r.json().get("private") is True, "historial": h.status_code == 200, "cambios": cambios,
                "vence": leer_vencimiento(r.headers.get("github-authentication-token-expiration", ""))}

    def descargar(self) -> bytes:
        """La base completa en un ZIP, tal como está ahora. GitHub redirige a otro servidor y `requests` no le manda el token."""
        r = self._pedir("get", f"{self._repo_url}/zipball/{self._branch}")
        if r.status_code != 200:
            raise MasterError(f"GitHub respondió {r.status_code} al descargar la base.")
        try:
            danado = zipfile.ZipFile(io.BytesIO(r.content)).testzip()
        except zipfile.BadZipFile:
            danado = "todo"
        if danado:
            raise MasterError("La copia llegó dañada. Intenta de nuevo.")
        return r.content

    @property
    def base(self) -> str:
        return self._repo_url

    def _subir(self, ruta: str, contenido: bytes, mensaje: str) -> None:
        """Guarda un archivo suelto de la base (el logo). Repetirlo deja el mismo resultado."""
        url = f"{self._repo_url}/contents/{ruta}"
        for _ in range(3):
            r = self._pedir("get", url, params={"ref": self._branch})
            if r.status_code not in (200, 404):
                raise MasterError(f"GitHub respondió {r.status_code} al guardar el logo.")
            cuerpo = {"message": mensaje, "branch": self._branch, "content": base64.b64encode(contenido).decode()}
            if r.status_code == 200:
                cuerpo["sha"] = r.json()["sha"]
            r = self._pedir("put", url, json=cuerpo)
            if r.status_code in (200, 201):
                return
            if r.status_code not in (409, 422):
                break
        raise MasterError(f"GitHub respondió {r.status_code}: el logo no se guardó.")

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
        raise MasterError("Los datos cambiaron mientras se guardaba. Intenta de nuevo.")


class Registro(ArchivoJson):
    """Clientes de un programa (SAVA Basic o SAVA Stock)."""

    ruta = RUTA_REGISTRO

    def negocios(self, datos: dict) -> list[dict]:
        """Los negocios del archivo con los mismos campos en todos los programas, sin claves."""
        return [{"slug": n["slug"], "nombre": n["nombre"], "color": n.get("color", ""),
                 "perfil": n.get("perfil", ""), "activo": n.get("activo", True),
                 "acceso": {"clave": nivel_hash(n.get("clave_hash", ""))}} for n in datos.get("negocios", [])]

    def crear(self, nombre: str, slug: str, perfil: str, color: str = "") -> tuple[str, dict[str, str]]:
        nombre = " ".join(nombre.split())
        if not nombre or len(nombre) > 60:
            raise MasterError("Escribe el nombre del negocio (máximo 60 caracteres).")
        slug = (slug or slugify(nombre)).strip().lower()
        if not _SLUG.match(slug) or slug in _RESERVADOS:
            raise MasterError("Ese enlace no sirve: usa minúsculas, números y guiones, sin palabras reservadas.")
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

    tamano_logo = (480, 240)  # el de core/logo.py de Basic y Stock

    def guardar_logo(self, slug: str, png: bytes) -> None:
        """Igual que `guardar_logo` de Basic y Stock: la imagen en la carpeta del negocio y su versión en el registro."""
        self._subir(f"negocios/{slug}/logo.png", png, f"Logo de {slug}")
        self._cambiar(slug, f"Imagen de {slug}", logo=hashlib.sha256(png).hexdigest()[:16])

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


def pin_facil(pin: str) -> bool:
    """Todos iguales o en escalera: 111111, 123456, 987654."""
    return {int(b) - int(a) for a, b in itertools.pairwise(pin)} in ({0}, {1}, {-1})


def validar_pin(pin: str, nombre: str) -> str:
    pin = pin.strip()
    if not (pin.isascii() and pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX):
        raise MasterError(f"El {nombre} lleva solo números, de {PIN_MIN} a {PIN_MAX} dígitos.")
    if pin_facil(pin):
        raise MasterError(f"El {nombre} es muy fácil de adivinar. Evita 111111 o 123456.")
    return pin


def generar_pin(digitos: int) -> str:
    """PIN al azar, sin patrones fáciles."""
    while True:
        pin = "".join(str(secrets.randbelow(10)) for _ in range(digitos))
        if not pin_facil(pin):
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
                 "activo": t.get("active", True), "acceso": self._acceso(t)} for t in datos.get("tenants", [])]

    @staticmethod
    def _acceso(negocio: dict) -> dict[str, str]:
        """Estado de cada PIN, nunca su contenido."""
        estados = {rol: nivel_hash(negocio.get(campo, "")) for rol, campo in _CAMPO_PIN.items()}
        if negocio["slug"] in DEMOS_COMPARTIDOS:
            return {rol: "compartido" if e == "sin" else e for rol, e in estados.items()}
        return estados

    @staticmethod
    def _pines(roles=tuple(ROLES), elegidos: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, str]]:
        """PIN de los `roles` pedidos: el escrito por Joseph (validado) o uno al azar."""
        visibles, hashes = {}, {}
        for rol in roles:
            escrito = (elegidos or {}).get(rol, "").strip()
            pin = validar_pin(escrito, ROLES[rol]) if escrito else generar_pin(_DIGITOS_PIN[rol])
            visibles[ROLES[rol]], hashes[_CAMPO_PIN[rol]] = pin, hashear_pin(pin)
        return visibles, hashes

    def crear(self, nombre: str, slug: str, perfil: str = "", color: str = "",
              elegidos: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
        nombre = " ".join(nombre.split())
        if not 2 <= len(nombre) <= 60:
            raise MasterError("Escribe el nombre del negocio (2 a 60 caracteres).")
        slug = (slug or slugify(nombre)[:32].strip("-")).strip().lower()
        if not _SLUG_FID.match(slug) or slug in _RESERVADOS_FID:
            raise MasterError("Ese enlace no sirve: usa 3 a 32 minúsculas, números o guiones, sin palabras reservadas.")
        pines, hashes = self._pines(elegidos=elegidos)
        nuevo = {"slug": slug, "name": nombre, "data_path": f"data/negocios/{slug}.xlsx", **hashes,
                 "nfc_enabled": True, "active": True, "created_at": datetime.now(UTC).isoformat()}

        def cambio(datos: dict) -> None:
            negocios = datos.setdefault("tenants", [])
            if any(t["slug"] == slug for t in negocios):
                raise MasterError(f"Ya existe un cliente con el enlace «{slug}».")
            negocios.append(nuevo)

        self.actualizar(cambio, f"negocios: alta de {slug}")
        return slug, pines

    tamano_logo = (512, 512)  # el de sava_loyalty/logo.py

    def guardar_logo(self, slug: str, png: bytes) -> None:
        """Queda junto a los datos del negocio; su Administración lo toma al guardar por primera vez."""
        self._subir(f"data/negocios/{slug}-logo.png", png, f"logo: {slug}")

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
        return self.cambiar_pin(slug, tuple(ROLES))

    def cambiar_pin(self, slug: str, roles, elegidos: dict[str, str] | None = None) -> dict[str, str]:
        """Cambia solo los PIN pedidos; el otro sigue igual."""
        roles = [r for r in ROLES if r in roles]
        if not roles:
            raise MasterError("Elige qué PIN quieres cambiar.")
        pines, hashes = self._pines(roles, elegidos)
        cuales = "nuevos PIN" if len(roles) == 2 else f"nuevo {ROLES[roles[0]]}"
        self._cambiar(slug, f"negocios: {cuales} de {slug}", **hashes)
        return pines

    def usar_pin_compartido(self, slug: str) -> None:
        """Devuelve un demo de SAVA a los PIN de la app. Un cliente nunca: quedaría sin poder entrar."""
        if slug not in DEMOS_COMPARTIDOS:
            raise MasterError("Solo los demos de SAVA pueden usar los PIN de la app.")
        self._cambiar(slug, f"negocios: {slug} usa los PIN de la app", staff_pin_hash="", admin_pin_hash="")


def abrir_registro(programa: str, repo: str, token: str, branch: str = "main", session=None):
    clase = RegistroFidelizacion if programa == "SAVA Fidelización" else Registro
    return clase(repo, token, branch, session)


class Catalogo(ArchivoJson):
    """Enlaces de todo lo que SAVA tiene en línea y qué programas son de prospectos."""

    ruta = RUTA_CATALOGO

    def agregar(self, nombre: str, categoria: str, url: str, detalle: str = "", negocio: str = "") -> None:
        """`negocio` junta en una sola tarjeta lo que se le vendió al mismo cliente; vacío = el nombre."""
        nombre, url, detalle = " ".join(nombre.split()), url.strip(), " ".join(detalle.split())
        negocio = " ".join(negocio.split())
        if len(negocio) > 60:
            raise MasterError("El nombre del cliente admite máximo 60 caracteres.")
        if not nombre or len(nombre) > 60:
            raise MasterError("Escribe el nombre (máximo 60 caracteres).")
        if categoria not in CATEGORIAS:
            raise MasterError("Elige una categoría de la lista.")
        if not url.startswith("https://") or any(c.isspace() for c in url):
            raise MasterError("El enlace debe empezar por https:// y no llevar espacios.")

        def cambio(datos: dict) -> None:
            enlaces = datos.setdefault("enlaces", [])
            if any(e["url"] == url for e in enlaces):
                raise MasterError("Ese enlace ya está guardado.")
            nuevo = {"nombre": nombre, "categoria": categoria, "url": url, "detalle": detalle}
            if negocio and categoria in VENDIDO:
                nuevo["negocio"] = negocio
            enlaces.append(nuevo)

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


class Auditoria(ArchivoJson):
    """Resultado de la última auditoría de seguridad: lo escribe quien audita, Master solo lo muestra."""

    ruta = "master/auditoria.json"


NIVELES = ["riesgo", "atencion", "ok"]  # del más grave al más tranquilo


def hallazgo(nivel: str, titulo: str, detalle: str) -> dict:
    return {"nivel": nivel, "titulo": titulo, "detalle": detalle}


def revisar_clientes(clientes: list[dict]) -> list[dict]:
    """Solo lo que necesita atención en el acceso de cada negocio, con su enlace para corregirlo."""
    salida = []
    for c in clientes:
        estados = c.get("acceso", {})
        malos = [r for r, e in estados.items() if e == "sin"]
        flojos = [r for r, e in estados.items() if e == "debil"]
        cuales = " y el ".join(ROLES.get(r, "la clave") for r in malos or flojos)
        cuales = cuales if cuales == "la clave" else f"el {cuales}"
        if malos:
            salida.append(hallazgo("riesgo", c["nombre"], f"Falta {cuales}: sin eso no se puede entrar.")
                          | {"cliente": c, "roles": malos})
        elif flojos:
            salida.append(hallazgo("atencion", c["nombre"], f"Cambia {cuales}: el cifrado actual es más fuerte.")
                          | {"cliente": c, "roles": flojos})
    return sorted(salida, key=lambda h: NIVELES.index(h["nivel"]))


def revisar_base(programa: str, info: dict, ahora: datetime) -> list[dict]:
    """Traduce lo que respondió GitHub sobre una base a revisiones en lenguaje sencillo."""
    salida = [hallazgo("ok", "Base privada", "Solo SAVA puede abrir los datos.") if info["privada"] else
              hallazgo("riesgo", "Base pública", "Cualquiera puede ver los datos. Ponla privada en GitHub hoy mismo.")]
    if not info["historial"]:
        salida.append(hallazgo("atencion", "Sin historial a la vista", "GitHub no dejó leer los cambios guardados."))
    elif info["cambios"]:
        salida.append(hallazgo("ok", "Copias de cada cambio", "Si algo se daña, se puede volver a una versión anterior."))
    vence = info["vence"]
    if vence is None:
        salida.append(hallazgo("ok", "Permiso de GitHub sin vencimiento", "Sigue activo hasta que lo anules en GitHub."))
    else:
        dias = (vence - ahora).days
        cuando = f"{vence.astimezone(BOGOTA):%d/%m/%Y}"
        if dias <= DIAS_AVISO_TOKEN:
            salida.append(hallazgo("riesgo" if dias <= 5 else "atencion", "El permiso de GitHub vence pronto",
                                   f"Vence el {cuando}. Si se vence, {programa} no se puede administrar desde aquí."))
        else:
            salida.append(hallazgo("ok", "Permiso de GitHub vigente", f"Vence el {cuando} (faltan {dias} días)."))
    return salida


def auditar(registros: dict[str, ArchivoJson], auditoria: Auditoria, ahora: datetime) -> dict:
    """Revisión en vivo de cada base y el último informe de auditoría. Un fallo no tumba lo demás."""
    def una(par):
        programa, base = par
        try:
            info = base.revisar_base()
        except MasterError as error:
            return {"programa": programa, "revisiones": [hallazgo("riesgo", "Sin conexión", str(error))], "cambios": []}
        return {"programa": programa, "revisiones": revisar_base(programa, info, ahora), "cambios": info["cambios"]}

    with ThreadPoolExecutor(max_workers=len(registros) + 1) as grupo:
        pendiente = grupo.submit(auditoria.leer)
        bases = list(grupo.map(una, registros.items()))
    try:
        informe = limpiar_informe(pendiente.result()[0])
    except (MasterError, ValueError):
        informe = {}
    return {"bases": bases, "informe": informe}


def respaldar(fuentes: dict[str, ArchivoJson]) -> bytes:
    """Un ZIP con la copia de cada base, sin repetir repositorios. Si una falla no se entrega nada: un respaldo
    incompleto que parece completo es peor que ninguno."""
    unicas: dict[str, tuple[str, ArchivoJson]] = {}
    for nombre, fuente in fuentes.items():
        unicas.setdefault(fuente.base, (nombre, fuente))
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_STORED) as paquete:
        for nombre, fuente in unicas.values():
            try:
                paquete.writestr(f"{slugify(nombre)}.zip", fuente.descargar())
            except MasterError as error:
                raise MasterError(f"No se hizo el respaldo. {nombre}: {error}") from error
    return salida.getvalue()


def limpiar_informe(datos: dict) -> dict:
    """Se queda con lo que la pantalla sabe mostrar; un archivo incompleto no la daña."""
    programas = [{"programa": str(p.get("programa", "")), "resumen": str(p.get("resumen", "")),
                  "estado": p.get("estado") if p.get("estado") in NIVELES else "atencion",
                  "pendientes": [str(x) for x in p.get("pendientes") or []]}
                 for p in datos.get("programas") or [] if isinstance(p, dict)]
    return {"fecha": str(datos.get("fecha", "")), "programas": programas} if programas else {}


def peor(niveles) -> str:
    return min(niveles, key=NIVELES.index, default="ok")


def fecha_corta(iso: str) -> str:
    """«2026-12-29T23:00:00Z» → «29/12/2026 18:00», hora de Bogotá."""
    return f"{datetime.fromisoformat(iso).astimezone(BOGOTA):%d/%m/%Y %H:%M}"


def qr_png(url: str) -> bytes:
    """QR del enlace, listo para imprimir."""
    salida = io.BytesIO()
    segno.make(url, error="m").save(salida, kind="png", scale=16, border=3, dark="#0D1117", light="#FFFFFF")
    return salida.getvalue()


def estado(cliente: dict) -> str:
    if not cliente["activo"]:
        return "Suspendido"
    return "Prospecto" if cliente["etapa"] == "prospecto" else "Cliente"


def agrupar(clientes: list[dict], enlaces: list[dict]) -> list[dict]:
    """Un negocio por tarjeta, con todo lo que se le vendió: programas creados aquí, apps propias y páginas de pago."""
    grupos: dict[str, dict] = {}
    propios = {c["url"] for c in clientes}
    vendidos = [e for e in enlaces if e["categoria"] in VENDIDO and e["url"] not in propios
                and e["url"].startswith("https://")]
    for pieza in [*clientes, *vendidos]:
        nombre = pieza.get("negocio") or pieza["nombre"]
        grupo = grupos.setdefault(slugify(nombre), {"nombre": nombre, "color": "", "piezas": []})
        grupo["color"] = grupo["color"] or pieza.get("color", "")
        grupo["piezas"].append(pieza)
    for clave, grupo in grupos.items():
        piezas = grupo["piezas"]
        estados = {estado(p) if "programa" in p else "Cliente" for p in piezas}
        grupo["clave"] = clave
        grupo["suspendido"] = "Suspendido" in estados
        grupo["estado"] = next(e for e in ("Cliente", "Prospecto", "Suspendido") if e in estados)
        # Para el buscador: que «Nequi», «celulares» o «fidelización» también encuentren al negocio.
        grupo["detalle"] = " ".join(f"{p['nombre']} {p.get('detalle', '')} {p.get('programa', p.get('categoria', ''))}"
                                    for p in piezas)
    return sorted(grupos.values(), key=lambda g: g["clave"])


def nombre_pieza(pieza: dict, grupo: dict) -> str:
    """«Fidelización», «Página de pago»… y con su nombre propio si el negocio tiene varias iguales."""
    if "programa" in pieza:
        return pieza["programa"].removeprefix("SAVA ")
    tipo = "Página de pago" if pieza["categoria"] == "Páginas de pago" else "Programa"
    iguales = sum(p.get("categoria") == pieza["categoria"] for p in grupo["piezas"])
    return f"{tipo}: {pieza['nombre']}" if iguales > 1 else tipo


def leer_datos_pago(session=None) -> dict[str, dict]:
    """Llave y titular oficiales por página. Es un apoyo: si no se puede leer, Master sigue igual."""
    try:
        r = (session or requests).get(URL_DATOS_PAGO, timeout=10)
        paginas = r.json()["paginas"] if r.status_code == 200 else []
        return {p["url"]: p for p in paginas}
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return {}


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
