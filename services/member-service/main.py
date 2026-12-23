from datetime import datetime, timezone
import os
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Response, status
import httpx
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from pydantic import BaseModel, Field

STATE_STORE_NAME = os.getenv("DAPR_STATE_STORE", "statestore")
MEMBER_INDEX_KEY = "member:index"

MEMBERS_CREATED_TOTAL = Counter(
    "member_service_members_created_total",
    "Total number of library members created",
)

app = FastAPI(title="Library CRM - Member Service", version="1.0.0")


class MemberCreate(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    membership_tier: str = Field(default="standard")


class Member(MemberCreate):
    id: str
    created_at: str


def get_dapr_state_url() -> str:
    dapr_port = os.getenv("DAPR_HTTP_PORT", "3500")
    return f"http://localhost:{dapr_port}/v1.0/state/{STATE_STORE_NAME}"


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


async def dapr_save_state(client: httpx.AsyncClient, items: list[dict[str, Any]]) -> None:
    response = await client.post(get_dapr_state_url(), json=items)
    if response.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to save state to Dapr ({response.status_code})",
        )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "member-service"}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/members", response_model=Member, status_code=status.HTTP_201_CREATED)
async def create_member(payload: MemberCreate) -> Member:
    member = Member(
        id=str(uuid4()),
        name=payload.name,
        email=payload.email,
        membership_tier=payload.membership_tier,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    async with httpx.AsyncClient(timeout=5.0) as client:
        existing_index = await dapr_get_state(client, MEMBER_INDEX_KEY)
        member_ids: list[str] = existing_index if isinstance(existing_index, list) else []
        if member.id not in member_ids:
            member_ids.append(member.id)

        await dapr_save_state(
            client,
            [
                {"key": f"member:{member.id}", "value": member.model_dump()},
                {"key": MEMBER_INDEX_KEY, "value": member_ids},
            ],
        )

    MEMBERS_CREATED_TOTAL.inc()
    return member


@app.get("/members", response_model=list[Member])
async def list_members() -> list[Member]:
    async with httpx.AsyncClient(timeout=5.0) as client:
        index = await dapr_get_state(client, MEMBER_INDEX_KEY)
        member_ids: list[str] = index if isinstance(index, list) else []
        members: list[Member] = []
        for member_id in member_ids:
            data = await dapr_get_state(client, f"member:{member_id}")
            if isinstance(data, dict):
                members.append(Member(**data))
    return members


@app.get("/members/{member_id}", response_model=Member)
async def get_member(member_id: str) -> Member:
    async with httpx.AsyncClient(timeout=5.0) as client:
        data = await dapr_get_state(client, f"member:{member_id}")

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Member '{member_id}' not found",
        )
    return Member(**data)
