import logging
from pathlib import Path
import sys
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from main import OVERDUE_ALERTS_TOTAL, app, check_dapr_health  # noqa: E402

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "notification-service"}


def test_metrics():
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "notification_service_overdue_alerts_total" in res.text


def test_dapr_subscribe():
    res = client.get("/dapr/subscribe")
    assert res.status_code == 200
    assert res.json() == [
        {
            "pubsubname": "pubsub",
            "topic": "item.overdue",
            "route": "/events/overdue",
        }
    ]


def test_overdue_event_logs_alert_and_increments_counter(caplog):
    before = OVERDUE_ALERTS_TOTAL._value.get()
    cloud_event = {
        "id": "evt-1",
        "topic": "item.overdue",
        "pubsubname": "pubsub",
        "data": {
            "loan_id": "loan-99",
            "member_id": "member-7",
            "book_title": "The Pragmatic Programmer",
            "due_date": "2026-12-10",
        },
    }

    with caplog.at_level(logging.WARNING, logger="notification-service"):
        res = client.post("/events/overdue", json=cloud_event)

    assert res.status_code == 200
    assert res.json() == {
        "status": "SUCCESS",
        "loan_id": "loan-99",
        "member_id": "member-7",
    }
    assert OVERDUE_ALERTS_TOTAL._value.get() == before + 1
    assert "OVERDUE ALERT" in caplog.text
    assert "loan-99" in caplog.text


def test_check_dapr_health_uses_configured_port():
    import asyncio

    mock_resp = MagicMock()
    mock_resp.status_code = 204
    mock_http = AsyncMock()
    mock_http.get.return_value = mock_resp
    mock_http.__aenter__.return_value = mock_http

    with patch.dict("os.environ", {"DAPR_HTTP_PORT": "3505"}):
        with patch("main.httpx.AsyncClient", return_value=mock_http):
            healthy = asyncio.run(check_dapr_health())

    assert healthy is True
    mock_http.get.assert_awaited_once_with("http://localhost:3505/v1.0/healthz")
