"""SAVA Master · panel de dirección de SAVA. La lógica está en core.py y el diseño en ui.py.

La estructura sigue la página de pagos de SAVA: marca arriba, accesos rápidos y tarjetas blancas.
"""

from __future__ import annotations

import secrets
import time
from datetime import UTC, datetime
from urllib.parse import quote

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
def sesiones() -> core.Sesiones:
    return core.Sesiones()


@st.cache_resource
def una_vez() -> core.UnaVez:
    return core.UnaVez()


def ficha(operacion: str) -> str:
    """Número de la operación en curso: cambia solo cuando termina (`terminar`)."""
    return st.session_state.setdefault(f"ficha-{operacion}", secrets.token_hex(8))


def terminar(operacion: str) -> None:
    una_vez().olvidar(ficha(operacion))
    del st.session_state[f"ficha-{operacion}"]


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


@st.cache_data(ttl="5m", show_spinner="Revisando la seguridad…")
def _auditar() -> dict:
    informe = core.Auditoria(secreto("REPO_MASTER") or secreto("REPO_BASIC"), secreto("GITHUB_TOKEN"),
                             secreto("GITHUB_BRANCH", "main"), session=_conexion("auditoria"))
    return core.auditar({p: registro(p) for p in programas()}, informe, datetime.now(UTC))


@st.cache_data(ttl="1h", show_spinner=False)
def _datos_pago() -> dict[str, dict]:
    return core.leer_datos_pago(_conexion("datos_pago"))


def olvidar_lecturas() -> None:
    _leer.clear()
    _auditar.clear()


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


def sesion_al_dia() -> bool:
    """Las ventanas y fragmentos no pasan por el control de arriba: cada guardado lo revisa aquí."""
    if not core.sesion_vigente(st.session_state.get("ultimo"), time.time()):
        return False
    st.session_state.ultimo = time.time()
    sesiones().usar(st.session_state.get("ficha_sesion"), secreto("MASTER_PASSWORD"), time.time())
    return True


def guardar(accion, detalle: str, *, seguir: bool = False) -> None:
    """Ejecuta un cambio, avisa y refresca. Si falla, el error se muestra donde se pulsó.

    Con `seguir` la ventana queda abierta y en la misma sección, ya con el dato nuevo."""
    if not sesion_al_dia():
        st.rerun(scope="app")
    try:
        with st.spinner("Guardando…"):
            accion()
    except core.MasterError as error:
        st.error(str(error))
        return
    olvidar_lecturas()
    if seguir:
        st.toast(core.aviso_guardado(detalle), icon=":material/check_circle:")
        st.rerun(scope="fragment")
    avisar(detalle)
    st.rerun()


# ---------- Ventanas ----------

def id_de(c: dict) -> str:
    return f"{core.PROGRAMAS[c['programa']]['secreto']}-{c['slug']}"


def elegir_pines(roles, clave: str, pregunta: str = "¿Cómo lo quieres?") -> dict[str, str]:
    """Automático (recomendado) o escrito a mano. Devuelve solo lo escrito."""
    modo = st.segmented_control(pregunta, ["auto", "propio"], default="auto", required=True, width="stretch",
                                format_func={"auto": "Automático", "propio": "Lo escribo yo"}.get,
                                key=f"modo-{clave}")
    if modo == "auto":
        return {}
    return {rol: st.text_input(core.ROLES[rol], max_chars=core.PIN_MAX, key=f"pin-{rol}-{clave}", autocomplete="off",
                               placeholder=f"Solo números, de {core.PIN_MIN} a {core.PIN_MAX}") for rol in roles}


def cambiar_acceso(c: dict, accion) -> None:
    """Guarda el PIN o la clave y lo deja en pantalla una sola vez, en el mismo lugar."""
    if not sesion_al_dia():
        st.rerun(scope="app")
    operacion = f"acceso-{id_de(c)}"
    try:
        with st.spinner("Guardando…"):
            claves = una_vez().hacer(ficha(operacion), accion)
    except core.MasterError as error:
        st.error(str(error))
        return
    olvidar_lecturas()
    st.session_state.entregar = {"id": id_de(c), "claves": claves}
    terminar(operacion)
    st.toast(core.aviso_guardado(f"acceso nuevo de {c['nombre']}"), icon=":material/check_circle:")
    st.rerun(scope="fragment")


