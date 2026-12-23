import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from main import app  # noqa: E402

client = TestClient(app)


def _mock_response(status_code: int = 200, payload=None) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    if payload is None:
        resp.content = b""
        resp.json.return_value = None
    else:
        resp.content = json.dumps(payload).encode()
        resp.json.return_value = payload
    return resp


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "member-service"}


def test_metrics():
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "member_service_members_created_total" in res.text


def test_create_member_stores_state_in_dapr():
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(204, None)
    mock_http.post.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.post(
            "/members",
            json={"name": "Ada Lovelace", "email": "ada@library.org", "membership_tier": "gold"},
        )

    assert res.status_code == 201
    body = res.json()
    assert body["name"] == "Ada Lovelace"
    assert body["email"] == "ada@library.org"
    assert body["membership_tier"] == "gold"
    assert body["id"]

    mock_http.post.assert_awaited_once()
    url = mock_http.post.call_args.args[0]
    state_items = mock_http.post.call_args.kwargs["json"]
    assert url == "http://localhost:3500/v1.0/state/statestore"
    assert state_items[0]["key"] == f"member:{body['id']}"
    assert state_items[1]["key"] == "member:index"
    assert body["id"] in state_items[1]["value"]


def test_list_members():
    member_data = {
        "id": "m-1",
        "name": "Grace Hopper",
        "email": "grace@library.org",
        "membership_tier": "standard",
        "created_at": "2026-12-22T00:00:00+00:00",
    }
    mock_http = AsyncMock()
    mock_http.get.side_effect = [
        _mock_response(200, ["m-1"]),
        _mock_response(200, member_data),
    ]
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.get("/members")

    assert res.status_code == 200
    assert res.json() == [member_data]


def test_get_member_found():
    member_data = {
        "id": "m-42",
        "name": "Alan Turing",
        "email": "alan@library.org",
        "membership_tier": "standard",
        "created_at": "2026-12-22T00:00:00+00:00",
    }
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(200, member_data)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.get("/members/m-42")

    assert res.status_code == 200
    assert res.json() == member_data
    mock_http.get.assert_awaited_once_with(
        "http://localhost:3500/v1.0/state/statestore/member:m-42"
    )


def test_get_member_not_found():
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.get("/members/missing-id")

    assert res.status_code == 404
