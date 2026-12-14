import time
from sqlalchemy import text
from app.database import engine
from app.services.query_service import fetch_one
from etl import pipeline


def make_heartbeat_old():
    with engine.begin() as connection:
        connection.execute(text(
            "UPDATE pipeline_runs SET heartbeat_at = CURRENT_TIMESTAMP - INTERVAL '2 hours'"))


def heartbeat_is_fresh(run_id):
    row = fetch_one(
        "SELECT heartbeat_at > CURRENT_TIMESTAMP - INTERVAL '1 minute' AS fresh "
        "FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})
    return row["fresh"]


def test_beat_updates_the_heartbeat_time():
    run_id = pipeline.create_run("INCREMENTAL")
    make_heartbeat_old()
    assert heartbeat_is_fresh(run_id) is False
    pipeline.beat(run_id)
    assert heartbeat_is_fresh(run_id) is True


def test_heartbeat_is_written_when_the_run_starts(monkeypatch):
    seen = {}

    def check_run(run_id, load_type):
        seen["fresh"] = heartbeat_is_fresh(run_id)
        return "SUCCESS"

    monkeypatch.setattr(pipeline, "execute_run", check_run)
    run_id = pipeline.create_run("INCREMENTAL")
    make_heartbeat_old()
    pipeline.run_pipeline(run_id, "INCREMENTAL")
    assert seen["fresh"] is True


def test_heartbeat_is_written_while_a_long_run_is_working(monkeypatch):
    monkeypatch.setattr(pipeline, "HEARTBEAT_INTERVAL_SECONDS", 0.2)
    seen = {}

    def slow_run(run_id, load_type):
        make_heartbeat_old()
        time.sleep(1)
        seen["fresh"] = heartbeat_is_fresh(run_id)
        return "SUCCESS"

    monkeypatch.setattr(pipeline, "execute_run", slow_run)
    run_id = pipeline.create_run("INCREMENTAL")
    pipeline.run_pipeline(run_id, "INCREMENTAL")
    assert seen["fresh"] is True


def test_heartbeat_stops_when_the_run_ends(monkeypatch):
    monkeypatch.setattr(pipeline, "HEARTBEAT_INTERVAL_SECONDS", 0.2)
    monkeypatch.setattr(pipeline, "execute_run", lambda run_id, load_type: "SUCCESS")
    run_id = pipeline.create_run("INCREMENTAL")
    pipeline.run_pipeline(run_id, "INCREMENTAL")
    make_heartbeat_old()
    time.sleep(0.6)
    assert heartbeat_is_fresh(run_id) is False


def test_run_history_shows_the_heartbeat(client):
    run_id = pipeline.create_run("INCREMENTAL")
    detail = client.get("/pipeline/history/" + str(run_id)).json()
    assert detail["heartbeat_at"] is not None