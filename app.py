"""SAVA Master · panel de dirección de SAVA. La lógica está en core.py y el diseño en ui.py.

La estructura sigue la página de pagos de SAVA: marca arriba, accesos rápidos y tarjetas blancas.
"""

from __future__ import annotations

import time
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

import requests
import streamlit as st

import core
import ui

st.set_page_config(page_title="SAVA Master", page_icon=ui.ICONO, layout="wide", menu_items={})

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


# ---------- Datos ----------

def secreto(nombre: str, defecto: str = "") -> str:
    try:
        return str(st.secrets.get(nombre, defecto))
    except FileNotFoundError:
        return defecto


@st.cache_resource
def candado() -> core.Candado:
    return core.Candado()


@st.cache_resource
def _conexion(nombre: str) -> requests.Session:
    """Una conexión abierta por base: GitHub contesta más rápido si no se saluda de cero en cada lectura."""
    return requests.Session()


def programas() -> list[str]:
    """Programas conectados: los que tienen su repositorio y su token en Secrets."""
    return [p for p, info in core.PROGRAMAS.items() if secreto(info["secreto"]) and secreto(info.get("token", "GITHUB_TOKEN"))]


def registro(programa: str):
    info = core.PROGRAMAS[programa]
    return core.abrir_registro(programa, secreto(info["secreto"]), secreto(info.get("token", "GITHUB_TOKEN")),
                               secreto("GITHUB_BRANCH", "main"), session=_conexion(programa))


def entrega(url: str, claves: dict[str, str]) -> None:
    """Enlace y claves listos para copiar. Es la única vez que se muestran."""
    st.code("\n".join([f"Enlace: {url}", *(f"{n}: {v}" for n, v in claves.items())]), language=None, wrap_lines=True)


def catalogo() -> core.Catalogo:
    repo = secreto("REPO_MASTER") or secreto("REPO_BASIC")
    return core.Catalogo(repo, secreto("GITHUB_TOKEN"), secreto("GITHUB_BRANCH", "main"), session=_conexion("catalogo"))


@st.cache_data(ttl="5m", show_spinner="Cargando tus programas…")
def _leer() -> dict:
    return core.leer_todo({p: registro(p) for p in programas()}, catalogo())


def conectada() -> bool:
    """Para la etiqueta de arriba: verde si todas las bases respondieron en la última lectura."""
    try:
        return not _leer()["errores"]
    except core.MasterError:
        return False


def cargar() -> dict:
    """Lee GitHub una vez y reutiliza el resultado: cambiar de pantalla o filtrar no vuelve a consultar."""
    datos = _leer()
    if datos["errores"]:
        _leer.clear()  # un fallo pasajero no debe quedarse guardado
        for error in datos["errores"]:
            st.warning(error)
    return datos


def avisar(detalle: str = "") -> None:
    """El aviso «Cambio guardado» sale en la siguiente vuelta, ya con los datos al día."""
    st.session_state.aviso = core.aviso_guardado(detalle)


def guardar(accion, detalle: str) -> None:
    """Ejecuta un cambio, avisa y refresca. Si falla, el error se muestra donde se pulsó."""
    try:
        with st.spinner("Guardando…"):
            accion()
    except core.MasterError as error:
        st.error(str(error))
        return
    _leer.clear()
    avisar(detalle)
    st.rerun()


# ---------- Ventanas ----------

@st.dialog("Clave nueva", icon=":material/key:")
def ventana_clave(c: dict) -> None:
    if clave := st.session_state.get("clave_nueva"):
        ui.listo("Cambio guardado. Cópiala ahora: no se vuelve a mostrar.")
        entrega(c["url"], clave)
        return
    st.write(f"La clave actual de **{c['nombre']}** dejará de servir.")
    if st.button("Generar clave nueva", type="primary", width="stretch"):
        try:
            with st.spinner("Guardando…"):
                st.session_state.clave_nueva = registro(c["programa"]).nueva_clave(c["slug"])
        except core.MasterError as error:
            st.error(str(error))
            return
        st.toast(core.aviso_guardado(f"clave nueva de {c['nombre']}"), icon=":material/check_circle:")
        st.rerun(scope="fragment")


