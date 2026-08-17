# ETL - Reporte diario TRAFICO_ROAM

Automatización del reporte diario basado en el procedimiento de `Procedimiento_ETL_Huawei.pdf`:
- ejecución de query en Hive/Impala
- exportación a CSV
- envío por SFTP
- logging y manejo de errores

## Estructura

- `/scripts/02_SWITCH_OFF_ON/02_SWITCH_OFF_ON.py`: script principal.
- `/config/config.example.yaml`: configuración de ejemplo (sin credenciales reales).
- `/tests/test_table_suffix.py`: pruebas unitarias de sufijo/tabla.
- `/requirements.txt`: dependencias Python.

## Instalación

```bash
cd /home/runner/work/ETL/ETL
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuración

1. Copiar el archivo de ejemplo y completar valores reales:

```bash
cp /home/runner/work/ETL/ETL/config/config.example.yaml /home/runner/work/ETL/ETL/config/config.yaml
```

2. Ajustar conexión Impala/Hive y SFTP en `config/config.yaml`.
3. Si se prefiere, sobreescribir valores con variables de entorno:
   - `IMPALA_HOST`, `IMPALA_PORT`, `IMPALA_USER`, `IMPALA_PASSWORD`, `IMPALA_AUTH_MECHANISM`, `IMPALA_USE_SSL`
   - `SFTP_HOST`, `SFTP_PORT`, `SFTP_USER`, `SFTP_PASSWORD`, `SFTP_REMOTE_DIR`
   - `ETL_LOCAL_OUTPUT_DIR`, `ETL_LOG_FILE`, `ETL_KEEP_LOCAL_FILE`

## Regla de cálculo del sufijo dinámico de tabla

El script usa el mismo supuesto del procedimiento ETL del PDF:

- `sufijo = días desde 1970-01-01` (epoch days)
- ejemplo: `2026-08-16 -> 20681`

Con ese sufijo, la tabla queda:
`SDR_PS.SDR_FLOW_BASE_ROAM_15MIN_<sufijo>`

El sufijo se valida como numérico para evitar inyección SQL en el nombre de tabla.

## Ejecución

Por defecto toma **día anterior**:

```bash
python /home/runner/work/ETL/ETL/scripts/02_SWITCH_OFF_ON/02_SWITCH_OFF_ON.py \
  --config /home/runner/work/ETL/ETL/config/config.yaml
```

Para fecha específica:

```bash
python /home/runner/work/ETL/ETL/scripts/02_SWITCH_OFF_ON/02_SWITCH_OFF_ON.py \
  --config /home/runner/work/ETL/ETL/config/config.yaml \
  --fecha 2024-08-16
```

Para forzar sufijo manual:

```bash
python /home/runner/work/ETL/ETL/scripts/02_SWITCH_OFF_ON/02_SWITCH_OFF_ON.py \
  --config /home/runner/work/ETL/ETL/config/config.yaml \
  --suffix 20681
```

Salida esperada del archivo:
`TRAFICO_ROAM_YYYYMMDD.csv`

## Programación diaria (cron)

Ejemplo alineado al esquema del PDF (ejecución 05:30 diaria):

```cron
30 5 * * * /usr/bin/python3 /home/runner/work/ETL/ETL/scripts/02_SWITCH_OFF_ON/02_SWITCH_OFF_ON.py --config /home/runner/work/ETL/ETL/config/config.yaml >> /tmp/SOC_01/02_SWITCH_OFF_ON/cron.log 2>&1
```

## Pruebas

```bash
cd /home/runner/work/ETL/ETL
pytest -q tests/test_table_suffix.py
```
