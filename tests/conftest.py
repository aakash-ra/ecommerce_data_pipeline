import os
import pytest
from dotenv import load_dotenv

load_dotenv()

TEST_DB_NAME = os.getenv("TEST_DB_NAME")
if not TEST_DB_NAME or "test" not in TEST_DB_NAME:
    raise RuntimeError("Set TEST_DB_NAME in .env to a database name containing 'test'")
os.environ["DB_NAME"] = TEST_DB_NAME

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.database import create_tables, engine
from app.main import app


def check_test_database():
    if "test" not in str(engine.url.database):
        raise RuntimeError("Refusing to run tests on database " + str(engine.url.database))


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    check_test_database()
    create_tables()


@pytest.fixture(autouse=True)
def clean_database():
    check_test_database()
    with engine.begin() as connection:
        connection.execute(text(
            "TRUNCATE TABLE rejected_records, pipeline_runs, cart_items, carts, "
            "customers, products RESTART IDENTITY CASCADE"))


@pytest.fixture
def client():
    return TestClient(app)