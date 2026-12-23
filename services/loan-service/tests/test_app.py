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
    assert res.json() == {"status": "ok", "service": "loan-service"}


def test_metrics():
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "loan_service_loans_created_total" in res.text
    assert "loan_service_loans_overdue_flagged_total" in res.text


def test_create_loan():
    mock_http = AsyncMock()
    mock_http.post.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.post(
            "/loans",
            json={
                "member_id": "m-1",
                "book_isbn": "978-0132350884",
                "book_title": "Clean Code",
                "due_date": "2027-01-05",
            },
        )

    assert res.status_code == 201
    body = res.json()
    assert body["member_id"] == "m-1"
    assert body["status"] == "active"
    assert body["due_date"] == "2027-01-05"
    mock_http.post.assert_awaited_once()
    assert mock_http.post.call_args.args[0] == "http://localhost:3500/v1.0/state/statestore"


def test_return_loan():
    existing_loan = {
        "id": "loan-1",
        "member_id": "m-1",
        "book_isbn": "978-0132350884",
        "book_title": "Clean Code",
        "status": "active",
        "checked_out_at": "2026-12-22T00:00:00+00:00",
        "due_date": "2027-01-05",
        "returned_at": None,
    }
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(200, existing_loan)
    mock_http.post.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.post("/loans/loan-1/return")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "returned"
    assert body["returned_at"] is not None


def test_flag_overdue_updates_state_and_publishes_event():
    existing_loan = {
        "id": "loan-2",
        "member_id": "m-2",
        "book_isbn": "978-0201633610",
        "book_title": "Design Patterns",
        "status": "active",
        "checked_out_at": "2026-12-01T00:00:00+00:00",
        "due_date": "2026-12-15",
        "returned_at": None,
    }
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(200, existing_loan)
    mock_http.post.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.post("/loans/loan-2/flag-overdue")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "overdue"

    assert mock_http.post.await_count == 2
    state_call = mock_http.post.call_args_list[0]
    publish_call = mock_http.post.call_args_list[1]
    assert state_call.args[0] == "http://localhost:3500/v1.0/state/statestore"
    assert publish_call.args[0] == "http://localhost:3500/v1.0/publish/pubsub/item.overdue"
    assert publish_call.kwargs["json"]["loan_id"] == "loan-2"
    assert publish_call.kwargs["json"]["member_id"] == "m-2"


def test_flag_overdue_not_found():
    mock_http = AsyncMock()
    mock_http.get.return_value = _mock_response(204, None)
    mock_http.__aenter__.return_value = mock_http

    with patch("main.httpx.AsyncClient", return_value=mock_http):
        res = client.post("/loans/missing-loan/flag-overdue")

    assert res.status_code == 404
