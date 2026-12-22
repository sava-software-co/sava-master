"""SAVA Master · panel privado de SAVA para crear y administrar clientes. La lógica está en core.py."""

from __future__ import annotations

import html

import streamlit as st

import core

st.set_page_config(page_title="SAVA Master", page_icon="🔐", layout="centered")


def secreto(nombre: str, defecto: str = "") -> str:
    try:
        return str(st.secrets.get(nombre, defecto))
    except FileNotFoundError:
        return defecto


@st.cache_resource
def candado() -> core.Candado:
    return core.Candado()


def entrar() -> None:
    st.title("SAVA Master")
    st.caption("Solo para el equipo de SAVA.")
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


def panel() -> None:
    st.title("SAVA Master")
    programa = st.segmented_control("Programa", list(core.PROGRAMAS), default=next(iter(core.PROGRAMAS)))
    info = core.PROGRAMAS[programa or next(iter(core.PROGRAMAS))]
    registro = core.Registro(secreto(info["secreto"]), secreto("GITHUB_TOKEN"), secreto("GITHUB_BRANCH", "main"))
    clientes = registro.listar()

    if nueva := st.session_state.pop("nueva", None):
        st.success("Guarde estos datos ahora: la clave no se vuelve a mostrar.")
        st.code(f"Enlace: {nueva[0]}\nClave: {nueva[1]}", language=None)

    with st.expander("➕ Nuevo cliente", expanded=not clientes):
        if len(clientes) >= core.MAX_RECOMENDADO:
            st.warning(f"Esta base ya tiene {len(clientes)} clientes; se recomiendan hasta {core.MAX_RECOMENDADO}.")
        with st.form("nuevo", clear_on_submit=True):
            nombre = st.text_input("Nombre del negocio")
            slug = st.text_input("Enlace (opcional)", placeholder="se arma con el nombre")
            perfil = st.selectbox("Tipo", list(info["perfiles"]), format_func=info["perfiles"].get)
            propio = st.checkbox("Usar color del cliente")
            color = st.color_picker("Color de marca", "#2563EB")
            if st.form_submit_button("Crear cliente", type="primary", width="stretch"):
                slug, clave = registro.crear(nombre, slug, perfil, color if propio else "")
                st.session_state.nueva = (f"{info['url']}/?n={slug}", clave)
                st.rerun()

    st.subheader(f"Clientes ({len(clientes)})")
    for n in clientes:
        with st.container(border=True):
            estado = "🟢 Activo" if n.get("activo", True) else "⏸️ Suspendido"
            st.markdown(f"**{html.escape(n['nombre'])}** · {estado}")
            url = f"{info['url']}/?n={n['slug']}"
            st.caption(url)
            a, b, c = st.columns(3)
            a.link_button("Abrir", url, width="stretch")
            activo = n.get("activo", True)
            if b.button("Suspender" if activo else "Reactivar", key=f"a-{n['slug']}", width="stretch"):
                registro.activar(n["slug"], not activo)
                st.rerun()
            with c.popover("Nueva clave", width="stretch"):
                st.write("La clave anterior deja de servir.")
                if st.button("Confirmar", key=f"k-{n['slug']}"):
                    st.session_state.nueva = (url, registro.nueva_clave(n["slug"]))
                    st.rerun()


if st.session_state.get("dentro"):
    try:
        panel()
    except core.MasterError as error:
        st.error(str(error))
    if st.button("Salir"):
        st.session_state.clear()
        st.rerun()
else:
    entrar()
