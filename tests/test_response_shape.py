import pytest
from etl import extract

class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def test_unexpected_response_shapes_are_rejected(monkeypatch):
    monkeypatch.setattr(extract, "MAX_RETRIES", 1)
    bad_replies = [["a", "list"], "text", {"products": "not a list", "total": 1}, {"products": [], "total": "7"}, {"products": []}]
    for reply in bad_replies:
        def fake_get(url, params=None, timeout=None):
            return FakeResponse(reply)

        monkeypatch.setattr(extract.requests, "get", fake_get)
        with pytest.raises(extract.ExtractError):
            extract.get_page("products", 0, 20)


def test_correct_response_shape_is_accepted(monkeypatch):
    reply = {"products": [{"id": 1}], "total": 1}
    monkeypatch.setattr(extract.requests, "get",lambda url, params=None, timeout=None: FakeResponse(reply))
    assert extract.get_page("products", 0, 20) == reply