def panel_acceso(c: dict) -> None:
    """Cambiar los PIN (Fidelización) o la clave (Basic y Stock). Se usa en «PIN y claves» y en la ficha."""
    clave, r = id_de(c), registro(c["programa"])
    nuevo = st.session_state.get("entregar")
    if nuevo and nuevo["id"] == clave:
        ui.listo("Cambio guardado. Cópialo ahora: no se vuelve a mostrar.")
        entrega(c["url"], nuevo["claves"])
        if st.button("Ya lo copié", key=f"copiado-{clave}", type="primary", width="stretch"):
            del st.session_state["entregar"]
            st.rerun(scope="fragment")  # sigue en el mismo negocio y en la misma sección
        return
    ui.accesos(c["acceso"])
    if c["programa"] != "SAVA Fidelización":
        st.caption("Se crea una clave al azar. La actual deja de servir.")
        if st.button("Crear clave nueva", key=f"cambiar-{clave}", icon=":material/key:", type="primary", width="stretch"):
            cambiar_acceso(c, lambda: r.nueva_clave(c["slug"]))
        return
    es_demo = c["slug"] in core.DEMOS_COMPARTIDOS
    if "compartido" in c["acceso"].values():
        st.info("Este demo abre con los mismos PIN de la app de Fidelización. Si le pones uno aquí, tendrá el suyo propio.")
    cual = st.segmented_control("¿Qué PIN quieres cambiar?", [*core.ROLES, "ambos"], default="mostrador", required=True,
                                width="stretch", key=f"cual-{clave}", format_func={
                                    "mostrador": "Mostrador", "administracion": "Administración", "ambos": "Los dos"}.get)
    roles = list(core.ROLES) if cual == "ambos" else [cual]
    escritos = elegir_pines(roles, clave)
    st.caption("El PIN anterior deja de servir y se cierra la sesión donde esté abierto, en menos de un minuto. "
               "Los puntos y clientes del negocio no se tocan.")
    incompleto = any(not v.strip() for v in escritos.values())
    if st.button("Cambiar los dos PIN" if cual == "ambos" else f"Cambiar {core.ROLES[cual]}", key=f"cambiar-{clave}",
                 icon=":material/pin:", type="primary", width="stretch", disabled=incompleto):
        cambiar_acceso(c, lambda: r.cambiar_pin(c["slug"], roles, escritos))
    if es_demo and "compartido" not in c["acceso"].values() and st.button(
            "Volver a los PIN de la app", key=f"compartir-{clave}", icon=":material/undo:", width="stretch"):
        guardar(lambda: r.usar_pin_compartido(c["slug"]), f"{c['nombre']} usa los PIN de la app", seguir=True)


def al_dia(negocio: dict) -> dict:
    """El negocio como está guardado ahora: la ventana sigue abierta después de cada cambio."""
    try:
        datos = _leer()
    except core.MasterError:
        return negocio
    if datos["errores"]:
        _leer.clear()  # igual que en `cargar`: un fallo pasajero no debe quedarse guardado
        return negocio
    grupos = core.agrupar(datos["clientes"], datos["enlaces"])
    return next((n for n in grupos if n["clave"] == negocio["clave"]), negocio)


@st.dialog("Administrar negocio", icon=":material/storefront:", width="medium", on_dismiss="rerun")
def ventana_negocio(negocio: dict) -> None:
    negocio = al_dia(negocio)
    piezas = {p["url"]: p for p in negocio["piezas"]}
    elegida = next(iter(piezas))
    ui.negocio(negocio)
    if len(piezas) > 1:
        elegida = st.pills("Qué quieres ver", list(piezas), default=elegida, required=True,
                           format_func=lambda u: core.nombre_pieza(piezas[u], negocio), key=f"pieza-{negocio['clave']}")
    pieza = piezas[elegida]
    if "programa" in pieza:
        panel_programa(pieza)
    else:
        panel_enlace(pieza)


def panel_qr(url: str, archivo: str, boton: str, admin: str = "") -> None:
    st.code(url, language=None, wrap_lines=True)
    qr = core.qr_png(url)
    a, b = st.columns([1, 1.4], vertical_alignment="center")
    a.image(qr, width="stretch")
    with b:
        st.caption("El mismo enlace sirve para el chip NFC y para imprimir el QR.")
        st.link_button(boton, url, icon=":material/open_in_new:", type="primary", width="stretch")
        if admin:
            st.link_button("Abrir Administración", url + admin, icon=":material/tune:", width="stretch")
        st.download_button("Descargar QR", qr, f"qr-{archivo}.png", "image/png", icon=":material/download:",
                           width="stretch", on_click="ignore", key=f"qr-{archivo}")


