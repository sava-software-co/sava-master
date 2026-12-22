# SAVA Master

Repositorio público: nunca claves, tokens ni nombres de clientes en el código o las pruebas.
El formato de `negocios/_registro.json` es el de `core/tenants.py` de SAVA Basic y Stock: si cambia allá, cambiar aquí.
El de `data/negocios.json` es el de `sava_loyalty/tenants.py` de SAVA Fidelización: igual.
Interfaz en tarjetas, sin tablas. Lógica en core.py, con pytest.
