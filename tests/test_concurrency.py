import pytest
from sqlalchemy import text
from app.database import engine
from app.services.query_service import fetch_one
from etl import pipeline

def get_run(run_id):
    return fetch_one("SELECT * FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})


def hold_lock():
    connection = engine.connect()
    connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": pipeline.PIPELINE_LOCK_KEY})
    connection.commit()
    return connection


def release_lock(connection):
    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": pipeline.PIPELINE_LOCK_KEY})
    connection.commit()
    connection.close()


def lock_is_free():
    with engine.connect() as connection:
        got_lock = connection.execute(text("SELECT pg_try_advisory_lock(:key)"), {"key": pipeline.PIPELINE_LOCK_KEY}).scalar()
        if got_lock:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": pipeline.PIPELINE_LOCK_KEY})
        connection.commit()
    return got_lock


def must_not_run(run_id, load_type):
    raise AssertionError("the run must not start")


def test_long_running_run_is_not_marked_failed():
    run_id = pipeline.create_run("INCREMENTAL")
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET status = 'RUNNING', created_at = CURRENT_TIMESTAMP - INTERVAL '2 hours'"))
    with pytest.raises(pipeline.AlreadyRunningError):
        pipeline.create_run("INCREMENTAL")
    assert get_run(run_id)["status"] == "RUNNING"


def test_run_whose_pipeline_holds_the_lock_is_left_alone():
    run_id = pipeline.create_run("INCREMENTAL")
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET status = 'RUNNING', heartbeat_at = CURRENT_TIMESTAMP - INTERVAL '2 hours'"))
    lock_connection = hold_lock()
    try:
        with pytest.raises(pipeline.AlreadyRunningError):
            pipeline.create_run("INCREMENTAL")
        assert get_run(run_id)["status"] == "RUNNING"
    finally:
        release_lock(lock_connection)
    new_id = pipeline.create_run("INCREMENTAL")
    assert new_id != run_id
    assert get_run(run_id)["status"] == "FAILED"


def test_run_cannot_start_while_the_lock_is_held(monkeypatch):
    monkeypatch.setattr(pipeline, "execute_run", must_not_run)
    run_id = pipeline.create_run("INCREMENTAL")
    lock_connection = hold_lock()
    try:
        status = pipeline.run_pipeline(run_id, "INCREMENTAL")
    finally:
        release_lock(lock_connection)
    row = get_run(run_id)
    assert status == "FAILED"
    assert row["status"] == "FAILED"
    assert "lock" in row["error_message"]


def test_lock_is_released_after_the_run(monkeypatch):
    monkeypatch.setattr(pipeline, "execute_run", lambda run_id, load_type: "SUCCESS")
    run_id = pipeline.create_run("INCREMENTAL")
    assert pipeline.run_pipeline(run_id, "INCREMENTAL") == "SUCCESS"
    assert lock_is_free()


def test_lock_is_released_when_the_run_crashes(monkeypatch):
    def crash(run_id, load_type):
        raise RuntimeError("boom")

    monkeypatch.setattr(pipeline, "execute_run", crash)
    run_id = pipeline.create_run("INCREMENTAL")
    with pytest.raises(RuntimeError):
        pipeline.run_pipeline(run_id, "INCREMENTAL")
    assert lock_is_free()