def panel_enlace(e: dict) -> None:
    """Páginas de pago y programas a la medida: no tienen PIN en Master, solo enlace, QR y datos de cobro."""
    if e.get("detalle"):
        st.caption(e["detalle"])
    panel_qr(e["url"], core.slugify(e["nombre"]), "Abrir página" if e["categoria"] == "Páginas de pago" else "Abrir programa")
    if pago := _datos_pago().get(e["url"]):
        filas = [("Llave", pago["llave"]), ("Titular", pago["titular"])]
        if pago.get("nequi"):
            filas.append(("Nequi", pago["nequi"]))
        ui.datos(filas)
        st.caption("Es la llave oficial que vigilan los robots. Por seguridad no se cambia desde aquí.")


def panel_programa(c: dict) -> None:
    clave = id_de(c)
    st.caption(f"{c['programa']} · {c['tipo']} · {core.estado(c)}")
    acceso = "PIN" if c["programa"] == "SAVA Fidelización" else "Clave"
    vista = st.segmented_control("Sección", ["Enlace y QR", acceso, "Estado"], default="Enlace y QR", required=True,
                                 label_visibility="collapsed", width="stretch", key=f"vista-{clave}")
    if vista == "Enlace y QR":
        panel_qr(c["url"], c["slug"], "Abrir programa", core.PROGRAMAS[c["programa"]].get("admin", ""))
    elif vista == "Estado":
        otra = "cliente" if c["etapa"] == "prospecto" else "prospecto"
        if st.button(f"Pasar a {otra}", key=f"e-{clave}", icon=":material/swap_horiz:", width="stretch"):
            guardar(lambda: catalogo().marcar(f"{c['programa']}/{c['slug']}", otra), f"{c['nombre']} ahora es {otra}",
                    seguir=True)
        if c["activo"]:
            st.caption("Al suspenderlo nadie podrá entrar hasta que lo reactives. Sus datos no se borran.")
            if st.button("Suspender programa", key=f"s-{clave}", icon=":material/pause_circle:", width="stretch"):
                guardar(lambda: registro(c["programa"]).activar(c["slug"], False), f"{c['nombre']} quedó suspendido",
                        seguir=True)
        elif st.button("Reactivar programa", key=f"r-{clave}", icon=":material/play_circle:", type="primary",
                       width="stretch"):
            guardar(lambda: registro(c["programa"]).activar(c["slug"], True), f"{c['nombre']} está activo", seguir=True)
    else:
        panel_acceso(c)


@st.dialog("Descargar respaldo", icon=":material/cloud_download:")
def ventana_respaldo() -> None:
    if copia := st.session_state.get("respaldo"):
        ui.listo("El respaldo está listo y completo.")
        st.download_button("Guardar en este equipo", copia["datos"], copia["nombre"], "application/zip", type="primary",
                           icon=":material/download:", width="stretch", on_click="ignore")
        st.caption("Trae datos de los clientes: guárdalo en un lugar privado y no lo mandes por WhatsApp.")
        return
    st.write("Baja en un solo archivo la copia de: " + ", ".join(programas()) + ".")
    with st.form("respaldo_form", border=False):
        clave = st.text_input("Vuelve a escribir la clave maestra", type="password")
        enviado = st.form_submit_button("Preparar respaldo", type="primary", width="stretch")
    if not enviado:
        return
    if not sesion_al_dia():
        st.rerun(scope="app")
    if not candado().probar(clave, secreto("MASTER_PASSWORD")):
        minutos = candado().minutos_bloqueado()
        st.error(f"Demasiados intentos. Espera {minutos} min." if minutos else "Clave incorrecta.")
        return
    try:
        with st.spinner("Copiando las bases…"):
            datos = core.respaldar({p: registro(p) for p in programas()} | {"Catálogo": catalogo()})
    except core.MasterError as error:
        st.error(str(error))
        return
    st.session_state.respaldo = {"datos": datos, "nombre": f"respaldo-sava-{datetime.now(core.BOGOTA):%Y-%m-%d-%H%M}.zip"}
    st.rerun(scope="fragment")


@st.dialog("Agregar enlace", icon=":material/add_link:")
def ventana_agregar(negocios: list[str]) -> None:
    with st.form("enlace", border=False):
        nombre = st.text_input("Nombre", max_chars=60)
        tipo = st.selectbox("Categoría", core.CATEGORIAS, index=1)
        url = st.text_input("Enlace", placeholder="https://…")
        detalle = st.text_input("Para quién o qué hace")
        negocio = st.selectbox("Cliente", negocios, index=None, accept_new_options=True,
                               placeholder="Elige uno o escribe uno nuevo",
                               help="Solo para programas de clientes y páginas de pago: junta todo lo del mismo negocio.")
        enviado = st.form_submit_button("Guardar enlace", type="primary", width="stretch")
    if enviado:
        guardar(lambda: catalogo().agregar(nombre, tipo, url, detalle, negocio or ""), f"{nombre.strip() or 'enlace'} agregado")


