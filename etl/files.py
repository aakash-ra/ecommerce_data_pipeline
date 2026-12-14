from datetime import date
from pathlib import Path


def run_folder_name(run_date: date, run_id: int) -> str:
    return run_date.isoformat() + "/run_" + str(run_id)


def create_run_folder(base_dir: Path, run_date: date, run_id: int) -> Path:
    folder = base_dir / run_folder_name(run_date, run_id)
    folder.mkdir(parents=True, exist_ok=False)
    return folder