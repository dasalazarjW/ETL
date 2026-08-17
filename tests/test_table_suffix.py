from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "02_SWITCH_OFF_ON"
    / "02_SWITCH_OFF_ON.py"
)
SPEC = spec_from_file_location("etl_script", MODULE_PATH)
etl_script = module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(etl_script)


def test_compute_table_suffix_matches_expected_example_date() -> None:
    assert etl_script.compute_table_suffix(date(2026, 8, 16)) == "20681"


def test_build_source_table_name_uses_prefix_and_validated_suffix() -> None:
    assert etl_script.build_source_table_name("20681") == "SDR_PS.SDR_FLOW_BASE_ROAM_15MIN_20681"


def test_validate_numeric_suffix_rejects_non_numeric() -> None:
    with pytest.raises(ValueError):
        etl_script.validate_numeric_suffix("20681 OR 1=1")


def test_resolve_target_date_parses_valid_input() -> None:
    assert etl_script.resolve_target_date("2024-08-16") == date(2024, 8, 16)


def test_resolve_target_date_rejects_invalid_format() -> None:
    with pytest.raises(ValueError):
        etl_script.resolve_target_date("16-08-2024")


def test_render_query_replaces_only_placeholder(tmp_path: Path) -> None:
    template = tmp_path / "query.sql"
    template.write_text("SELECT * FROM {{SOURCE_TABLE}}", encoding="utf-8")
    query = etl_script.render_query(str(template), "SDR_PS.SDR_FLOW_BASE_ROAM_15MIN_20681")
    assert query == "SELECT * FROM SDR_PS.SDR_FLOW_BASE_ROAM_15MIN_20681"