@st.dialog("Quitar enlace", icon=":material/link_off:")
def ventana_quitar(enlaces: list[dict]) -> None:
    st.write("Solo sale de esta lista: la página o el programa sigue en línea.")
    e = st.selectbox("Enlace", enlaces, format_func=lambda e: f"{e['nombre']} · {e['categoria']}", index=None,
                     placeholder="Elige uno")
    if st.button("Quitar de la lista", type="primary", width="stretch", disabled=e is None):
        guardar(lambda: catalogo().quitar(e["url"]), f"{e['nombre']} salió de la lista")


# ---------- Pantallas ----------

def faltantes() -> list[str]:
    return [p for p in core.PROGRAMAS if p not in programas()]


def aviso_sin_conectar(p: str) -> str:
    info = core.PROGRAMAS[p]
    return (f"{p} aún no está conectado. En Streamlit, abre Settings, Secrets y agrega "
            f"`{info['secreto']}` y `{info.get('token', 'GITHUB_TOKEN')}`.")


def ir_a_pin(h: dict) -> None:
    c, roles = h["cliente"], h["roles"]
    st.session_state.pin_programa = c["programa"]
    st.session_state.pin_negocio = id_de(c)
    if c["programa"] == "SAVA Fidelización":
        st.session_state[f"cual-{id_de(c)}"] = "ambos" if len(roles) > 1 else roles[0]
    st.switch_page(P_PIN)


