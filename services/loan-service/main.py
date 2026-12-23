from datetime import datetime, timedelta, timezone
import os
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response, status
import httpx
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

STATE_STORE_NAME = os.getenv("DAPR_STATE_STORE", "statestore")
PUBSUB_NAME = os.getenv("DAPR_PUBSUB_NAME", "pubsub")
OVERDUE_TOPIC = "item.overdue"

LOANS_CREATED_TOTAL = Counter(
    "loan_service_loans_created_total",
    "Total number of library loans created",
)
LOANS_RETURNED_TOTAL = Counter(
    "loan_service_loans_returned_total",
    "Total number of library loans returned",
)
LOANS_OVERDUE_FLAGGED_TOTAL = Counter(
    "loan_service_loans_overdue_flagged_total",
    "Total number of library loans flagged overdue",
)

app = FastAPI(title="Library CRM - Loan Service", version="1.0.0")


class LoanCreate(BaseModel):
    member_id: str = Field(..., min_length=1)
    book_isbn: str = Field(..., min_length=1)
    book_title: str = Field(..., min_length=1)
    due_date: str | None = None


class Loan(BaseModel):
    id: str
    member_id: str
    book_isbn: str
    book_title: str
    status: str
    checked_out_at: str
    due_date: str
    returned_at: str | None = None


def get_dapr_base_url() -> str:
    dapr_port = os.getenv("DAPR_HTTP_PORT", "3500")
    return f"http://localhost:{dapr_port}/v1.0"


def get_dapr_state_url() -> str:
    return f"{get_dapr_base_url()}/state/{STATE_STORE_NAME}"


def get_dapr_publish_url(topic: str) -> str:
    return f"{get_dapr_base_url()}/publish/{PUBSUB_NAME}/{topic}"


async def dapr_get_state(client: httpx.AsyncClient, key: str) -> Any | None:
    response = await client.get(f"{get_dapr_state_url()}/{key}")
    if response.status_code in (status.HTTP_204_NO_CONTENT, status.HTTP_404_NOT_FOUND):
        return None
    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Dapr state store error ({response.status_code})",
        )
    if not response.content:
        return None
    return response.json()


async def dapr_save_state(client: httpx.AsyncClient, key: str, value: dict[str, Any]) -> None:
    response = await client.post(
        get_dapr_state_url(),
        json=[{"key": key, "value": value}],
    )
    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to save state to Dapr ({response.status_code})",
        )


async def dapr_publish_event(
    client: httpx.AsyncClient, topic: str, event_data: dict[str, Any]
) -> None:
    response = await client.post(get_dapr_publish_url(topic), json=event_data)
    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to publish '{topic}' event to Dapr ({response.status_code})",
        )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "loan-service"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/loans", response_model=Loan, status_code=status.HTTP_201_CREATED)
async def create_loan(payload: LoanCreate) -> Loan:
    now = datetime.now(timezone.utc)
    due_date = payload.due_date or (now + timedelta(days=14)).date().isoformat()

    loan = Loan(
        id=str(uuid4()),
        member_id=payload.member_id,
        book_isbn=payload.book_isbn,
        book_title=payload.book_title,
        status="active",
        checked_out_at=now.isoformat(),
        due_date=due_date,
    )

    async with httpx.AsyncClient(timeout=5.0) as client:
        await dapr_save_state(client, f"loan:{loan.id}", loan.model_dump())

    LOANS_CREATED_TOTAL.inc()
    return loan


@app.post("/loans/{loan_id}/return", response_model=Loan)
async def return_loan(loan_id: str) -> Loan:
    async with httpx.AsyncClient(timeout=5.0) as client:
        data = await dapr_get_state(client, f"loan:{loan_id}")
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Loan '{loan_id}' not found",
            )

        loan = Loan(**data)
        loan.status = "returned"
        loan.returned_at = datetime.now(timezone.utc).isoformat()
        await dapr_save_state(client, f"loan:{loan.id}", loan.model_dump())

    LOANS_RETURNED_TOTAL.inc()
    return loan


@app.post("/loans/{loan_id}/flag-overdue", response_model=Loan)
async def flag_overdue(loan_id: str) -> Loan:
    async with httpx.AsyncClient(timeout=5.0) as client:
        data = await dapr_get_state(client, f"loan:{loan_id}")
        if not isinstance(data, dict):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Loan '{loan_id}' not found",
            )

        loan = Loan(**data)
        if loan.status == "returned":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Loan '{loan_id}' has already been returned",
            )

        loan.status = "overdue"
        await dapr_save_state(client, f"loan:{loan.id}", loan.model_dump())

        event_payload = {
            "loan_id": loan.id,
            "member_id": loan.member_id,
            "book_isbn": loan.book_isbn,
            "book_title": loan.book_title,
            "due_date": loan.due_date,
            "flagged_at": datetime.now(timezone.utc).isoformat(),
        }
        await dapr_publish_event(client, OVERDUE_TOPIC, event_payload)

    LOANS_OVERDUE_FLAGGED_TOTAL.inc()
    return loan
