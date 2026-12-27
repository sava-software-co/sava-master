# Seguridad de SAVA Master

Protocolo de ciberseguridad de SAVA: seguridad ante todo, con privacidad, buen funcionamiento y rapidez.

## Qué protege el programa
- **Entrada:** clave maestra en Secrets (`MASTER_PASSWORD`, 10 caracteres o más), comparada en tiempo
  constante. Tras 5 claves malas se bloquea 15 minutos para todo el servidor.
- **Sesión:** se cierra sola tras 30 minutos sin uso, por si el equipo queda abierto.
- **Claves de los clientes:** se generan al azar y solo se guarda su resumen (PBKDF2-SHA256, 600.000 vueltas).
  Se muestran una sola vez, al crearlas.
- **Datos:** viven en repositorios privados. El código público no lleva claves, tokens ni nombres de clientes.
- **Pantalla:** todo texto que entra se escapa antes de dibujarse; los enlaces del catálogo deben ser `https://`.
- **Errores:** a quien entra nunca se le muestra el detalle técnico (`showErrorDetails = "none"`).
- **Carpeta `static/`:** solo el logo público. Nada privado va ahí, porque cualquiera puede abrirla.
- **GitHub:** las lecturas se reintentan dos veces si la red falla un momento; las escrituras no se repiten
  solas y siempre vuelven a leer antes de guardar, para no pisar ni duplicar cambios.

## Pasos que hace Joseph en GitHub y Streamlit
1. Tokens fine-grained con `Contents: Read and write` solo en las bases de datos, con vencimiento.
2. En este repositorio: Dependabot alerts y security updates, Secret scanning, Push protection y proteger `main`.
3. Cambiar la clave maestra si alguien más la vio.

## Reportar un problema
Escribir a SAVA por el WhatsApp de la empresa. No publicar el detalle en un issue abierto.