def inicio() -> None:
    datos = cargar()
    clientes, todos = datos["clientes"], core.productos(datos["clientes"], datos["enlaces"])
    ahora = datetime.now(core.BOGOTA)
    ui.hero(f"{core.saludo(ahora.hour)}, Joseph",
            f"{DIAS[ahora.weekday()].capitalize()} {ahora.day} de {MESES[ahora.month - 1]}. ¿Qué quieres hacer?")
    with st.container(key="tareas"):
        for i, (pagina, titulo, detalle) in enumerate([
                (P_CREAR, "Crear un programa", "Para un prospecto o un cliente, en tres pasos."),
                (P_PIN, "Cambiar un PIN o clave", "Fidelización, Basic y Stock, desde aquí."),
                (P_CLIENTES, "Administrar un negocio", "Todo lo vendido: programas y páginas de pago."),
                (P_SEGURIDAD, "Revisar la seguridad", "Bases, permisos y últimos cambios.")]):
            with st.container(key=f"tarea_{i}"):
                st.page_link(pagina, label=titulo, width="stretch")
                ui.nota(detalle)
    pendientes = core.revisar_clientes(clientes)
    if pendientes or faltantes():
        with st.container(key="panel_pendientes"):
            ui.cabeza("Por atender", "Lo que necesita algo de ti.")
            for i, h in enumerate(pendientes):
                a, b = st.columns([3, 1], vertical_alignment="center")
                with a:
                    ui.revisiones([h])
                if b.button("Corregir", key=f"corregir-{i}", width="stretch"):
                    ir_a_pin(h)
            for p in faltantes():
                st.info(aviso_sin_conectar(p))
    with st.container(key="panel_resumen"):
        ui.cabeza("Resumen", "Todo lo que SAVA tiene en línea hoy.")
        en = [e["categoria"] for e in todos]
        negocios = core.agrupar(clientes, datos["enlaces"])
        ui.cifras([("Clientes", sum(n["estado"] == "Cliente" for n in negocios)),
                   ("Programas de clientes", en.count("Programas de clientes")),
                   ("Páginas de pago", en.count("Páginas de pago")),
                   ("Prospectos y demos", sum(n["estado"] == "Prospecto" for n in negocios))])
    accesos = [e for e in todos if e["categoria"] == "SAVA"]
    with st.container(key="panel_accesos"):
        ui.cabeza("Accesos de SAVA", "Toca una tarjeta para abrirla.", len(accesos))
        if accesos:
            ui.enlaces(accesos)
        else:
            ui.vacio("Aún no hay accesos guardados. Agrégalos en Enlaces.")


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
                                            key="crear_programa",
                                            format_func=lambda p: p.removeprefix("SAVA "),
                                            width="stretch")
            info = core.PROGRAMAS[programa]
            etapa = st.segmented_control("¿Para quién es?", ["prospecto", "cliente"], default="prospecto",
                                         required=True, key="crear_etapa", format_func={"prospecto": "Prospecto", "cliente": "Cliente"}.get,
                                         width="stretch")
        with st.container(key="paso_2"):
            cabeza_2 = st.empty()
            nombre = st.text_input("Nombre del negocio", max_chars=60, live=True, key="crear_nombre",
                                   placeholder="Como lo ve su clientela")
            if "admin" in info:  # el tipo es único y el color se elige dentro del programa
                perfil, color = next(iter(info["perfiles"])), ui.AZUL
                st.caption("El color y el premio se ponen después, en Administración del negocio.")
            else:
                a, b = st.columns([3, 1])
                perfil = a.selectbox("Tipo de negocio", list(info["perfiles"]), format_func=info["perfiles"].get,
                                     key=f"perfil-{programa}")
                color = b.color_picker("Color", ui.AZUL, key="crear_color")
            slug = st.text_input("Final del enlace (opcional)", live=True, max_chars=40, key="crear_slug",
                                 placeholder=core.slugify(nombre) or "Se arma con el nombre")
            archivo = st.file_uploader("Logo del cliente (opcional)", type=["png", "jpg", "jpeg"], max_upload_size=2,
                                       key="crear_logo", help="PNG o JPG de hasta 2 MB.")
            escritos = elegir_pines(core.ROLES, "crear", "PIN de mostrador y administración") if "admin" in info else {}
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
        incompleto = not nombre.strip() or any(not v.strip() for v in escritos.values())
        extra = {"elegidos": escritos} if escritos else {}
        if st.button("Crear programa", type="primary", width="stretch", disabled=incompleto or repetido):
            if not sesion_al_dia():
                st.rerun(scope="app")
            try:
                destino = registro(programa)
                logo = core.preparar_logo(archivo.getvalue(), destino.tamano_logo) if archivo else None
                with st.spinner("Creando el programa…"):
                    final, claves = una_vez().hacer(
                        ficha("crear"), lambda: destino.crear(nombre, slug, perfil, color, **extra))
            except core.MasterError as error:
                st.error(str(error))
                return
            st.session_state.nuevo = {"nombre": nombre.strip(), "url": f"{info['url']}/?n={final}", "claves": claves,
                                      "admin": info.get("admin", ""), "logo": ""}
            if logo:
                try:
                    destino.guardar_logo(final, logo)
                    st.session_state.nuevo["logo"] = "si"
                except core.MasterError:
                    st.session_state.nuevo["logo"] = "no"
            terminar("crear")
            avisar(f"{nombre.strip()} creado")
            try:
                catalogo().marcar(f"{programa}/{final}", etapa)
            except core.MasterError:
                st.session_state.aviso = "Se creó, pero no se guardó si es prospecto. Márcalo en Clientes."
            olvidar_lecturas()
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
            if nuevo.get("logo") == "no":
                st.warning("El programa quedó creado, pero el logo no se guardó."
                           + (" Súbelo después en su Administración." if nuevo["admin"] else ""))
            if nuevo["admin"]:
                falta = "el color y el premio" if nuevo.get("logo") == "si" else "el color, el logo y el premio"
                st.info(f"Falta un paso: entra a Administración con su PIN y guarda el nombre, {falta}. "
                        f"[Abrir Administración]({nuevo['url']}{nuevo['admin']})")
            st.caption("El mensaje de WhatsApp lleva solo el enlace. El acceso lo envías tú aparte.")
        return
    ui.hero("Crear un programa", "Tres pasos: elige, escribe el nombre y entrégalo con su enlace y su clave.")
    if programas():
        formulario(cargar()["clientes"])
        for p in faltantes():
            with st.container(key=f"panel_falta_{core.PROGRAMAS[p]['secreto']}"):
                st.info(aviso_sin_conectar(p))
    else:
        st.warning("Configura `REPO_BASIC` o `REPO_STOCK` en Secrets.")


def tarjeta(n: dict) -> None:
    with st.container(key=f"card_{n['clave']}"):
        ui.negocio(n)
        ui.piezas([(core.nombre_pieza(p, n), p["url"], "programa" in p and not p["activo"]) for p in n["piezas"]])
        if st.button("Administrar", key=f"adm-{n['clave']}", icon=":material/tune:", type="primary", width="stretch"):
            st.session_state.pop("entregar", None)
            ventana_negocio(n)


def rejilla(negocios: list[dict]) -> None:
    for i in range(0, len(negocios), 3):
        for columna, n in zip(st.columns(3), negocios[i:i + 3], strict=False):
            with columna:
                tarjeta(n)


