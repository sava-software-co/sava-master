"""Piezas visuales de SAVA Master, con la misma estructura de la página de pagos de SAVA.

Fondo grafito con el brillo azul, logo en blanco con su resplandor, accesos rápidos en tarjetas y el
contenido en tarjetas blancas con la franja azul arriba. Todo texto que entra se escapa.
Las listas largas se pintan como un solo bloque HTML (no un widget por tarjeta) para que abran al instante.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

from core import texto_sobre

ASSETS = Path(__file__).parent / "assets"
ICONO = str(ASSETS / "icono.png")
# Logo en blanco para el fondo oscuro. Se sirve desde static/ (server.enableStaticServing), así la página
# no carga la imagen otra vez en cada clic. La dirección es relativa: sirve en Streamlit Cloud y en local.
LOGO_CLARO = "app/static/logo_claro.png"
AZUL = "#1D4ED8"
LEMA = "En SAVA llevamos la tecnología a tu negocio para hacerlo crecer"
_ETIQUETAS = {"Cliente": "ok", "Prospecto": "azul", "Suspendido": "alerta"}

CSS = """
<style>
:root {--tinta:#0F172A; --gris:#475569; --linea:#E2E8F0; --suave:#F8FAFC; --azul:#1D4ED8; --grafito:#0D1117;
  --grafito2:#1E232B; --ok:#22C55E; --okd:#15803D; --ease:cubic-bezier(.2,.7,.2,1);
  --sombra:0 30px 70px rgba(0,0,0,.38), 0 0 0 1px rgba(29,78,216,.22);}

