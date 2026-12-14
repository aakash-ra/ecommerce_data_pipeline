import threading
from datetime import datetime
from pathlib import Path
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from app.config import (BASE_DIR, HEARTBEAT_INTERVAL_SECONDS, HEARTBEAT_STALE_SECONDS, PIPELINE_TIMEOUT_MINUTES, PROCESSED_DATA_DIR, RAW_DATA_DIR, REJECTED_DATA_DIR, SOURCE_API_URL)
from app.database import create_tables, engine
from app.utils.logger import get_logger
from etl.extract import ExtractError, extract_all
from etl.files import run_folder_name
from etl.load import EmptySourceError, load_all
from etl.rejected import prepare_rejected_rows
from etl.transform import transform_all

logger = get_logger("pipeline")

PIPELINE_LOCK_KEY = 703001


class AlreadyRunningError(Exception):
    pass


class PipelineTimeoutError(Exception):
    pass


def try_lock(connection: Connection) -> bool:
    got_lock = connection.execute(
        text("SELECT pg_try_advisory_lock(:key)"), {"key": PIPELINE_LOCK_KEY}).scalar()
    connection.commit()
    return bool(got_lock)


def unlock(connection: Connection) -> None:
    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": PIPELINE_LOCK_KEY})
    connection.commit()


def recover_abandoned_runs() -> None:
    with engine.connect() as connection:
        old_runs = connection.execute(text(
            "SELECT run_id FROM pipeline_runs WHERE status IN ('PENDING', 'RUNNING') "
            "AND COALESCE(heartbeat_at, created_at) "
            "< CURRENT_TIMESTAMP - CAST(:stale_seconds AS INTEGER) * INTERVAL '1 second'"),
            {"stale_seconds": HEARTBEAT_STALE_SECONDS}).all()
        connection.commit()
        if not old_runs:
            return
        if not try_lock(connection):
            logger.info("Old run found, but its pipeline still holds the lock. Leaving it alone")
            return
        try:
            for row in old_runs:
                connection.execute(text(
                    "UPDATE pipeline_runs SET status = 'PARTIAL_SUCCESS', ended_at = CURRENT_TIMESTAMP, "
                    "error_message = 'Run was interrupted after its data was saved. "
                    "Rejected records and final counts may be missing' "
                    "WHERE run_id = :run_id AND status IN ('PENDING', 'RUNNING') "
                    "AND load_committed_at IS NOT NULL"),
                    {"run_id": row.run_id})
                connection.execute(text(
                    "UPDATE pipeline_runs SET status = 'FAILED', ended_at = CURRENT_TIMESTAMP, "
                    "error_message = 'Run was abandoned (no heartbeat and no lock holder)' "
                    "WHERE run_id = :run_id AND status IN ('PENDING', 'RUNNING') "
                    "AND load_committed_at IS NULL"),
                    {"run_id": row.run_id})
                logger.warning("Run %s recovered after it was abandoned", row.run_id)
            connection.commit()
        finally:
            connection.rollback()
            unlock(connection)


def beat(run_id: int) -> None:
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET heartbeat_at = CURRENT_TIMESTAMP WHERE run_id = :run_id"),
            {"run_id": run_id})


def keep_beating(run_id: int, stop_signal: threading.Event) -> None:
    while not stop_signal.wait(HEARTBEAT_INTERVAL_SECONDS):
        try:
            beat(run_id)
        except Exception as error:
            logger.warning("Heartbeat of run %s failed: %s", run_id, type(error).__name__)


def check_timeout(started: datetime) -> None:
    seconds_used = (datetime.now() - started).total_seconds()
    if seconds_used > PIPELINE_TIMEOUT_MINUTES * 60:
        raise PipelineTimeoutError(
            "Run stopped: time limit of " + str(PIPELINE_TIMEOUT_MINUTES) + " minutes passed")


def create_run(load_type: str) -> int:
    create_tables()
    recover_abandoned_runs()
    try:
        with engine.begin() as connection:
            run_id = connection.execute(
                text("INSERT INTO pipeline_runs (status, load_type, source) ""VALUES ('PENDING', :load_type, :source) RETURNING run_id"),{"load_type": load_type, "source": SOURCE_API_URL}).scalar()
    except IntegrityError:
        raise AlreadyRunningError("A pipeline run is already in progress") from None
    logger.info("Run %s created (%s)", run_id, load_type)
    return run_id