@st.fragment
def lista_clientes(negocios: list[dict]) -> None:
    """Buscar y filtrar solo redibuja esta parte."""
    grupos = {"Clientes": [n for n in negocios if n["estado"] == "Cliente"],
              "Prospectos y demos": [n for n in negocios if n["estado"] == "Prospecto"],
              "Suspendidos": [n for n in negocios if n["suspendido"]], "Todos": negocios}
    with st.container(key="panel_filtros"):
        a, b = st.columns([1, 1.4], vertical_alignment="center")
        # Con `key`, el filtro no se reinicia cuando cambian los números de cada grupo.
        texto = a.text_input("Buscar", placeholder="Buscar negocio", key="clientes_texto", icon=":material/search:", live=True,
                             label_visibility="collapsed")
        filtro = b.pills("Estado", list(grupos), default="Clientes" if grupos["Clientes"] else "Todos",
                         required=True, key="clientes_filtro", label_visibility="collapsed",
                         format_func=lambda g: f"{g} {len(grupos[g])}")
    visibles = core.buscar(grupos[filtro], texto)
    ui.seccion(filtro, len(visibles))
    if visibles:
        rejilla(visibles)
    else:
        st.info("Nada coincide con esa búsqueda.")


def pantalla_clientes() -> None:
    datos = cargar()
    negocios = core.agrupar(datos["clientes"], datos["enlaces"])
    ui.hero("Clientes", "Todo lo vendido a cada negocio: programas y páginas de pago. Toca uno para abrirlo o Administrar.")
    if not negocios:
        with st.container(key="panel_vacio"):
            ui.cabeza("Aún no has creado programas", "Crea el primero para un prospecto y aparecerá aquí con su enlace.")
            if st.button("Crear programa", icon=":material/add:", type="primary"):
                st.switch_page(P_CREAR)
        return
    lista_clientes(negocios)


@st.fragment
def elegir_y_cambiar(clientes: list[dict]) -> None:
    disponibles = programas()
    preferido = "SAVA Fidelización" if "SAVA Fidelización" in disponibles else disponibles[0]
    if st.session_state.get("pin_programa") not in disponibles:
        st.session_state.pin_programa = preferido
    izquierda, derecha = st.columns([1, 1.2], gap="medium")
    with izquierda, st.container(key="panel_elegir"):
        ui.paso(1, "Elige el negocio", False)
        programa = st.segmented_control("Programa", disponibles, required=True, width="stretch", key="pin_programa",
                                        format_func=lambda p: p.removeprefix("SAVA "))
        opciones = {id_de(c): c for c in clientes if c["programa"] == programa}
        if not opciones:
            ui.vacio(f"{programa} aún no tiene negocios. Crea el primero en Crear.")
            return
        if st.session_state.get("pin_negocio") not in opciones:
            st.session_state.pin_negocio = next(iter(opciones))
        elegido = st.radio("Negocio", list(opciones), key="pin_negocio", format_func=lambda i: opciones[i]["nombre"],
                           captions=[core.estado(c) for c in opciones.values()])
    with derecha, st.container(key="panel_cambiar"):
        c = opciones[elegido]
        ui.paso(2, f"Cambia el acceso de {c['nombre']}", False)
        panel_acceso(c)


def panel_clave_maestra() -> None:
    with st.container(key="panel_maestra"):
        ui.cabeza("Clave maestra de todos los programas",
                  "Escríbela y copia la línea cifrada en los Secrets de cada programa. Aquí no se guarda.")
        with st.form("maestra", border=False, clear_on_submit=True):
            clave = st.text_input("Clave maestra nueva", type="password", autocomplete="new-password")
            repetida = st.text_input("Repítela", type="password", autocomplete="new-password")
            enviado = st.form_submit_button("Preparar la línea", type="primary", width="stretch")
        if enviado:
            try:
                linea = core.linea_secreto(clave, repetida)
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.code(linea, language="toml", wrap_lines=True)
                st.caption("Pégala como primera línea de los Secrets. Si ya hay una línea MASTER_PASSWORD, reemplázala.")


def pantalla_pin() -> None:
    ui.hero("PIN y claves", "Cambia el acceso de cualquier negocio. El nuevo se muestra una sola vez.")
    if "SAVA Fidelización" in faltantes():
        with st.container(key="panel_falta_pin"):
            st.info(aviso_sin_conectar("SAVA Fidelización"))
    if programas():
        elegir_y_cambiar(sorted(cargar()["clientes"], key=lambda c: c["nombre"].lower()))
    panel_clave_maestra()