/* Sin la barra de Streamlit: ni GitHub, ni lápiz, ni compartir, ni estrella, ni menú */
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stToolbarActions"],
[data-testid="stToolbarActionButton"], [data-testid="stAppDeployButton"], .stAppDeployButton,
[data-testid="stMainMenu"], #MainMenu, [data-testid="stStatusWidget"], [data-testid="stDecoration"],
[data-testid="stSidebar"], [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stHeaderLogo"] {display:none !important;}

/* Fondo de la página de pagos */
html, body {background:#1E232B;}
.stApp {background:radial-gradient(900px 520px at 85% -5%, rgba(29,78,216,.42), transparent 60%),
  linear-gradient(170deg, #0D1117, #1E232B 60%) fixed; color:var(--tinta);}
.stApp:before {content:""; position:fixed; inset:0; pointer-events:none; z-index:0;
  background-image:linear-gradient(rgba(255,255,255,.04) 1px, transparent 1px),
  linear-gradient(90deg, rgba(255,255,255,.04) 1px, transparent 1px); background-size:52px 52px;
  -webkit-mask-image:linear-gradient(#000, transparent 70%); mask-image:linear-gradient(#000, transparent 70%);}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background:transparent; position:relative; z-index:1;}
.block-container, [data-testid="stMainBlockContainer"] {max-width:1080px; padding-top:1.4rem !important;
  padding-bottom:3rem;}
[data-testid="stSpinner"] {color:#E2E8F0;}
[class*="st-key-panel_"] [data-testid="stSpinner"], [data-testid="stDialog"] [data-testid="stSpinner"] {color:var(--gris);}

/* Marca arriba: logo en blanco, estado de la base y Salir */
.st-key-marca {align-items:center;}
.marca {display:flex; align-items:center; gap:14px; min-width:0;}
.marca img {width:116px; height:auto; filter:drop-shadow(0 8px 22px rgba(29,78,216,.55));}
.marca .tag {font:800 11px/1 Inter,sans-serif; letter-spacing:.14em; text-transform:uppercase; color:#CBD5E1;
  padding-left:14px; border-left:1px solid rgba(255,255,255,.26);}
.pill {display:inline-flex; align-items:center; gap:8px; font:800 11.5px/1 Inter,sans-serif; letter-spacing:.1em;
  text-transform:uppercase; border-radius:999px; padding:7px 12px; white-space:nowrap;
  color:#DCFCE7; background:rgba(34,197,94,.12); border:1px solid rgba(34,197,94,.4);}
.pill i {width:8px; height:8px; border-radius:50%; background:var(--ok); animation:ping 2s ease-out infinite;}
.pill.espera {color:#FEF3C7; background:rgba(245,158,11,.12); border-color:rgba(245,158,11,.45);}
.pill.espera i {background:#F59E0B; animation:none;}
.st-key-salir button {background:rgba(255,255,255,.06) !important; color:#FFFFFF !important;
  border:1px solid rgba(255,255,255,.22) !important; border-radius:12px !important;}
.st-key-salir button:hover {background:rgba(29,78,216,.32) !important; border-color:rgba(255,255,255,.4) !important;}
.st-key-salir button p {color:#FFFFFF !important;}

/* Encabezado de cada pantalla, sobre el fondo oscuro */
.hero {color:#FFFFFF; margin:10px 0 2px; animation:rise .7s var(--ease) both;}
.hero h1 {font:900 2rem/1.15 Poppins,Inter,sans-serif; letter-spacing:-.02em; color:#FFFFFF; padding:0; margin:0;}
.hero p {color:#CBD5E1; margin:6px 0 0; font-size:15px;}
.hero .lema {color:#E2E8F0; font-size:14px; margin-top:10px;}
.lockup {position:relative; display:flex; flex-direction:column; align-items:center; text-align:center;
  margin:4vh 0 18px; color:#FFFFFF; animation:rise .8s var(--ease) both;}
.lockup .glow {position:absolute; left:50%; top:38%; width:260px; height:200px; transform:translate(-50%,-50%);
  border-radius:50%; background:radial-gradient(circle, rgba(29,78,216,.7), transparent 65%);
  animation:breathe 4s ease-in-out infinite;}
.lockup img {position:relative; width:min(250px,64vw); height:auto; filter:drop-shadow(0 14px 34px rgba(29,78,216,.6));
  animation:float 6s ease-in-out 1s infinite;}
.lockup .lema {position:relative; max-width:340px; margin:14px auto 14px; font-size:15px; line-height:1.45; color:#E2E8F0;}

/* Menú: las seis pantallas en una fila; en celular, 3 x 2 */
.st-key-menu {display:grid !important; grid-template-columns:repeat(6, minmax(0,1fr)); gap:6px !important;
  margin:12px 0 4px; padding:6px; border-radius:18px; background:rgba(255,255,255,.06);
  border:1px solid rgba(255,255,255,.14);}
.st-key-menu > div {width:auto !important; min-width:0;}
[class*="st-key-ir_"] a, [class*="st-key-iron_"] a {min-height:48px; padding:6px 8px !important; gap:7px;
  justify-content:center; border-radius:13px !important; background:transparent !important; transition:background .2s;}
[class*="st-key-ir_"] a:hover, [class*="st-key-ir_"] a:focus-visible {background:rgba(255,255,255,.12) !important;}
[class*="st-key-iron_"] a {background:var(--azul) !important; box-shadow:0 8px 18px rgba(29,78,216,.45);}
[class*="st-key-ir_"] a p, [class*="st-key-iron_"] a p {color:#FFFFFF !important; font-weight:700; font-size:14px;}
[class*="st-key-ir_"] [data-testid="stIconMaterial"], [class*="st-key-iron_"] [data-testid="stIconMaterial"] {
  flex:none; font-size:20px; color:#FFFFFF !important;}

/* Tareas del inicio: toda la tarjeta abre la pantalla */
.st-key-tareas {display:grid !important; grid-template-columns:repeat(4, minmax(0,1fr)); gap:12px !important; margin:10px 0 6px;
  align-items:stretch !important;}
.st-key-tareas > div {width:auto !important; min-width:0;}
[class*="st-key-tarea_"] {position:relative; height:100%; padding:18px 16px; gap:6px !important; border-radius:20px;
  background:#FFFFFF; box-shadow:0 6px 16px rgba(0,0,0,.25); transition:transform .2s var(--ease);}
[class*="st-key-tarea_"]:hover {transform:translateY(-2px);}
[class*="st-key-tarea_"] [data-testid="stPageLink"], [class*="st-key-tarea_"] [data-testid="stPageLink"] * {position:static;}
[class*="st-key-tarea_"] a {display:block !important; padding:0 !important; background:transparent !important;}
[class*="st-key-tarea_"] a:after {content:""; position:absolute; inset:0; border-radius:20px;}
[class*="st-key-tarea_"] a:focus-visible:after {outline:3px solid #93B4FF; outline-offset:2px;}
[class*="st-key-tarea_"] a p {color:var(--tinta) !important; font:800 1.05rem/1.25 Poppins,Inter,sans-serif;
  white-space:normal; margin-top:10px;}
[class*="st-key-tarea_"] a > span:first-child {display:block; width:auto; height:auto; margin:0;}
[class*="st-key-tarea_"] a [data-testid="stIconMaterial"] {display:grid; place-items:center; width:44px !important; height:44px !important;
  min-width:44px; border-radius:14px; font-size:24px; background:var(--azul); color:#FFFFFF !important;}
.nota {color:var(--gris); font-size:14px; line-height:1.4; margin:0;}

/* Revisiones de seguridad */
.revs {display:flex; flex-direction:column; gap:8px; margin-top:10px;}
.rev {display:flex; gap:12px; align-items:flex-start; padding:12px 14px; border-radius:16px; background:var(--suave);
  border:1px solid var(--linea);}
.rev > b {flex:none; display:grid; place-items:center; width:26px; height:26px; border-radius:50%; font-size:14px; color:#FFFFFF;}
.rev.ok > b {background:var(--okd);} .rev.atencion > b {background:#B45309;} .rev.riesgo > b {background:#B91C1C;}
.rev.atencion {background:#FFFBEB; border-color:#FDE68A;} .rev.riesgo {background:#FEF2F2; border-color:#FECACA;}
.veredicto {display:flex; gap:14px; align-items:center;}
.veredicto > b {flex:none; display:grid; place-items:center; width:52px; height:52px; border-radius:50%; font-size:24px; color:#FFFFFF;}
.veredicto.ok > b {background:var(--okd);} .veredicto.atencion > b {background:#B45309;} .veredicto.riesgo > b {background:#B91C1C;}
.veredicto strong {display:block; font:900 1.25rem/1.2 Poppins,Inter,sans-serif; color:var(--tinta);}
.accesos {display:flex; flex-wrap:wrap; gap:8px; margin:4px 0;}
.hist {list-style:none; margin:0; padding:0;}
.hist li {display:flex; gap:14px; padding:8px 0; border-bottom:1px solid var(--linea); font-size:14px; color:var(--tinta);}
.hist time {flex:none; color:var(--gris); font-variant-numeric:tabular-nums;}

/* Tarjetas blancas con la franja azul que recorre el borde */
[class*="st-key-panel_"], [class*="st-key-card_"] {position:relative; overflow:hidden; background:#FFFFFF;
  border-radius:24px; box-shadow:var(--sombra); animation:rise .6s var(--ease) both;}
[class*="st-key-panel_"] {padding:24px 20px 20px; margin-top:6px;}
[class*="st-key-panel_"]:before {content:""; position:absolute; left:0; right:0; top:0; height:5px;
  background:linear-gradient(90deg, var(--azul) 0%, var(--azul) 40%, rgba(255,255,255,.75) 50%, var(--azul) 60%,
  var(--azul) 100%); background-size:250% 100%; animation:sweep 3.5s linear infinite;}
[class*="st-key-card_"] {padding:16px; border-radius:20px; transition:transform .2s var(--ease), box-shadow .2s;}
[class*="st-key-card_"]:hover {transform:translateY(-2px); box-shadow:0 30px 70px rgba(0,0,0,.45), 0 0 0 1px rgba(29,78,216,.5);}
.st-key-panel_entrada {max-width:440px; margin:0 auto;}
.cabeza {display:flex; align-items:baseline; justify-content:space-between; gap:10px;}
.cabeza h2 {font:900 1.25rem/1.2 Poppins,Inter,sans-serif; letter-spacing:-.01em; color:var(--tinta); margin:0; padding:0;}
.cabeza small {color:var(--gris); font:600 .85rem Inter,sans-serif;}
.sub {color:var(--gris); font-size:14px; margin:4px 0 0;}
.seccion {display:flex; align-items:baseline; gap:8px; margin:18px 0 2px; font:800 1.05rem Poppins,Inter,sans-serif;
  color:#FFFFFF;}
.seccion small {color:#CBD5E1; font:600 .85rem Inter,sans-serif;}

/* Botones */
button[kind="primary"], button[kind="primaryFormSubmit"], a[kind="primary"] {min-height:48px; border-radius:15px !important;
  font-weight:800 !important; box-shadow:0 10px 22px rgba(29,78,216,.35); transition:transform .15s, background .2s;}
button[kind="primary"]:active, button[kind="primaryFormSubmit"]:active {transform:scale(.98);}
button[kind="secondary"], a[kind="secondary"] {border-radius:13px !important; font-weight:700 !important;}

/* Cifras */
.cifras {display:grid; grid-template-columns:repeat(4,1fr); gap:10px;}
.cifras div {padding:16px; border-radius:18px; background:var(--suave); border:1px solid var(--linea);}
.cifras strong {display:block; font:900 2rem/1.1 Poppins,Inter,sans-serif; color:var(--tinta);
  font-variant-numeric:tabular-nums;}
.cifras span {color:var(--gris); font-size:.86rem; font-weight:600;}

/* Pasos de Crear, como los de la página de pagos */
.prog {display:flex; gap:6px; margin:2px 0 6px;}
.prog span {flex:1; height:6px; border-radius:99px; background:var(--linea); overflow:hidden;}
.prog span i {display:block; height:100%; width:0; background:var(--ok); transition:width .5s var(--ease);}
.prog span.hecho i {width:100%;}
[class*="st-key-paso_"] {padding:14px; border-radius:18px; border:1.5px solid var(--linea); background:#FFFFFF;}
.sh {display:flex; align-items:center; gap:10px; font:900 16px/1.2 Inter,sans-serif; color:var(--tinta);}
.sh .n {flex:none; display:grid; place-items:center; width:30px; height:30px; border-radius:10px; background:var(--azul);
  color:#FFFFFF; font-size:14px; transition:background .3s;}
.sh.hecho .n {background:var(--ok);}
.listo {display:flex; align-items:center; gap:12px; padding:12px 14px; border-radius:16px; background:#F0FDF4;
  border:1px solid rgba(34,197,94,.45); color:#14532D; font-weight:700;}
.listo b {display:grid; place-items:center; flex:none; width:34px; height:34px; border-radius:50%; background:var(--ok);
  color:#FFFFFF; animation:pop .5s var(--ease) both;}

/* Enlaces: toda la tarjeta abre */
.rejilla {display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:10px; margin-top:12px;}
.rejilla a {display:flex; gap:12px; align-items:center; padding:12px 14px; background:#FFFFFF; min-width:0;
  border:1.5px solid var(--linea); border-radius:18px; color:var(--tinta) !important; text-decoration:none !important;
  transition:transform .2s var(--ease), border-color .2s, box-shadow .2s;}
.rejilla a:hover, .rejilla a:focus-visible {transform:translateY(-2px); border-color:var(--azul);
  box-shadow:0 10px 22px rgba(13,17,23,.08); outline:0;}
.rejilla a:hover .ir, .rejilla a:focus-visible .ir {color:var(--azul);}
.ir {margin-left:auto; color:#94A3B8; font-size:1.1rem;}
.cuerpo {min-width:0;}
.nom {display:block; font-weight:800; line-height:1.3; overflow-wrap:anywhere;}
.det {display:block; color:var(--gris); font-size:.84rem; line-height:1.35; overflow-wrap:anywhere;}
.sigla {flex:none; width:40px; height:40px; border-radius:12px; display:grid; place-items:center;
  font:700 .92rem Poppins,Inter,sans-serif;}
.vacio {padding:16px; border-radius:16px; border:1.5px dashed var(--linea); color:var(--gris); font-size:14px; margin-top:12px;}

/* Clientes */
.ficha {display:flex; gap:12px; align-items:center; min-height:44px;}
.piezas {display:grid; gap:6px; margin-top:12px;}
.piezas a {display:flex; align-items:center; gap:8px; min-height:44px; padding:8px 12px; border-radius:12px; background:var(--suave);
  border:1px solid var(--linea); color:var(--tinta) !important; font-size:.88rem; font-weight:600; text-decoration:none !important;}
.piezas a > span:first-child {flex:1; min-width:0; overflow-wrap:anywhere;}
.piezas a:hover, .piezas a:focus-visible {border-color:var(--azul);}
.piezas em {font-style:normal; font-size:.72rem; font-weight:800; color:#92400E;}
.piezas .ir {color:var(--gris);}
.ficha .chip {margin-left:auto;}
.datos {margin:0 !important; padding:0; border:1px solid var(--linea); border-radius:14px; background:var(--suave);}
.datos p {margin:0 !important; display:flex; justify-content:space-between; gap:12px; padding:10px 14px;}
.datos p + p {border-top:1px solid var(--linea);}
.datos span {color:var(--gris); font-size:.86rem;}
.datos b {color:var(--tinta); font-weight:700; text-align:right; overflow-wrap:anywhere;}
.chip {flex:none; font-size:.75rem; font-weight:800; padding:3px 10px; border-radius:99px;}
.chip.ok {background:#DCFCE7; color:#166534;}
.chip.azul {background:#E8EEFC; color:var(--azul);}
.chip.alerta {background:#FEF3C7; color:#92400E;}

/* Vista previa: la portada del programa en pequeño */
.previa {display:grid; grid-template-columns:1.15fr 1fr; border:1.5px solid var(--linea); border-radius:16px;
  overflow:hidden; min-height:200px; margin-top:12px;}
.previa .marcap {background:var(--c); color:var(--t); padding:20px; display:flex; flex-direction:column;
  justify-content:center; transition:background .2s;}
.previa .marcap b {font:700 1.2rem/1.2 Poppins,Inter,sans-serif; overflow-wrap:anywhere;}
.previa .marcap span {font-size:.84rem; margin-top:6px;}
.previa .entrada {padding:20px 16px; display:flex; flex-direction:column; justify-content:center; gap:9px;
  font-size:.8rem; background:#FFFFFF;}
.previa .campo {height:32px; border:1px solid var(--linea); border-radius:8px;}
.previa .boton {background:var(--c); color:var(--t); border-radius:8px; padding:8px; text-align:center; font-weight:700;}
.direccion {margin:10px 0 4px; padding:10px 12px; background:var(--suave); border:1px solid var(--linea);
  border-radius:12px; font-size:.86rem; overflow-wrap:anywhere;}

/* Aviso corto de guardado, oscuro como el de la página de pagos */
[data-testid="stToast"] {background:#0D1117 !important; border:1px solid rgba(29,78,216,.45); border-radius:14px !important;
  box-shadow:0 14px 30px rgba(0,0,0,.4) !important;}
[data-testid="stToast"], [data-testid="stToast"] * {color:#FFFFFF !important; font-weight:700;}

/* Pie con la tarjeta de SAVA */
.sava-box {position:relative; overflow:hidden; max-width:420px; margin:30px auto 0; padding:22px 16px 16px;
  border-radius:22px; border:1px solid rgba(34,197,94,.42); color:#FFFFFF;
  background:radial-gradient(260px 170px at 100% 0, rgba(29,78,216,.62), transparent 72%),
  radial-gradient(240px 150px at 0 100%, rgba(34,197,94,.17), transparent 72%), linear-gradient(160deg,#0D1117,#1E232B);
  box-shadow:0 16px 36px rgba(13,17,23,.34);}
.sava-box:before {content:""; position:absolute; left:0; right:0; top:0; height:5px;
  background:linear-gradient(90deg, #22C55E 0 45%, #1D4ED8 100%);}
.sava-box .id {display:flex; align-items:center; gap:14px;}
.sava-box img {width:112px; height:auto;}
.sava-box .txt {display:flex; flex-direction:column; gap:3px; padding-left:14px; border-left:1px solid rgba(255,255,255,.26);}
.sava-box .por {font-size:11px; font-weight:800; letter-spacing:.13em; text-transform:uppercase; color:#22C55E;}
.sava-box .nomb {font-size:18px; font-weight:900; line-height:1.1;}
.sava-box .lem {display:block; margin-top:14px; font-size:15px; font-weight:600; line-height:1.4; color:#E2E8F0;}

@keyframes rise {from {opacity:0; translate:0 16px} to {opacity:1; translate:0 0}}
@keyframes breathe {0%,100% {opacity:.75; transform:translate(-50%,-50%) scale(1)} 50% {opacity:1; transform:translate(-50%,-50%) scale(1.1)}}
@keyframes float {0%,100% {transform:translateY(0)} 50% {transform:translateY(-6px)}}
@keyframes ping {0% {box-shadow:0 0 0 0 rgba(34,197,94,.6)} 100% {box-shadow:0 0 0 10px rgba(34,197,94,0)}}
@keyframes sweep {from {background-position:100% 0} to {background-position:-150% 0}}
@keyframes pop {0% {opacity:0; transform:scale(.6)} 70% {opacity:1; transform:scale(1.1)} 100% {transform:none}}

/* Celular */
@media (max-width:640px) {
  .block-container, [data-testid="stMainBlockContainer"] {padding-left:14px !important; padding-right:14px !important;}
  .st-key-menu {grid-template-columns:repeat(3, minmax(0,1fr));}
  [class*="st-key-ir_"] a, [class*="st-key-iron_"] a {flex-direction:column; gap:2px; min-height:56px;}
  [class*="st-key-ir_"] a p, [class*="st-key-iron_"] a p {font-size:12.5px;}
  .st-key-tareas {grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px !important;}
  [class*="st-key-tarea_"] {padding:14px 12px;}
  .hist li {flex-direction:column; gap:0;}
  .marca img {width:96px;}
  .marca .tag {display:none;}
  .hero h1 {font-size:1.55rem;}
  .cifras {grid-template-columns:1fr 1fr;}
  .cifras strong {font-size:1.6rem;}
  [class*="st-key-panel_"] {padding:20px 14px 16px; border-radius:22px;}
  .previa {grid-template-columns:1fr;}
}
@media (prefers-reduced-motion:reduce) {*, *:before, *:after {animation:none !important; transition:none !important;}}
</style>
"""


def _html(texto: str) -> None:
    st.html(texto)


def estilos() -> None:
    _html(CSS)


def marca(conectada: bool) -> None:
    estado = ('<span class="pill"><i></i>Base conectada</span>' if conectada
              else '<span class="pill espera"><i></i>Revisando conexión</span>')
    _html(f'<div class="marca"><img src="{LOGO_CLARO}" alt="SAVA" width="1000" height="373">'
          f'<span class="tag">Master</span>{estado}</div>')


def lockup(estado: str = "Acceso solo para SAVA") -> None:
    """Logo grande con su resplandor, como arriba en la página de pagos."""
    _html(f'<div class="lockup"><span class="glow"></span><img src="{LOGO_CLARO}" alt="SAVA" width="1000" '
          f'height="373"><p class="lema">{escape(LEMA)}</p><span class="pill"><i></i>{escape(estado)}</span></div>')


def hero(texto: str, detalle: str = "", lema: bool = False) -> None:
    extra = f'<p class="lema">{escape(LEMA)}</p>' if lema else ""
    _html(f'<div class="hero"><h1>{escape(texto)}</h1><p>{escape(detalle)}</p>{extra}</div>')


def cabeza(texto: str, detalle: str = "", cantidad: int | None = None) -> None:
    """Título dentro de una tarjeta blanca."""
    numero = f"<small>{int(cantidad)}</small>" if cantidad is not None else ""
    sub = f'<p class="sub">{escape(detalle)}</p>' if detalle else ""
    _html(f'<div class="cabeza"><h2>{escape(texto)}</h2>{numero}</div>{sub}')


def seccion(nombre: str, cantidad: int) -> None:
    """Título sobre el fondo oscuro, encima de una rejilla de tarjetas."""
    _html(f'<div class="seccion">{escape(nombre)} <small>{int(cantidad)}</small></div>')


def cifras(datos: list[tuple[str, int]]) -> None:
    _html('<div class="cifras">' + "".join(
        f"<div><strong>{int(valor)}</strong><span>{escape(nombre)}</span></div>" for nombre, valor in datos) + "</div>")


def progreso(hechos: int, total: int = 3) -> None:
    _html('<div class="prog" aria-hidden="true">' + "".join(
        f'<span class="{"hecho" if i < hechos else ""}"><i></i></span>' for i in range(total)) + "</div>")


def paso(numero: int, texto: str, hecho: bool) -> None:
    marca_paso = "✓" if hecho else str(int(numero))
    _html(f'<div class="sh{" hecho" if hecho else ""}"><span class="n">{marca_paso}</span>{escape(texto)}</div>')


def listo(texto: str) -> None:
    _html(f'<div class="listo"><b>✓</b><span>{escape(texto)}</span></div>')


def vacio(texto: str) -> None:
    _html(f'<div class="vacio">{escape(texto)}</div>')


def _sigla(nombre: str, color: str = "") -> str:
    palabras = [p for p in nombre.split() if p[0].isalnum() and p.upper() != "SAVA" and len(p) > 2] or [nombre or "S"]
    letras = "".join(p[0] for p in palabras[:2]).upper()
    fondo, tinta = (color, texto_sobre(color)) if color else ("#E8EEFC", AZUL)
    return f'<span class="sigla" style="background:{escape(fondo)};color:{tinta}">{escape(letras)}</span>'


def enlaces(lista: list[dict]) -> None:
    _html('<div class="rejilla">' + "".join(
        f'<a href="{escape(e["url"])}" target="_blank" rel="noopener noreferrer">{_sigla(e["nombre"])}'
        f'<span class="cuerpo"><span class="nom">{escape(e["nombre"])}</span>'
        f'<span class="det">{escape(e.get("detalle", ""))}</span></span>'
        '<span class="ir" aria-hidden="true">↗</span></a>' for e in lista) + "</div>")


def nota(texto: str) -> None:
    _html(f'<p class="nota">{escape(texto)}</p>')


_SIGNO = {"ok": "✓", "atencion": "!", "riesgo": "!"}


def revisiones(lista: list[dict]) -> None:
    """Una fila por revisión: verde si está bien, ámbar o rojo si hay que hacer algo."""
    _html('<div class="revs">' + "".join(
        f'<div class="rev {h["nivel"]}"><b aria-hidden="true">{_SIGNO[h["nivel"]]}</b><span class="cuerpo">'
        f'<span class="nom">{escape(h["titulo"])}</span><span class="det">{escape(h["detalle"])}</span></span></div>'
        for h in lista) + "</div>")


def veredicto(nivel: str, pendientes: int) -> None:
    titulo = {"ok": "Todo en orden", "atencion": "Hay cosas por mejorar", "riesgo": "Hay algo urgente"}[nivel]
    detalle = ("No hay nada pendiente." if not pendientes else
               "Hay 1 punto por atender, abajo." if pendientes == 1 else f"Hay {pendientes} puntos por atender, abajo.")
    _html(f'<div class="veredicto {nivel}"><b aria-hidden="true">{_SIGNO[nivel]}</b><span class="cuerpo">'
          f'<strong>{escape(titulo)}</strong><span class="det">{escape(detalle)}</span></span></div>')


def historial(cambios: list[tuple[str, str]]) -> None:
    _html('<ul class="hist">' + "".join(
        f"<li><time>{escape(fecha)}</time><span>{escape(texto)}</span></li>" for fecha, texto in cambios) + "</ul>")


_NOMBRE_ACCESO = {"clave": "Clave", "mostrador": "Mostrador", "administracion": "Administración"}
_TEXTO_ACCESO = {"fuerte": ("ok", "protegido"), "debil": ("alerta", "cifrado viejo"), "sin": ("alerta", "sin poner"),
                 "compartido": ("azul", "PIN de la app")}


def accesos(estados: dict[str, str]) -> None:
    _html('<div class="accesos">' + "".join(
        f'<span class="chip {_TEXTO_ACCESO[e][0]}">{escape(_NOMBRE_ACCESO[rol])}: {_TEXTO_ACCESO[e][1]}</span>'
        for rol, e in estados.items()) + "</div>")


def negocio(n: dict) -> None:
    cantidad = len(n["piezas"])
    _html(f'<div class="ficha">{_sigla(n["nombre"], n["color"] or AZUL)}<span class="cuerpo">'
          f'<span class="nom">{escape(n["nombre"])}</span>'
          f'<span class="det">{cantidad} {"producto" if cantidad == 1 else "productos"}</span></span>'
          f'<span class="chip {_ETIQUETAS[n["estado"]]}">{escape(n["estado"])}</span></div>')


def piezas(lista: list[tuple[str, str, bool]]) -> None:
    """Lo vendido a un negocio: cada fila abre su enlace."""
    _html('<div class="piezas">' + "".join(
        f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer"><span>{escape(nombre)}</span>'
        f'{"<em>Suspendido</em>" if suspendida else ""}<span class="ir" aria-hidden="true">↗</span></a>'
        for nombre, url, suspendida in lista) + "</div>")


def datos(filas: list[tuple[str, str]]) -> None:
    _html('<div class="datos">' + "".join(f"<p><span>{escape(k)}</span><b>{escape(v)}</b></p>" for k, v in filas) + "</div>")


def vista_previa(nombre: str, tipo: str, color: str, url: str) -> None:
    _html(f'<div class="previa" style="--c:{escape(color)};--t:{texto_sobre(color)}"><div class="marcap">'
          f'<b>{escape(nombre or "Nombre del negocio")}</b><span>{escape(tipo)}</span></div>'
          '<div class="entrada"><b>Ingresar</b><span>Clave</span><div class="campo"></div>'
          f'<div class="boton">Entrar</div></div></div><div class="direccion">{escape(url)}</div>')


def pie() -> None:
    _html(f'<div class="sava-box"><div class="id"><img src="{LOGO_CLARO}" alt="Logo de SAVA" width="1000" '
          'height="373"><span class="txt"><span class="por">Panel de dirección</span>'
          f'<span class="nomb">SAVA Master</span></span></div><span class="lem">{escape(LEMA)}</span></div>')