@st.dialog("Suspender programa", icon=":material/pause_circle:")
def ventana_suspender(c: dict) -> None:
    st.write(f"**{c['nombre']}** no podrá entrar hasta que lo reactives. Sus datos no se borran.")
    if st.button("Suspender", type="primary", width="stretch"):
        guardar(lambda: registro(c["programa"]).activar(c["slug"], False), f"{c['nombre']} quedó suspendido")


@st.dialog("Agregar enlace", icon=":material/add_link:")
def ventana_agregar() -> None:
    with st.form("enlace", border=False):
        nombre = st.text_input("Nombre", max_chars=60)
        tipo = st.selectbox("Categoría", core.CATEGORIAS, index=1)
        url = st.text_input("Enlace", placeholder="https://…")
        detalle = st.text_input("Para quién o qué hace")
        enviado = st.form_submit_button("Guardar enlace", type="primary", width="stretch")
    if enviado:
        guardar(lambda: catalogo().agregar(nombre, tipo, url, detalle), f"{nombre.strip() or 'enlace'} agregado")


@st.dialog("Quitar enlace", icon=":material/link_off:")
def ventana_quitar(enlaces: list[dict]) -> None:
    st.write("Solo sale de esta lista: la página o el programa sigue en línea.")
    e = st.selectbox("Enlace", enlaces, format_func=lambda e: f"{e['nombre']} · {e['categoria']}", index=None,
                     placeholder="Elige uno")
    if st.button("Quitar de la lista", type="primary", width="stretch", disabled=e is None):
        guardar(lambda: catalogo().quitar(e["url"]), f"{e['nombre']} salió de la lista")


# ---------- Pantallas ----------

def inicio() -> None:
    datos = cargar()
    clientes, todos = datos["clientes"], core.productos(datos["clientes"], datos["enlaces"])
    ahora = datetime.now(ZoneInfo("America/Bogota"))
    izquierda, derecha = st.columns([3, 1], vertical_alignment="bottom")
    with izquierda:
        ui.hero(f"{core.saludo(ahora.hour)}, Joseph",
                f"{DIAS[ahora.weekday()].capitalize()} {ahora.day} de {MESES[ahora.month - 1]}", lema=True)
    if derecha.button("Crear programa", icon=":material/add:", type="primary", width="stretch"):
        st.switch_page(P_CREAR)
    en = [e["categoria"] for e in todos]
    with st.container(key="panel_resumen"):
        ui.cabeza("Resumen", "Todo lo que SAVA tiene en línea hoy.")
        ui.cifras([("Programas de clientes", en.count("Programas de clientes")),
                   ("Páginas de pago", en.count("Páginas de pago")),
                   ("Prospectos con demo", sum(core.estado(c) == "Prospecto" for c in clientes)),
                   ("Suspendidos", sum(not c["activo"] for c in clientes))])
    if clientes:
        ui.seccion("Últimos creados", len(clientes[-3:]))
        rejilla(clientes[-3:][::-1])
    accesos = [e for e in todos if e["categoria"] == "SAVA"]
    with st.container(key="panel_accesos"):
        ui.cabeza("Accesos de SAVA", "Toca una tarjeta para abrirla.", len(accesos))
        if accesos:
            ui.enlaces(accesos)
        else:
            ui.vacio("Aún no hay accesos guardados. Agrégalos en Productos.")