def update_run(run_id: int, **fields: object) -> None:
    set_text = ", ".join(name + " = :" + name for name in fields)
    fields["run_id"] = run_id
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE pipeline_runs SET " + set_text + " WHERE run_id = :run_id"), fields)


def save_rejected(run_id: int, rejected: list) -> None:
    if not rejected:
        return
    rows = prepare_rejected_rows(run_id, rejected)
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO rejected_records (run_id, entity, record_id, reason, raw_record) " "VALUES (:run_id, :entity, :record_id, :reason, CAST(:raw_record AS JSONB))"), rows)


def folder_label(base_dir: Path, subfolder: str) -> str:
    return (base_dir.relative_to(BASE_DIR) / subfolder).as_posix()


def execute_run(run_id: int, load_type: str) -> str:
    started = datetime.now()
    run_date = started.date()
    subfolder = run_folder_name(run_date, run_id)
    update_run(run_id, status="RUNNING", started_at=started,
               raw_folder=folder_label(RAW_DATA_DIR, subfolder),
               processed_folder=folder_label(PROCESSED_DATA_DIR, subfolder),
               rejected_folder=folder_label(REJECTED_DATA_DIR, subfolder))
    logger.info("Run %s started", run_id)

    extracted_count = 0
    valid_count = 0
    rejected_count = 0
    totals = {"inserted": 0, "updated": 0, "unchanged": 0, "deleted": 0}
    error_message = None
    try:
        extracted, summary = extract_all(run_id, run_date)
        extracted_count = sum(item["count"] for item in summary.values())
        check_timeout(started)
        tables, rejected, counts = transform_all(extracted, run_id, run_date)
        valid_count = sum(item["valid"] for item in counts.values())
        rejected_count = len(rejected)
        check_timeout(started)
        totals = load_all(tables, load_type, run_id)
        status = "PARTIAL_SUCCESS" if rejected_count > 0 else "SUCCESS"
        try:
            save_rejected(run_id, rejected)
        except Exception as save_error:
            error_message = ("Data was saved, but the rejected records could not be saved " "to the database (" + type(save_error).__name__ + "). ""They are in the rejected folder of this run")
            logger.error("Run %s: %s", run_id, error_message)
    except Exception as error:
        status = "FAILED"
        known_error = isinstance(error, (ExtractError, PipelineTimeoutError, EmptySourceError))
        error_message = str(error) if known_error else type(error).__name__
        logger.error("Run %s failed: %s", run_id, error_message)

    ended = datetime.now()
    update_run(
        run_id,
        status=status,
        ended_at=ended,
        duration_seconds=round((ended - started).total_seconds(), 2),
        extracted_count=extracted_count,
        valid_count=valid_count,
        rejected_count=rejected_count,
        inserted_count=totals["inserted"],
        updated_count=totals["updated"],
        unchanged_count=totals["unchanged"], deleted_count=totals["deleted"], error_message=error_message,
    )
    logger.info("Run %s finished: %s", run_id, status)
    return status


def run_pipeline(run_id: int, load_type: str) -> str:
    with engine.connect() as lock_connection:
        if not try_lock(lock_connection):
            logger.error("Run %s could not start: another pipeline holds the lock", run_id)
            update_run(run_id, status="FAILED", ended_at=datetime.now(),
                       error_message="Another pipeline run holds the lock")
            return "FAILED"
        stop_signal = threading.Event()
        helper = threading.Thread(target=keep_beating, args=(run_id, stop_signal), daemon=True)
        try:
            beat(run_id)
            helper.start()
            return execute_run(run_id, load_type)
        finally:
            stop_signal.set()
            if helper.is_alive():
                helper.join()
            unlock(lock_connection)


def run_now(load_type: str = "INCREMENTAL") -> tuple[int, str]:
    run_id = create_run(load_type)
    status = run_pipeline(run_id, load_type)
    return run_id, status


if __name__ == "__main__":
    print(run_now())