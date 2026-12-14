from datetime import date
import pytest
from app.services.query_service import fetch_one
from etl import pipeline
from etl.files import create_run_folder, run_folder_name


def test_run_folder_name_has_the_date_and_the_run_id():
    assert run_folder_name(date(2026, 12, 14), 101) == "2026-12-14/run_101"


def test_create_run_folder_makes_the_folder(tmp_path):
    folder = create_run_folder(tmp_path, date(2026, 12, 14), 101)
    assert folder == tmp_path / "2026-12-14" / "run_101"
    assert folder.is_dir()


def test_two_runs_on_the_same_day_get_different_folders(tmp_path):
    first = create_run_folder(tmp_path, date(2026, 12, 14), 101)
    (first / "products.json").write_text("first run", encoding="utf-8")
    second = create_run_folder(tmp_path, date(2026, 12, 14), 102)
    (second / "products.json").write_text("second run", encoding="utf-8")
    assert first != second
    assert (first / "products.json").read_text(encoding="utf-8") == "first run"
    assert (second / "products.json").read_text(encoding="utf-8") == "second run"


def test_existing_run_folder_is_never_reused(tmp_path):
    folder = create_run_folder(tmp_path, date(2026, 12, 14), 101)
    (folder / "products.json").write_text("old data", encoding="utf-8")
    with pytest.raises(FileExistsError):
        create_run_folder(tmp_path, date(2026, 12, 14), 101)
    assert (folder / "products.json").read_text(encoding="utf-8") == "old data"


def test_pipeline_runs_table_has_the_folder_columns():
    run_id = pipeline.create_run("INCREMENTAL")
    row = fetch_one("SELECT raw_folder, processed_folder, rejected_folder " "FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})
    assert row["raw_folder"] is None
    assert row["processed_folder"] is None
    assert row["rejected_folder"] is None