from __future__ import annotations

import pytest

from app.instagram import GraphError, InstagramClient


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        return FakeResponse(self.payloads.pop(0))


def test_search_hashtag_returns_first_id():
    session = FakeSession([{"data": [{"id": "17873440459141021"}]}])
    client = InstagramClient("42", "token", session=session)

    assert client.search_hashtag("bondalembeachclub") == "17873440459141021"
    url, params = session.calls[0]
    assert url.endswith("/v24.0/ig_hashtag_search")
    assert params["q"] == "bondalembeachclub"
    assert params["user_id"] == "42"


def test_recent_media_requests_all_fields():
    node = {"id": "1", "media_type": "IMAGE"}
    session = FakeSession([{"data": [node]}])
    client = InstagramClient("42", "token", session=session)

    assert client.recent_media("hashtag-id") == [node]
    url, params = session.calls[0]
    assert url.endswith("/v24.0/hashtag-id/recent_media")
    assert "media_url" in params["fields"]
    assert "children" in params["fields"]
    assert params["limit"] == 50


def test_graph_error_is_parsed():
    session = FakeSession(
        [
            {
                "error": {
                    "message": "Invalid OAuth access token.",
                    "code": 190,
                    "error_subcode": 463,
                    "fbtrace_id": "abc",
                }
            }
        ]
    )
    client = InstagramClient("42", "token", session=session)

    with pytest.raises(GraphError) as excinfo:
        client.search_hashtag("tag")

    assert excinfo.value.code == 190
    assert excinfo.value.subcode == 463
    assert excinfo.value.is_auth_error is True


def test_non_json_response_raises_graph_error():
    class BrokenResponse:
        status_code = 502

        def json(self):
            raise ValueError("not json")

    class BrokenSession:
        def get(self, url, params=None, timeout=None):
            return BrokenResponse()

    client = InstagramClient("42", "token", session=BrokenSession())

    with pytest.raises(GraphError):
        client.recent_media("hashtag-id")


def test_refresh_access_token():
    session = FakeSession(
        [{"access_token": "new-token", "token_type": "bearer", "expires_in": 5184000}]
    )
    client = InstagramClient("42", "old-token", session=session)

    token, expires_in = client.refresh_long_lived_token()

    assert token == "new-token"
    assert expires_in == 5184000
    _, params = session.calls[0]
    assert params["grant_type"] == "ig_refresh_token"
