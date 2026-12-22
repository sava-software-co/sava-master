"""Piezas visuales de SAVA Master con la marca de SAVA. Todo texto que entra se escapa."""

from __future__ import annotations

import html
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).parent / "assets"
LOGO, ICONO = str(ASSETS / "logo_blanco.png"), str(ASSETS / "icono.png")
AZUL, VERDE, GRIS, AMBAR = "#1D4ED8", "#22C55E", "#8B949E", "#F5B942"
CLARO = "#CBD5E1"  # texto de etiquetas: el azul de marca no se lee sobre grafito

CSS = """
<style>
[data-testid="stHeader"] {background: transparent;}
.block-container {max-width: 1080px; padding-top: 2.2rem; padding-bottom: 4rem;}
.hero {padding: 26px 28px; border-radius: 18px; margin: 4px 0 18px;
  background: radial-gradient(620px 300px at 100% 0, rgba(29,78,216,.62), transparent 70%),
    linear-gradient(160deg, #0D1117, #1E232B); border: 1px solid #2D3441;}
.hero h1 {margin: 0; padding: 0; font-size: 1.9rem;}
.hero p {margin: 6px 0 0; color: #B9C2CF;}
.hero b {color: #22C55E;}
.cifra {background: #1E232B; border: 1px solid #2D3441; border-top: 3px solid var(--c);
  border-radius: 14px; padding: 14px 16px; margin-bottom: 8px;}
.cifra strong {display: block; font: 700 2rem Poppins, sans-serif; line-height: 1.15;}
.cifra span {color: #8B949E; font-size: .86rem;}
[class*="st-key-card_"] {background: #1E232B; transition: border-color .15s, transform .15s;}
[class*="st-key-card_"]:hover {border-color: #1D4ED8; transform: translateY(-2px);}
[data-testid="stButtonGroup"] button[aria-checked="true"] {background: #1D4ED8 !important; border-color: #1D4ED8 !important;}
[data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #FFFFFF !important; font-weight: 600;}
.tit {font: 600 1.02rem Poppins, sans-serif; margin: 0;}
.det {color: #8B949E; font-size: .84rem; margin: 2px 0 6px; min-height: 2.5em; overflow-wrap: anywhere;}
.chip {display: inline-block; font-size: .72rem; font-weight: 600; padding: 2px 10px; border-radius: 99px;
  border: 1px solid var(--c); color: var(--c); margin: 0 6px 8px 0;}
.punto {display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: var(--c); margin-right: 8px;}
.vista {border-radius: 16px; overflow: hidden; border: 1px solid #2D3441; background: #1E232B;}
.vista div:first-child {background: var(--c); height: 64px;}
.vista div:last-child {padding: 14px 18px;}
</style>
"""


def estilos() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def _html(texto: str) -> None:
    st.markdown(texto, unsafe_allow_html=True)


def chip(texto: str, color: str) -> str:
    return f'<span class="chip" style="--c:{color}">{html.escape(texto)}</span>'


def hero(titulo: str, detalle: str) -> None:
    _html(f'<div class="hero"><h1>{html.escape(titulo)}</h1><p>{detalle}</p></div>')


def cifras(datos: list[tuple[str, int, str]]) -> None:
    for columna, (nombre, valor, color) in zip(st.columns(len(datos)), datos, strict=True):
        with columna:
            _html(f'<div class="cifra" style="--c:{color}"><strong>{int(valor)}</strong>'
                  f"<span>{html.escape(nombre)}</span></div>")


def ficha(titulo: str, detalle: str, chips: str = "", color: str = "") -> None:
    punto = f'<span class="punto" style="--c:{html.escape(color)}"></span>' if color else ""
    _html(f'{chips}<p class="tit">{punto}{html.escape(titulo)}</p><p class="det">{html.escape(detalle) or "&nbsp;"}</p>')


def vista_previa(nombre: str, color: str, url: str) -> None:
    _html(f'<div class="vista" style="--c:{html.escape(color)}"><div></div><div>'
          f'<p class="tit">{html.escape(nombre or "Nombre del negocio")}</p>'
          f'<p class="det">{html.escape(url)}</p></div></div>')
