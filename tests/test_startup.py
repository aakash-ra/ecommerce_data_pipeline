from fastapi.testclient import TestClient
from sqlalchemy import text
from app import config
from app import main
from app.database import create_tables, engine
from app.main import app

SECRET = "very-secret-123"
KEY = "key-for-startup-test"


def make_database_old():
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE pipeline_runs DROP COLUMN deleted_count"))


def test_status_works_after_the_api_starts_on_an_old_database(monkeypatch):
    monkeypatch.setattr(config, "API_KEY", KEY)
    make_database_old()
    try:
        without_startup = TestClient(app, raise_server_exceptions=False)
        before = without_startup.get("/pipeline/status", headers={"X-API-Key": KEY})
        assert before.status_code == 500

        with TestClient(app) as started:
            after = started.get("/pipeline/status", headers={"X-API-Key": KEY})
        assert after.status_code == 200
        assert after.json() == {"message": "The pipeline has not run yet"}
    finally:
        create_tables()


def test_api_still_starts_when_the_tables_cannot_be_prepared(monkeypatch, caplog):
    def broken():
        raise RuntimeError("could not connect, password=" + SECRET)

    monkeypatch.setattr(main, "create_tables", broken)
    with TestClient(app) as started:
        assert started.get("/health").status_code == 200
    assert "RuntimeError" in caplog.text
    assert SECRET not in caplog.text