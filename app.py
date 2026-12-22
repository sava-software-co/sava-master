"""SAVA Master · panel de dirección de SAVA. La lógica está en core.py y el diseño en ui.py."""

from __future__ import annotations

from urllib.parse import quote

import streamlit as st

import core
import ui

st.set_page_config(page_title="SAVA Master", page_icon=ui.ICONO, layout="wide")
ui.estilos()

SECCIONES = ["Inicio", "Crear", "Clientes", "Productos"]


def secreto(nombre: str, defecto: str = "") -> str:
    try:
        return str(st.secrets.get(nombre, defecto))
    except FileNotFoundError:
        return defecto


@st.cache_resource
def candado() -> core.Candado:
    return core.Candado()


def registro(programa: str) -> core.Registro:
    return core.Registro(secreto(core.PROGRAMAS[programa]["secreto"]), secreto("GITHUB_TOKEN"),
                         secreto("GITHUB_BRANCH", "main"))


def catalogo() -> core.Catalogo:
    repo = secreto("REPO_MASTER") or secreto("REPO_BASIC")
    return core.Catalogo(repo, secreto("GITHUB_TOKEN"), secreto("GITHUB_BRANCH", "main"))


def ir(seccion: str) -> None:
    st.session_state.seccion = seccion


def aviso(texto: str) -> None:
    st.session_state.aviso = texto


def cuadricula(elementos: list, pintar, columnas: int = 3) -> None:
    for inicio in range(0, len(elementos), columnas):
        for columna, elemento in zip(st.columns(columnas), elementos[inicio:inicio + columnas], strict=False):
            with columna:
                pintar(elemento)


def entrar() -> None:
    _, centro, _ = st.columns([1, 1.3, 1])
    with centro:
        st.image(ui.LOGO, width=190)
        ui.hero("SAVA Master", "Panel de dirección. <b>Tu negocio, bajo control.</b>")
        maestra = secreto("MASTER_PASSWORD")
        if len(maestra) < core.CLAVE_MIN:
            st.error(f"Agregue `MASTER_PASSWORD` en Secrets ({core.CLAVE_MIN} caracteres o más).")
            return
        with st.form("entrar"):
            clave = st.text_input("Clave maestra", type="password")
            if st.form_submit_button("Entrar", type="primary", width="stretch"):
                if candado().probar(clave, maestra):
                    st.session_state.dentro = True
                    st.rerun()
                minutos = candado().minutos_bloqueado()
                st.error(f"Demasiados intentos. Espere {minutos} min." if minutos else "Clave incorrecta.")


def cargar() -> tuple[list[dict], dict]:
    """Clientes de todos los programas configurados y el catálogo privado."""
    datos = catalogo().leer()[0]
    etapas = datos.get("etapas", {})
    clientes = []
    for programa, info in core.PROGRAMAS.items():
        if not secreto(info["secreto"]):
            continue
        for n in registro(programa).listar():
            clientes.append({**n, "programa": programa, "url": f"{info['url']}/?n={n['slug']}",
                             "activo": n.get("activo", True),
                             "etapa": etapas.get(f"{programa}/{n['slug']}", "cliente")})
    return sorted(clientes, key=lambda c: c["nombre"].lower()), datos


def inicio(clientes: list[dict], datos: dict) -> None:
    enlaces = datos.get("enlaces", [])
    ui.hero("Panel del CEO", "Todo lo que SAVA tiene en línea, en un solo lugar. <b>Tu negocio, bajo control.</b>")
    activos = [c for c in clientes if c["activo"]]
    ui.cifras([
        ("programas de clientes", sum(c["etapa"] == "cliente" for c in activos), ui.VERDE),
        ("demos para prospectos", sum(c["etapa"] == "prospecto" for c in activos), ui.AZUL),
        ("suspendidos", len(clientes) - len(activos), ui.AMBAR),
        ("enlaces en línea", len(enlaces) + len(clientes), ui.GRIS),
    ])
    a, b, c = st.columns(3)
    a.button("➕ Crear programa", type="primary", width="stretch", on_click=ir, args=("Crear",))
    b.button("👥 Ver clientes", width="stretch", on_click=ir, args=("Clientes",))
    c.button("🌐 Ver productos", width="stretch", on_click=ir, args=("Productos",))
    st.subheader("Accesos rápidos")
    cuadricula([e for e in enlaces if e["categoria"] == "SAVA"], tarjeta_enlace)