@st.fragment
def formulario(clientes: list[dict]) -> None:
    """Va en un fragmento: al escribir solo se actualiza la vista previa, no toda la página."""
    izquierda, derecha = st.columns([1.2, 1], gap="medium")
    with izquierda, st.container(key="panel_datos"):
        barra = st.empty()
        with st.container(key="paso_1"):
            ui.paso(1, "Elige el programa", True)
            disponibles = programas()
            programa = st.segmented_control("Programa", disponibles, default=disponibles[0], required=True,
                                            width="stretch")
            info = core.PROGRAMAS[programa]
            etapa = st.segmented_control("¿Para quién es?", ["prospecto", "cliente"], default="prospecto",
                                         required=True, format_func={"prospecto": "Prospecto", "cliente": "Cliente"}.get,
                                         width="stretch")
        with st.container(key="paso_2"):
            cabeza_2 = st.empty()
            nombre = st.text_input("Nombre del negocio", max_chars=60, live=True, placeholder="Como lo ve su clientela")
            if "admin" in info:  # el tipo es único y el color se elige dentro del programa
                perfil, color = next(iter(info["perfiles"])), ui.AZUL
                st.caption("El color, el logo y el premio se ponen después, en Administración del negocio.")
            else:
                a, b = st.columns([3, 1])
                perfil = a.selectbox("Tipo de negocio", list(info["perfiles"]), format_func=info["perfiles"].get,
                                     key=f"perfil-{programa}")
                color = b.color_picker("Color", ui.AZUL)
            slug = st.text_input("Final del enlace (opcional)", live=True, max_chars=40,
                                 placeholder=core.slugify(nombre) or "Se arma con el nombre")
        with cabeza_2.container():
            ui.paso(2, "Escribe los datos", bool(nombre.strip()))
        with barra.container():
            ui.progreso(1 + bool(nombre.strip()))
    final = slug.strip().lower() or core.slugify(nombre)
    url = f"{info['url']}/?n={final or '…'}"
    with derecha, st.container(key="panel_previa"):
        ui.paso(3, "Revisa y crea", False)
        ui.vista_previa(nombre.strip(), info["perfiles"][perfil], color, url)
        usados = [c for c in clientes if c["programa"] == programa]
        repetido = any(c["slug"] == final for c in usados)
        if repetido:
            st.warning("Ese enlace ya existe en este programa. Cambia el final del enlace.")
        elif len(usados) >= core.MAX_RECOMENDADO:
            st.warning(f"{programa} ya tiene {len(usados)} negocios; se recomiendan {core.MAX_RECOMENDADO} por base.")
        if st.button("Crear programa", type="primary", width="stretch", disabled=not nombre.strip() or repetido):
            try:
                with st.spinner("Creando el programa…"):
                    final, claves = registro(programa).crear(nombre, slug, perfil, color)
            except core.MasterError as error:
                st.error(str(error))
                return
            st.session_state.nuevo = {"nombre": nombre.strip(), "url": f"{info['url']}/?n={final}", "claves": claves,
                                      "admin": info.get("admin", "")}
            avisar(f"{nombre.strip()} creado")
            try:
                catalogo().marcar(f"{programa}/{final}", etapa)
            except core.MasterError:
                st.session_state.aviso = "Se creó, pero no se guardó si es prospecto. Márcalo en Clientes."
            _leer.clear()
            st.rerun()


def crear() -> None:
    if nuevo := st.session_state.get("nuevo"):
        ui.hero(f"{nuevo['nombre']} ya está creado", "Copia el acceso ahora: no se vuelve a mostrar.")
        with st.container(key="panel_listo"):
            ui.listo("Cambio guardado. El programa ya está en línea.")
            entrega(nuevo["url"], nuevo["claves"])
            a, b, c = st.columns(3)
            a.link_button("Abrir programa", nuevo["url"], icon=":material/open_in_new:", type="primary", width="stretch")
            texto = f"Hola, este es el programa de {nuevo['nombre']}, hecho por SAVA: {nuevo['url']}"
            b.link_button("Enviar por WhatsApp", f"https://wa.me/?text={quote(texto)}", icon=":material/send:",
                          width="stretch")
            c.button("Crear otro", icon=":material/add:", width="stretch", on_click=st.session_state.pop, args=("nuevo",))
            if nuevo["admin"]:
                st.info("Falta un paso: entra a Administración con su PIN y pon el nombre, el color, el logo y el premio. "
                        f"[Abrir Administración]({nuevo['url']}{nuevo['admin']})")
            st.caption("El mensaje de WhatsApp lleva solo el enlace. El acceso lo envías tú aparte.")
        return
    ui.hero("Crear un programa", "Tres pasos: elige, escribe el nombre y entrégalo con su enlace y su clave.")
    if programas():
        formulario(cargar()["clientes"])
        faltan = [p for p in core.PROGRAMAS if p not in programas()]
        if faltan:
            with st.container(key="panel_faltan"):
                for p in faltan:
                    st.caption(f"{p} aún no está conectado: faltan `{core.PROGRAMAS[p]['secreto']}` y su token en Secrets.")
    else:
        st.warning("Configura `REPO_BASIC` o `REPO_STOCK` en Secrets.")