def pantalla_seguridad() -> None:
    clientes = cargar()["clientes"]
    ui.hero("Seguridad", "Revisión en vivo de las bases, los permisos y el acceso de cada negocio.")
    if not programas():
        return
    datos = _auditar()
    accesos = core.revisar_clientes(clientes)
    informe = datos["informe"]
    todas = [h for b in datos["bases"] for h in b["revisiones"]] + accesos
    niveles = [h["nivel"] for h in todas] + [p["estado"] for p in informe.get("programas", [])]
    with st.container(key="panel_veredicto"):
        a, b = st.columns([3, 1], vertical_alignment="center")
        with a:
            ui.veredicto(core.peor(niveles), sum(n != "ok" for n in niveles))
        if b.button("Revisar de nuevo", icon=":material/refresh:", width="stretch"):
            olvidar_lecturas()
            st.rerun()
    with st.container(key="panel_respaldo"):
        a, b = st.columns([3, 1], vertical_alignment="center")
        with a:
            ui.cabeza("Respaldo de las bases", "Descarga una copia y guárdala fuera de GitHub, por ejemplo cada semana.")
        if b.button("Descargar respaldo", icon=":material/cloud_download:", type="primary", width="stretch"):
            st.session_state.pop("respaldo", None)
            ventana_respaldo()
    with st.container(key="panel_accesos_seg"):
        ui.cabeza("PIN y claves de los negocios", "Aquí nunca se guardan a la vista: solo su versión cifrada.", len(clientes))
        if not accesos:
            ui.revisiones([core.hallazgo("ok", "Todos los negocios tienen su acceso protegido",
                                         "Cada PIN y cada clave está cifrado con el nivel actual.")])
        for i, h in enumerate(accesos):
            a, b = st.columns([3, 1], vertical_alignment="center")
            with a:
                ui.revisiones([h])
            if b.button("Corregir", key=f"seg-{i}", width="stretch"):
                ir_a_pin(h)
    for i, base in enumerate(datos["bases"]):
        with st.container(key=f"panel_base_{i}"):
            ui.cabeza(f"Base de {base['programa']}")
            ui.revisiones(base["revisiones"])
            if base["cambios"]:
                with st.expander("Últimos cambios de esta base", icon=":material/history:"):
                    ui.historial([(core.fecha_corta(x["fecha"]), x["texto"]) for x in base["cambios"]])
                    st.caption("Si ves un cambio que no hiciste tú, cambia el PIN de ese negocio y tu clave maestra.")
    if informe:
        with st.container(key="panel_informe"):
            ui.cabeza("Última auditoría de los programas", f"Hecha el {informe['fecha']}." if informe["fecha"] else "")
            ui.revisiones([core.hallazgo(p["estado"], p["programa"], " ".join(
                [p["resumen"], *(f"Falta: {x}" for x in p["pendientes"])])) for p in informe["programas"]])


@st.fragment
def lista_productos(todos: list[dict], enlaces: list[dict], negocios: list[str]) -> None:
    with st.container(key="panel_buscar"):
        a, b, c, d = st.columns([1.4, 2, .8, .8], vertical_alignment="center")
        texto = a.text_input("Buscar", placeholder="Buscar producto o negocio", key="enlaces_texto", icon=":material/search:", live=True,
                             label_visibility="collapsed")
        categoria = b.pills("Categoría", ["Todos", *core.CATEGORIAS], default="Todos", required=True, key="enlaces_categoria",
                            label_visibility="collapsed")
        if c.button("Agregar", icon=":material/add_link:", type="primary", width="stretch"):
            ventana_agregar(negocios)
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
    ui.hero("Enlaces de SAVA", "Todo lo que SAVA tiene publicado. Toca una tarjeta para abrirla.")
    lista_productos(core.productos(datos["clientes"], datos["enlaces"]), datos["enlaces"],
                    [n["nombre"] for n in core.agrupar(datos["clientes"], datos["enlaces"])])


COOKIE = "sava_master_sesion"
# Streamlit Cloud quita las cookies antes de que lleguen al servidor: se leen dentro del navegador.
LECTOR = st.components.v2.component("sava_master_lector", js="""
export default function ({ data, setStateValue }) {
  const inicio = data.nombre + "=";
  const hallada = document.cookie.split(";").map((c) => c.trim()).find((c) => c.startsWith(inicio));
  setStateValue("respuesta", { ficha: hallada ? hallada.slice(inicio.length) : "" });
}
""")


def abrir_sesion(maestra: str) -> None:
    st.session_state.dentro = st.session_state.revisado = True
    st.session_state.ultimo = time.time()
    st.session_state.ficha_sesion = st.session_state.escribir_cookie = sesiones().abrir(maestra, time.time())


