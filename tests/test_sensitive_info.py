import re
import pytest
import requests
from app.config import BASE_DIR
from etl import extract

SECRET = "very-secret-123"
CODE_FOLDERS = ["app", "etl", "source_api"]
LITERAL_SECRET = re.compile(r"(password|passwd|secret|api_key|token)\w*\s*=\s*[\"'][^\"']+[\"']", re.IGNORECASE)

class ServerError:
    status_code = 500

@pytest.fixture(autouse=True)
def fast_settings(monkeypatch):
    monkeypatch.setattr(extract.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(extract, "MAX_RETRIES", 2)


def test_network_error_text_is_not_written_to_the_log(monkeypatch, caplog):
    def fake_get(url, params=None, timeout=None):
        raise requests.ConnectionError("failed for http://user:" + SECRET + "@host/products")

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)
    assert "ConnectionError" in caplog.text
    assert SECRET not in caplog.text


def test_our_own_extract_message_is_still_logged(monkeypatch, caplog):
    monkeypatch.setattr(extract.requests, "get", lambda url, params=None, timeout=None: ServerError())
    with pytest.raises(extract.ExtractError):
        extract.get_page("products", 0, 20)
    assert "Status 500 from products" in caplog.text


def test_no_password_or_key_is_written_in_the_code():
    found = []
    for folder in CODE_FOLDERS:
        for path in (BASE_DIR / folder).rglob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if LITERAL_SECRET.search(line):
                    found.append(path.name + ":" + str(number))
    assert found == []


def test_credentials_are_read_from_environment_variables():
    config_text = (BASE_DIR / "app" / "config.py").read_text(encoding="utf-8")
    for name in ["DB_USER", "DB_PASSWORD", "API_KEY"]:
        assert name + ' = os.getenv("' + name + '")' in config_text


def test_env_file_and_logs_are_ignored_by_git():
    lines = (BASE_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in lines
    assert "logs/" in lines