def tarjeta(c: dict) -> None:
    clave = f"{core.PROGRAMAS[c['programa']]['secreto']}-{c['slug']}"
    with st.container(key=f"card_{clave}"):
        ui.ficha(c, core.estado(c))
        fila = st.container(horizontal=True, wrap=False)
        fila.link_button("Abrir", c["url"], icon=":material/open_in_new:", width="stretch")
        with fila.popover("Gestionar", width="stretch"):
            if c["activo"]:
                if st.button("Suspender", key=f"s-{clave}", icon=":material/pause_circle:", width="stretch"):
                    ventana_suspender(c)
            elif st.button("Reactivar", key=f"r-{clave}", icon=":material/play_circle:", width="stretch"):
                guardar(lambda: registro(c["programa"]).activar(c["slug"], True), f"{c['nombre']} está activo")
            otra = "cliente" if c["etapa"] == "prospecto" else "prospecto"
            if st.button(f"Pasar a {otra}", key=f"e-{clave}", icon=":material/swap_horiz:", width="stretch"):
                guardar(lambda: catalogo().marcar(f"{c['programa']}/{c['slug']}", otra), f"{c['nombre']} ahora es {otra}")
            if st.button("Clave nueva", key=f"k-{clave}", icon=":material/key:", width="stretch"):
                st.session_state.pop("clave_nueva", None)
                ventana_clave(c)


def rejilla(clientes: list[dict]) -> None:
    for i in range(0, len(clientes), 3):
        for columna, c in zip(st.columns(3), clientes[i:i + 3], strict=False):
            with columna:
                tarjeta(c)


@st.fragment
def lista_clientes(clientes: list[dict]) -> None:
    """Buscar y filtrar solo redibuja esta parte."""
    grupos = {"Todos": clientes} | {n: [c for c in clientes if core.estado(c) == e] for n, e in
                                    [("Clientes", "Cliente"), ("Prospectos", "Prospecto"), ("Suspendidos", "Suspendido")]}
    with st.container(key="panel_filtros"):
        a, b = st.columns([1, 1.4], vertical_alignment="center")
        texto = a.text_input("Buscar", placeholder="Buscar negocio", icon=":material/search:", live=True,
                             label_visibility="collapsed")
        filtro = b.pills("Estado", list(grupos), default="Todos", required=True, label_visibility="collapsed",
                         format_func=lambda g: f"{g} {len(grupos[g])}")
    visibles = core.buscar(grupos[filtro], texto)
    ui.seccion(filtro, len(visibles))
    if visibles:
        rejilla(visibles)
    else:
        st.info("Nada coincide con esa búsqueda.")


def pantalla_clientes() -> None:
    clientes = sorted(cargar()["clientes"], key=lambda c: c["nombre"].lower())
    ui.hero("Clientes y prospectos", "Los programas que creas desde aquí. Los anteriores están en Productos.")
    if not clientes:
        with st.container(key="panel_vacio"):
            ui.cabeza("Aún no has creado programas", "Crea el primero para un prospecto y aparecerá aquí con su enlace.")
            if st.button("Crear programa", icon=":material/add:", type="primary"):
                st.switch_page(P_CREAR)
        return
    lista_clientes(clientes)