def crear() -> None:
    st.subheader("Crear un programa")
    programas = [p for p, i in core.PROGRAMAS.items() if secreto(i["secreto"])]
    if not programas:
        st.warning("Configure `REPO_BASIC` o `REPO_STOCK` en Secrets.")
        return
    if nuevo := st.session_state.get("nuevo"):
        st.success(f"Listo: «{nuevo['nombre']}» ya está creado. Guarde la clave ahora, no se vuelve a mostrar.")
        st.code(f"Enlace: {nuevo['url']}\nClave: {nuevo['clave']}", language=None)
        a, b, c = st.columns(3)
        a.link_button("Abrir programa", nuevo["url"], type="primary", width="stretch")
        texto = f"Hola, este es el programa de {nuevo['nombre']}, hecho por SAVA: {nuevo['url']}"
        b.link_button("Enviar enlace por WhatsApp", f"https://wa.me/?text={quote(texto)}", width="stretch")
        c.button("Crear otro", width="stretch", on_click=st.session_state.pop, args=("nuevo",))
        return

    izquierda, derecha = st.columns([1.4, 1], gap="large")
    with izquierda:
        programa = st.segmented_control("Programa", programas, default=programas[0]) or programas[0]
        info = core.PROGRAMAS[programa]
        nombre = st.text_input("Nombre del negocio", max_chars=60)
        a, b = st.columns([2, 1])
        slug = a.text_input("Enlace (opcional)", placeholder=core.slugify(nombre) or "se arma con el nombre")
        color = b.color_picker("Color de marca", ui.AZUL)
        perfil = st.selectbox("Tipo de negocio", list(info["perfiles"]), format_func=info["perfiles"].get,
                              key=f"perfil-{programa}")
        etapa = st.segmented_control("¿Para quién es?", core.ETAPAS, default="prospecto",
                                     format_func={"prospecto": "Prospecto (demo)", "cliente": "Cliente"}.get)
    with derecha:
        st.caption("Vista previa")
        ui.vista_previa(nombre, color, f"{info['url']}/?n={slug or core.slugify(nombre) or '…'}")
        st.write("")
        if st.button("Crear programa", type="primary", width="stretch", disabled=not nombre.strip()):
            final, clave = registro(programa).crear(nombre, slug, perfil, color)
            st.session_state.nuevo = {"nombre": nombre.strip(), "url": f"{info['url']}/?n={final}", "clave": clave}
            try:
                catalogo().marcar(f"{programa}/{final}", etapa or "prospecto")
            except core.MasterError:
                aviso("El programa se creó, pero no se guardó si es prospecto. Márquelo en Clientes.")
            st.rerun()


def tarjeta_cliente(c: dict) -> None:
    clave = f"{core.PROGRAMAS[c['programa']]['secreto']}-{c['slug']}"
    with st.container(border=True, key=f"card_{clave}"):
        chips = ui.chip(c["programa"], ui.CLARO)
        if not c["activo"]:
            chips += ui.chip("Suspendido", ui.AMBAR)
        elif c["etapa"] == "prospecto":
            chips += ui.chip("Prospecto", ui.GRIS)
        else:
            chips += ui.chip("Cliente", ui.VERDE)
        ui.ficha(c["nombre"], c["url"].removeprefix("https://"), chips, c.get("color") or ui.AZUL)
        a, b = st.columns([2, 1])
        a.link_button("Abrir", c["url"], type="primary", width="stretch")
        with b.popover("⋯", width="stretch"):
            if st.button("Suspender" if c["activo"] else "Reactivar", key=f"a-{clave}", width="stretch"):
                registro(c["programa"]).activar(c["slug"], not c["activo"])
                st.rerun()
            otra = "cliente" if c["etapa"] == "prospecto" else "prospecto"
            if st.button(f"Marcar como {otra}", key=f"e-{clave}", width="stretch"):
                catalogo().marcar(f"{c['programa']}/{c['slug']}", otra)
                st.rerun()
            st.caption("La clave nueva reemplaza a la anterior.")
            if st.button("Generar clave nueva", key=f"k-{clave}", width="stretch"):
                st.session_state.clave_nueva = (c["url"], registro(c["programa"]).nueva_clave(c["slug"]))
                st.rerun()


