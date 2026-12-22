"""Piezas visuales de SAVA Master: diseño claro con la marca de SAVA. Todo texto que entra se escapa.

Las listas largas se pintan como un solo bloque HTML (no un widget por tarjeta) para que abran al instante.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from core import texto_sobre

ASSETS = Path(__file__).parent / "assets"
LOGO, ICONO = str(ASSETS / "logo_oscuro.png"), str(ASSETS / "icono.png")
AZUL = "#1D4ED8"
LEMA = "SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer"
_ETIQUETAS = {"Cliente": "ok", "Prospecto": "azul", "Suspendido": "alerta"}

CSS = """
<style>
:root {--tinta:#0D1117; --gris:#566072; --linea:#DDE3EC; --suave:#E9EDF5; --azul:#1D4ED8;
  --sombra:0 1px 2px rgba(13,17,23,.05), 0 6px 18px rgba(13,17,23,.05);}
[data-testid="stHeader"] {background:#FFFFFF; border-bottom:1px solid var(--linea);}
.block-container {max-width:1120px; padding-top:5.6rem; padding-bottom:4rem;}
.block-container h1 {font:700 1.8rem/1.2 Poppins,sans-serif; letter-spacing:-.02em; padding:0; margin:0;}
.block-container h3 {font-size:1.1rem; padding:.2rem 0;}
.sub {color:var(--gris); margin:4px 0 0;}

/* Paneles y tarjetas con controles */
[class*="st-key-panel_"], [class*="st-key-card_"] {background:#FFFFFF; border:1px solid var(--linea);
  border-radius:16px; box-shadow:var(--sombra);}
[class*="st-key-panel_"] {padding:22px 24px;}
.st-key-panel_entrada {margin-top:7vh; padding:32px;}
[class*="st-key-card_"] {padding:16px; transition:border-color .15s;}
[class*="st-key-card_"]:hover {border-color:#A9B8D6;}

/* Cifras */
.cifras {display:grid; grid-template-columns:repeat(4,1fr); background:#FFFFFF; border:1px solid var(--linea);
  border-radius:16px; box-shadow:var(--sombra); overflow:hidden;}
.cifras div {padding:18px 22px; border-left:1px solid var(--linea);}
.cifras div:first-child {border-left:0;}
.cifras strong {display:block; font:700 2rem/1.1 Poppins,sans-serif; font-variant-numeric:tabular-nums;}
.cifras span {color:var(--gris); font-size:.86rem;}

/* Enlaces: toda la tarjeta abre */
.rejilla {display:grid; grid-template-columns:repeat(auto-fill,minmax(270px,1fr)); gap:12px; margin-bottom:10px;}
.rejilla a {display:flex; gap:12px; align-items:center; padding:14px 16px; background:#FFFFFF; min-width:0;
  border:1px solid var(--linea); border-radius:14px; color:var(--tinta) !important; text-decoration:none !important;
  transition:border-color .15s, box-shadow .15s;}
.rejilla a:hover, .rejilla a:focus-visible {border-color:var(--azul); box-shadow:var(--sombra); outline:0;}
.rejilla a:hover .ir, .rejilla a:focus-visible .ir {color:var(--azul);}
.ir {margin-left:auto; color:#8A94A6; font-size:1.1rem;}
.cuerpo {min-width:0;}
.nom {display:block; font-weight:600; line-height:1.3; overflow-wrap:anywhere;}
.det {display:block; color:var(--gris); font-size:.84rem; line-height:1.35; overflow-wrap:anywhere;}
.sigla {flex:none; width:40px; height:40px; border-radius:11px; display:grid; place-items:center;
  font:600 .92rem Poppins,sans-serif;}
.seccion {display:flex; align-items:baseline; gap:8px; margin:8px 0 -4px; font:600 1.05rem Poppins,sans-serif;}
.seccion small {color:var(--gris); font:500 .85rem Inter,sans-serif;}

/* Clientes */
.ficha {display:flex; gap:12px; align-items:center; min-height:44px;}
.pie {display:flex; justify-content:space-between; align-items:center; gap:8px; margin-top:12px;}
.pie .det {white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.chip {flex:none; font-size:.75rem; font-weight:600; padding:3px 10px; border-radius:99px;}
.chip.ok {background:#DCFCE7; color:#166534;}
.chip.azul {background:var(--suave); color:var(--azul);}
.chip.alerta {background:#FEF3C7; color:#92400E;}

/* Vista previa: la portada del programa en pequeño */
.previa {display:grid; grid-template-columns:1.15fr 1fr; border:1px solid var(--linea); border-radius:14px;
  overflow:hidden; min-height:230px;}
.previa .marca {background:var(--c); color:var(--t); padding:20px; display:flex; flex-direction:column;
  justify-content:center; transition:background .2s;}
.previa .marca b {font:700 1.2rem/1.2 Poppins,sans-serif; overflow-wrap:anywhere;}
.previa .marca span {font-size:.84rem; margin-top:6px;}
.previa .entrada {padding:20px 16px; display:flex; flex-direction:column; justify-content:center; gap:9px;
  font-size:.8rem; background:#FFFFFF;}
.previa .campo {height:32px; border:1px solid var(--linea); border-radius:8px;}
.previa .boton {background:var(--c); color:var(--t); border-radius:8px; padding:8px; text-align:center; font-weight:600;}
.direccion {margin:12px 0 4px; padding:10px 12px; background:var(--suave); border-radius:10px; font-size:.86rem;
  overflow-wrap:anywhere;}

/* En el celular el menú va fijo bajo el logo; abajo lo taparía la insignia de Streamlit */
.st-key-barra {display:none;}
@media (max-width:768px) {
  [data-testid="stSidebar"], [data-testid="stExpandSidebarButton"] {display:none !important;}
  .st-key-barra {display:flex; position:fixed; left:0; right:0; top:3.75rem; z-index:999; width:100% !important;
    background:#FFFFFF; border-bottom:1px solid var(--linea); padding:4px 8px;
    flex-wrap:nowrap; gap:2px;}
  .st-key-barra > div {flex:1 1 0; min-width:0; width:auto !important;}
  .st-key-barra a {flex-direction:column; align-items:center; gap:1px; padding:6px 2px; width:100%;}
  .st-key-barra a p {font-size:.72rem; font-weight:600;}
}
@media (max-width:768px) {
  .block-container {padding-top:8.6rem;}
  .stApp:not(:has(.st-key-barra)) .block-container {padding-top:4.8rem;}
}
@media (max-width:640px) {
  .block-container h1 {font-size:1.5rem;}
  .cifras {grid-template-columns:1fr 1fr;}
  .cifras div {padding:14px 16px;}
  .cifras div:nth-child(odd) {border-left:0;}
  .cifras div:nth-child(n+3) {border-top:1px solid var(--linea);}
  [class*="st-key-panel_"] {padding:16px;}
}
@media (prefers-reduced-motion:reduce) {* {transition:none !important;}}
</style>
"""


def _html(texto: str) -> None:
    st.html(texto)


def estilos() -> None:
    _html(CSS)


def titulo(texto: str, detalle: str = "") -> None:
    _html(f'<h1>{escape(texto)}</h1><p class="sub">{escape(detalle)}</p>')


def cifras(datos: list[tuple[str, int]]) -> None:
    _html('<div class="cifras">' + "".join(
        f"<div><strong>{int(valor)}</strong><span>{escape(nombre)}</span></div>" for nombre, valor in datos) + "</div>")


def _sigla(nombre: str, color: str = "") -> str:
    palabras = [p for p in nombre.split() if p[0].isalnum() and p.upper() != "SAVA" and len(p) > 2] or [nombre or "S"]
    letras = "".join(p[0] for p in palabras[:2]).upper()
    fondo, tinta = (color, texto_sobre(color)) if color else ("#E9EDF5", AZUL)
    return f'<span class="sigla" style="background:{escape(fondo)};color:{tinta}">{escape(letras)}</span>'


def enlaces(lista: list[dict]) -> None:
    _html('<div class="rejilla">' + "".join(
        f'<a href="{escape(e["url"])}" target="_blank" rel="noopener">{_sigla(e["nombre"])}<span class="cuerpo">'
        f'<span class="nom">{escape(e["nombre"])}</span><span class="det">{escape(e.get("detalle", ""))}</span></span>'
        '<span class="ir" aria-hidden="true">↗</span></a>' for e in lista) + "</div>")


def seccion(nombre: str, cantidad: int) -> None:
    _html(f'<div class="seccion">{escape(nombre)} <small>{int(cantidad)}</small></div>')


def ficha(cliente: dict, estado: str) -> None:
    _html(f'<div class="ficha">{_sigla(cliente["nombre"], cliente["color"] or AZUL)}<span class="cuerpo">'
          f'<span class="nom">{escape(cliente["nombre"])}</span>'
          f'<span class="det">{escape(cliente["programa"])} · {escape(cliente["tipo"])}</span></span></div>'
          f'<div class="pie"><span class="det">?n={escape(cliente["slug"])}</span>'
          f'<span class="chip {_ETIQUETAS[estado]}">{escape(estado)}</span></div>')


def vista_previa(nombre: str, tipo: str, color: str, url: str) -> None:
    _html(f'<div class="previa" style="--c:{escape(color)};--t:{texto_sobre(color)}"><div class="marca">'
          f'<b>{escape(nombre or "Nombre del negocio")}</b><span>{escape(tipo)}</span></div>'
          '<div class="entrada"><b>Ingresar</b><span>Clave</span><div class="campo"></div>'
          f'<div class="boton">Entrar</div></div></div><div class="direccion">{escape(url)}</div>')
