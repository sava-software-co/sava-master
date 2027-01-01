# Seguridad de SAVA Master

Protocolo de ciberseguridad de SAVA: seguridad ante todo, con privacidad, buen funcionamiento y rapidez.

## Qué protege el programa
- **Entrada:** clave maestra en Secrets (`MASTER_PASSWORD`, 10 caracteres o más), comparada en tiempo
  constante. Tras 5 claves malas se bloquea 15 minutos para todo el servidor.
- **Clave maestra cifrada:** «PIN y claves» prepara la línea `MASTER_PASSWORD` con la huella (PBKDF2-SHA256, 600.000
  vueltas). Los Secrets llevan la huella, no la clave; Master no guarda ni registra lo escrito.
- **Sesión:** se cierra sola tras 30 minutos sin uso, por si el equipo queda abierto. Recargar la página no la cierra:
  el navegador guarda un número al azar (nunca la clave) que vence con esos mismos 30 minutos, dura máximo 6 horas y
  se anula con «Salir», al cambiar la clave maestra o al reiniciar la app.
  Streamlit Cloud no entrega las cookies al servidor: un lector invisible la toma en el navegador y aquí se valida igual.
- **Doble toque:** crear un negocio o cambiar un acceso se guarda una sola vez, y la clave se olvida al mostrarla.
- **Claves de los clientes:** se generan al azar y solo se guarda su resumen (PBKDF2-SHA256, 600.000 vueltas).
  Se muestran una sola vez, al crearlas.
- **PIN de Fidelización:** los escritos a mano llevan de 6 a 12 números y no pueden ser fáciles (111111, 123456).
  Al salir de la pantalla, el PIN recién creado deja de verse. Cambiar uno cierra las sesiones abiertas con el anterior.
- **Revisión:** la pantalla Seguridad avisa si una base es pública, si el permiso de GitHub vence en 21 días o menos y
  si un acceso falta o tiene un cifrado viejo. Nunca muestra el PIN, la clave ni su resumen.
- **Respaldo:** se descarga completo o no se entrega, y exige volver a escribir la clave maestra.
- **Datos:** viven en repositorios privados. El código público no lleva claves, tokens ni nombres de clientes.
- **Pantalla:** todo texto que entra se escapa antes de dibujarse; los enlaces del catálogo deben ser `https://`.
- **Errores:** a quien entra nunca se le muestra el detalle técnico (`showErrorDetails = "none"`).
- **Carpeta `static/`:** solo el logo público. Nada privado va ahí, porque cualquiera puede abrirla.
- **GitHub:** las lecturas se reintentan dos veces si la red falla un momento; las escrituras no se repiten
  solas y siempre vuelven a leer antes de guardar, para no pisar ni duplicar cambios.

## Pasos que hace Joseph en GitHub y Streamlit
1. Tokens fine-grained con `Contents: Read and write` solo en las bases de datos, sin vencimiento. Si uno se filtra, anularlo en GitHub.
2. En este repositorio: Dependabot alerts y security updates, Secret scanning, Push protection y proteger `main`.
3. Cambiar la clave maestra si alguien más la vio.

## Reportar un problema
Escribir a SAVA por el WhatsApp de la empresa. No publicar el detalle en un issue abierto.