def pantalla_clientes(clientes: list[dict]) -> None:
    st.subheader(f"Clientes y prospectos ({len(clientes)})")
    if nueva := st.session_state.pop("clave_nueva", None):
        st.success("Guarde esta clave ahora: no se vuelve a mostrar.")
        st.code(f"Enlace: {nueva[0]}\nClave: {nueva[1]}", language=None)
    buscar = st.text_input("Buscar", placeholder="Buscar por nombre", label_visibility="collapsed")
    filtro = st.pills("Filtro", ["Todos", "Clientes", "Prospectos", "Suspendidos"], default="Todos",
                      label_visibility="collapsed") or "Todos"
    pasa = {"Todos": lambda c: True, "Clientes": lambda c: c["activo"] and c["etapa"] == "cliente",
            "Prospectos": lambda c: c["activo"] and c["etapa"] == "prospecto",
            "Suspendidos": lambda c: not c["activo"]}[filtro]
    visibles = [c for c in clientes if pasa(c) and buscar.lower() in c["nombre"].lower()]
    if not visibles:
        st.info("No hay programas en esta vista. Créelos en «Crear».")
    cuadricula(visibles, tarjeta_cliente)


def tarjeta_enlace(e: dict, editable: bool = False) -> None:
    with st.container(border=True, key=f"card_e{abs(hash(e['url']))}"):
        ui.ficha(e["nombre"], e.get("detalle", ""), ui.chip(e["categoria"], ui.VERDE))
        if not editable:
            st.link_button("Abrir", e["url"], width="stretch")
            return
        a, b = st.columns([2, 1])
        a.link_button("Abrir", e["url"], type="primary", width="stretch")
        with b.popover("⋯", width="stretch"):
            st.code(e["url"], language=None, wrap_lines=True)
            if st.button("Quitar de la lista", key=f"q-{e['url']}", width="stretch"):
                catalogo().quitar(e["url"])
                st.rerun()


def productos(datos: dict) -> None:
    enlaces = datos.get("enlaces", [])
    st.subheader(f"Productos en línea ({len(enlaces)})")
    buscar = st.text_input("Buscar", placeholder="Buscar producto o negocio", label_visibility="collapsed")
    opciones = ["Todos", *core.CATEGORIAS]
    categoria = st.pills("Categoría", opciones, default="Todos", label_visibility="collapsed") or "Todos"
    with st.expander("➕ Agregar un enlace"), st.form("enlace"):
        nombre = st.text_input("Nombre")
        tipo = st.selectbox("Categoría", core.CATEGORIAS, index=1)
        url = st.text_input("Enlace", placeholder="https://…")
        detalle = st.text_input("Para quién o qué hace")
        if st.form_submit_button("Guardar enlace", type="primary"):
            catalogo().agregar(nombre, tipo, url, detalle)
            st.rerun()
    visibles = [e for e in enlaces if (categoria == "Todos" or e["categoria"] == categoria)
                and buscar.lower() in f"{e['nombre']} {e.get('detalle', '')}".lower()]
    cuadricula(visibles, lambda e: tarjeta_enlace(e, editable=True))


def panel() -> None:
    a, b = st.columns([5, 1], vertical_alignment="center")
    a.image(ui.LOGO, width=150)
    if b.button("Salir", width="stretch"):
        st.session_state.clear()
        st.rerun()
    st.session_state.setdefault("seccion", "Inicio")
    st.segmented_control("Sección", SECCIONES, key="seccion", label_visibility="collapsed", width="stretch")
    seccion = st.session_state.seccion or "Inicio"
    if texto := st.session_state.pop("aviso", None):
        st.warning(texto)
    try:
        if seccion == "Crear":
            crear()
            return
        clientes, datos = cargar()
        if seccion == "Clientes":
            pantalla_clientes(clientes)
        elif seccion == "Productos":
            productos(datos)
        else:
            inicio(clientes, datos)
    except core.MasterError as error:
        st.error(str(error))


if st.session_state.get("dentro"):
    panel()
else:
    entrar()