def recuperar_sesion() -> None:
    """Tras recargar la página: sigue dentro si la sesión de este navegador aún está abierta."""
    st.session_state.setdefault("dentro", False)
    if st.session_state.dentro or st.session_state.get("revisado"):
        return
    guardada = st.context.cookies.get(COOKIE)
    if not isinstance(guardada, str):
        guardada = ficha_del_navegador()
    if guardada is None:
        return  # el navegador aún no responde: se intenta en la siguiente vuelta
    st.session_state.revisado = True
    st.session_state.dentro = sesiones().usar(guardada, secreto("MASTER_PASSWORD"), time.time())
    if st.session_state.dentro:
        st.session_state.ultimo, st.session_state.ficha_sesion = time.time(), guardada


def ficha_del_navegador() -> str | None:
    """Lo que respondió el lector: la ficha, "" si no hay, None si aún no responde."""
    respuesta = (st.session_state.get("lector") or {}).get("respuesta")
    if respuesta is None:
        return None
    ficha = respuesta.get("ficha")
    return ficha if isinstance(ficha, str) else ""


def cerrar_sesion(**dejar) -> None:
    sesiones().cerrar(st.session_state.get("ficha_sesion"))
    st.session_state.clear()
    st.session_state.update(dentro=False, revisado=True, escribir_cookie="", **dejar)


def galleta() -> None:
    """Escribe o borra la ficha del navegador. El contenedor existe siempre: si apareciera y desapareciera,
    movería lo de abajo y la página se redibujaría desde cero."""
    with st.container(key="galleta"):
        if not st.session_state.dentro and not st.session_state.get("revisado"):
            LECTOR(key="lector", data={"nombre": COOKIE}, on_respuesta_change=lambda: None)
        ficha_nueva = st.session_state.pop("escribir_cookie", None)
        if ficha_nueva is not None:
            st.html(f"<script>document.cookie = '{COOKIE}={ficha_nueva}; path=/; SameSite=Lax"
                    f"{'' if ficha_nueva else '; max-age=0'}' + (location.protocol === 'https:' ? '; Secure' : '');"
                    "</script>", unsafe_allow_javascript=True)


def salir() -> None:
    cerrar_sesion()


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
                abrir_sesion(maestra)
                st.rerun()
            minutos = candado().minutos_bloqueado()
            st.error(f"Demasiados intentos. Espera {minutos} min." if minutos else "Clave incorrecta.")
    ui.pie()


def menu(actual) -> None:
    """Las seis pantallas, siempre a la vista. El de la pantalla abierta se resalta."""
    with st.container(key="menu"):
        for p in MENU:
            nombre = p.url_path or "inicio"
            with st.container(key=f"{'iron' if p.url_path == actual.url_path else 'ir'}_{nombre}"):
                st.page_link(p, width="stretch")


P_INICIO = st.Page(inicio, title="Inicio", icon=":material/home:", default=True)
P_CREAR = st.Page(crear, title="Crear", icon=":material/add_circle:", url_path="crear")
P_CLIENTES = st.Page(pantalla_clientes, title="Clientes", icon=":material/storefront:", url_path="clientes")
P_PIN = st.Page(pantalla_pin, title="PIN y claves", icon=":material/pin:", url_path="pin")
P_SEGURIDAD = st.Page(pantalla_seguridad, title="Seguridad", icon=":material/shield:", url_path="seguridad")
P_ENLACES = st.Page(pantalla_productos, title="Enlaces", icon=":material/link:", url_path="productos")
MENU = [P_INICIO, P_CREAR, P_CLIENTES, P_PIN, P_SEGURIDAD, P_ENLACES]

ui.estilos()
recuperar_sesion()
dentro = st.session_state.dentro
if dentro and not core.sesion_vigente(st.session_state.get("ultimo"), time.time()):
    cerrar_sesion(expiro=True)
    dentro = False
pagina = st.navigation(MENU, position="hidden")
galleta()
if dentro:
    st.session_state.ultimo = time.time()
    sesiones().usar(st.session_state.get("ficha_sesion"), secreto("MASTER_PASSWORD"), time.time())
    if st.session_state.get("pantalla") != pagina.url_path:  # un PIN recién creado no queda a la vista al salir
        st.session_state.pop("entregar", None)
        st.session_state.pop("respaldo", None)
        st.session_state.pantalla = pagina.url_path
    if aviso := st.session_state.pop("aviso", None):
        st.toast(aviso, icon=":material/check_circle:")
    with st.container(key="marca", horizontal=True, vertical_alignment="center", wrap=False):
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
