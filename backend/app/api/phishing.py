"""Small opt-in investigations. Stateless, no public history or risk overrides."""

from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.phishing.investigations import request_graph

router = APIRouter(prefix="/api/v1/phishing")
URLText = Annotated[str, StringConstraints(min_length=1, max_length=2048)]


class GraphRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    urls: list[URLText] = Field(min_length=1, max_length=10, repr=False)


@router.post("/graph")
async def graph(payload: GraphRequest) -> dict[str, Any]:
    return request_graph(payload.urls)
