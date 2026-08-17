#!/usr/bin/env python3
import argparse
import csv
import logging
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import paramiko
import yaml
from impala.dbapi import connect

TABLE_PREFIX = "SDR_PS.SDR_FLOW_BASE_ROAM_15MIN_"
DATE_SUFFIX_EPOCH = date(1970, 1, 1)
DEFAULT_QUERY_TEMPLATE = Path(__file__).with_name("query.sql")


@dataclass(frozen=True)
class RuntimeConfig:
    impala: Dict[str, Any]
    sftp: Dict[str, Any]
    output: Dict[str, Any]


def setup_logger(log_file: Optional[str]) -> logging.Logger:
    logger = logging.getLogger("etl_roam_report")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Genera reporte de tráfico roaming desde Impala/Hive y lo envía por SFTP."
    )
    parser.add_argument(
        "--config",
        default="config/config.example.yaml",
        help="Ruta al archivo YAML de configuración.",
    )
    parser.add_argument(
        "--fecha",
        help="Fecha objetivo en formato YYYY-MM-DD. Por defecto usa el día anterior.",
    )
    parser.add_argument(
        "--suffix",
        help=(
            "Sobrescribe el sufijo numérico de la tabla de origen. "
            "Debe contener solo dígitos."
        ),
    )
    parser.add_argument(
        "--query-template",
        default=str(DEFAULT_QUERY_TEMPLATE),
        help="Ruta del template SQL que contiene el marcador {{SOURCE_TABLE}}.",
    )
    return parser.parse_args()


def resolve_target_date(fecha_arg: Optional[str]) -> date:
    if not fecha_arg:
        return date.today() - timedelta(days=1)
    try:
        return datetime.strptime(fecha_arg, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("--fecha debe estar en formato YYYY-MM-DD") from exc


def compute_table_suffix(target_date: date) -> str:
    # Supuesto tomado del procedimiento ETL: sufijo = días desde 1970-01-01.
    return str((target_date - DATE_SUFFIX_EPOCH).days)


def validate_numeric_suffix(suffix: str) -> str:
    if not re.fullmatch(r"\d+", suffix):
        raise ValueError("El sufijo de tabla debe contener solo dígitos.")
    return suffix


def build_source_table_name(suffix: str) -> str:
    safe_suffix = validate_numeric_suffix(suffix)
    return f"{TABLE_PREFIX}{safe_suffix}"


def render_query(template_path: str, source_table: str) -> str:
    template = Path(template_path).read_text(encoding="utf-8")
    if "{{SOURCE_TABLE}}" not in template:
        raise ValueError("El template SQL debe contener el marcador {{SOURCE_TABLE}}.")
    return template.replace("{{SOURCE_TABLE}}", source_table).strip()


def load_config(config_path: str) -> RuntimeConfig:
    with open(config_path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}

    return RuntimeConfig(
        impala=data.get("impala", {}),
        sftp=data.get("sftp", {}),
        output=data.get("output", {}),
    )


def env_or_default(env_name: str, default: Any = None) -> Any:
    return os.getenv(env_name, default)


def query_impala(impala_cfg: Dict[str, Any], query: str, logger: logging.Logger) -> Tuple[List[str], List[Tuple[Any, ...]]]:
    host = env_or_default("IMPALA_HOST", impala_cfg.get("host"))
    port = int(env_or_default("IMPALA_PORT", impala_cfg.get("port", 21050)))
    user = env_or_default("IMPALA_USER", impala_cfg.get("user"))
    password = env_or_default("IMPALA_PASSWORD", impala_cfg.get("password"))
    auth_mechanism = env_or_default("IMPALA_AUTH_MECHANISM", impala_cfg.get("auth_mechanism", "PLAIN"))
    use_ssl = str(env_or_default("IMPALA_USE_SSL", impala_cfg.get("use_ssl", "false"))).lower() == "true"

    if not host:
        raise ValueError("Falta configurar IMPALA_HOST o impala.host")

    logger.info("Conectando a Impala/Hive en %s:%s", host, port)
    connect_kwargs = {
        "host": host,
        "port": port,
        "user": user,
        "auth_mechanism": auth_mechanism,
        "use_ssl": use_ssl,
    }
    if password:
        connect_kwargs["password"] = password
    conn = connect(**connect_kwargs)
    try:
        cursor = conn.cursor()
        cursor.execute(query)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        return columns, rows
    finally:
        conn.close()


def write_csv(columns: Sequence[str], rows: Iterable[Sequence[Any]], output_path: Path, logger: logging.Logger) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Escribiendo CSV en %s", output_path)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for row in rows:
            writer.writerow(row)


def upload_sftp(sftp_cfg: Dict[str, Any], local_file: Path, logger: logging.Logger) -> None:
    host = env_or_default("SFTP_HOST", sftp_cfg.get("host"))
    port = int(env_or_default("SFTP_PORT", sftp_cfg.get("port", 22)))
    user = env_or_default("SFTP_USER", sftp_cfg.get("user"))
    password = env_or_default("SFTP_PASSWORD", sftp_cfg.get("password"))
    remote_dir = env_or_default("SFTP_REMOTE_DIR", sftp_cfg.get("remote_dir", "."))

    if not host or not user or not password:
        raise ValueError("Falta configuración SFTP (host/user/password)")

    logger.info("Conectando a SFTP %s:%s", host, port)
    transport = paramiko.Transport((host, port))
    sftp = None
    try:
        transport.connect(**{"username": user, "password": password})
        sftp = paramiko.SFTPClient.from_transport(transport)
        remote_path = f"{remote_dir.rstrip('/')}/{local_file.name}"
        logger.info("Subiendo archivo a %s", remote_path)
        sftp.put(str(local_file), remote_path)
    finally:
        if sftp is not None:
            sftp.close()
        transport.close()


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)

    log_file = env_or_default("ETL_LOG_FILE", cfg.output.get("log_file"))
    logger = setup_logger(log_file)

    try:
        target_date = resolve_target_date(args.fecha)
        suffix = validate_numeric_suffix(args.suffix) if args.suffix else compute_table_suffix(target_date)
        source_table = build_source_table_name(suffix)
        query = render_query(args.query_template, source_table)

        local_dir = Path(env_or_default("ETL_LOCAL_OUTPUT_DIR", cfg.output.get("local_output_dir", "/tmp")))
        keep_local = str(env_or_default("ETL_KEEP_LOCAL_FILE", cfg.output.get("keep_local_file", "false"))).lower() == "true"
        output_file = local_dir / f"TRAFICO_ROAM_{target_date.strftime('%Y%m%d')}.csv"

        logger.info("Inicio de ejecución para fecha objetivo %s", target_date.isoformat())
        logger.info("Tabla origen dinámica: %s", source_table)

        columns, rows = query_impala(cfg.impala, query, logger)
        if not rows:
            raise RuntimeError("La consulta no retornó registros.")

        write_csv(columns, rows, output_file, logger)
        upload_sftp(cfg.sftp, output_file, logger)

        if not keep_local and output_file.exists():
            logger.info("Eliminando archivo temporal local %s", output_file)
            output_file.unlink()

        logger.info("Proceso finalizado exitosamente")
        return 0
    except Exception as exc:  # pragma: no cover
        logger.exception("Ejecución fallida: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