@st.fragment
def lista_productos(todos: list[dict], enlaces: list[dict]) -> None:
    with st.container(key="panel_buscar"):
        a, b, c, d = st.columns([1.4, 2, .8, .8], vertical_alignment="center")
        texto = a.text_input("Buscar", placeholder="Buscar producto o negocio", icon=":material/search:", live=True,
                             label_visibility="collapsed")
        categoria = b.pills("Categoría", ["Todos", *core.CATEGORIAS], default="Todos", required=True,
                            label_visibility="collapsed")
        if c.button("Agregar", icon=":material/add_link:", type="primary", width="stretch"):
            ventana_agregar()
        if d.button("Quitar", icon=":material/link_off:", width="stretch", disabled=not enlaces):
            ventana_quitar(enlaces)
    visibles = core.buscar(todos, texto)
    hay = False
    for i, nombre in enumerate(core.CATEGORIAS):
        if categoria not in ("Todos", nombre):
            continue
        if grupo := [e for e in visibles if e["categoria"] == nombre]:
            hay = True
            with st.container(key=f"panel_cat_{i}"):
                ui.cabeza(nombre, cantidad=len(grupo))
                ui.enlaces(grupo)
    if not hay:
        st.info("Nada coincide con esa búsqueda.")


def pantalla_productos() -> None:
    datos = cargar()
    ui.hero("Productos en línea", "Todo lo que SAVA tiene publicado. Toca una tarjeta para abrirla.")
    lista_productos(core.productos(datos["clientes"], datos["enlaces"]), datos["enlaces"])


def salir() -> None:
    st.session_state.clear()


def entrar() -> None:
    ui.lockup()
    with st.container(key="panel_entrada"):
        ui.cabeza("Entra a SAVA Master", "Escribe la clave maestra para continuar.")
        if st.session_state.pop("expiro", False):
            st.info("Por seguridad cerramos la sesión tras 30 minutos sin uso.")
        maestra = secreto("MASTER_PASSWORD")
        if len(maestra) < core.CLAVE_MIN:
            st.error(f"Agrega `MASTER_PASSWORD` en Secrets ({core.CLAVE_MIN} caracteres o más).")
            return
        with st.form("entrar", border=False):
            clave = st.text_input("Clave maestra", type="password")
            enviado = st.form_submit_button("Entrar", type="primary", width="stretch")
        if enviado:
            if candado().probar(clave, maestra):
                st.session_state.dentro = True
                st.session_state.ultimo = time.time()
                st.rerun()
            minutos = candado().minutos_bloqueado()
            st.error(f"Demasiados intentos. Espera {minutos} min." if minutos else "Clave incorrecta.")
    ui.pie()


def menu(actual) -> None:
    """Los accesos rápidos, como los cuatro botones de la página de pagos. El de la pantalla abierta se resalta."""
    with st.container(key="menu"):
        for p in MENU:
            nombre = p.url_path or "inicio"
            with st.container(key=f"{'iron' if p.url_path == actual.url_path else 'ir'}_{nombre}"):
                st.page_link(p, width="stretch")


P_INICIO = st.Page(inicio, title="Inicio", icon=":material/home:", default=True)
P_CREAR = st.Page(crear, title="Crear", icon=":material/add_circle:", url_path="crear")
MENU = [P_INICIO, P_CREAR,
        st.Page(pantalla_clientes, title="Clientes", icon=":material/storefront:", url_path="clientes"),
        st.Page(pantalla_productos, title="Productos", icon=":material/apps:", url_path="productos")]

ui.estilos()
dentro = st.session_state.get("dentro", False)
if dentro and not core.sesion_vigente(st.session_state.get("ultimo"), time.time()):
    st.session_state.clear()
    st.session_state.expiro, dentro = True, False
pagina = st.navigation(MENU, position="hidden")
if dentro:
    st.session_state.ultimo = time.time()
    if aviso := st.session_state.pop("aviso", None):
        st.toast(aviso, icon=":material/check_circle:")
    with st.container(key="marca", horizontal=True, vertical_alignment="center"):
        ui.marca(conectada())
        st.button("Salir", key="salir", icon=":material/logout:", on_click=salir)
    menu(pagina)
    try:
        pagina.run()
    except core.MasterError as error:
        st.error(str(error))
    ui.pie()
else:
    entrar()
