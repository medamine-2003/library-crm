import logging
import os
from typing import Any

from fastapi import FastAPI, Request, Response
import httpx
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger("notification-service")

PUBSUB_NAME = os.getenv("DAPR_PUBSUB_NAME", "pubsub")
OVERDUE_TOPIC = "item.overdue"
OVERDUE_ROUTE = "/events/overdue"

OVERDUE_ALERTS_TOTAL = Counter(
    "notification_service_overdue_alerts_total",
    "Total number of overdue item alert notifications processed",
)

app = FastAPI(title="Library CRM - Notification Service", version="1.0.0")


def get_dapr_base_url() -> str:
    dapr_port = os.getenv("DAPR_HTTP_PORT", "3500")
    return f"http://localhost:{dapr_port}/v1.0"


async def check_dapr_health() -> bool:
    async with httpx.AsyncClient(timeout=2.0) as client:
        response = await client.get(f"{get_dapr_base_url()}/healthz")
        return response.status_code == 204


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "notification-service"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/dapr/subscribe")
async def dapr_subscribe() -> list[dict[str, str]]:
    return [
        {
            "pubsubname": PUBSUB_NAME,
            "topic": OVERDUE_TOPIC,
            "route": OVERDUE_ROUTE,
        }
    ]


@app.post("/events/overdue")
async def handle_overdue_event(request: Request) -> dict[str, Any]:
    body = await request.json()
    event_data = body.get("data", body) if isinstance(body, dict) else {}

    loan_id = event_data.get("loan_id", "unknown")
    member_id = event_data.get("member_id", "unknown")
    book_title = event_data.get("book_title", "unknown")
    due_date = event_data.get("due_date", "unknown")

    logger.warning(
        "OVERDUE ALERT: loan_id=%s member_id=%s book_title=%s due_date=%s",
        loan_id,
        member_id,
        book_title,
        due_date,
    )
    OVERDUE_ALERTS_TOTAL.inc()

    return {
        "status": "SUCCESS",
        "loan_id": loan_id,
        "member_id": member_id,
    }
