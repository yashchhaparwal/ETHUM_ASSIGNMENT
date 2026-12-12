"""Shapes of the JSON the API receives and returns (Pydantic models)."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response body of GET /health."""

    status: str
