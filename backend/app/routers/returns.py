"""Returns API endpoints."""

from typing import Optional

from fastapi import APIRouter, Query

from ..services import returns_service

router = APIRouter(prefix="/api/returns", tags=["returns"])


@router.get("")
def returns(window: str = Query("ytd", pattern="^(ytd|prev|all)$"), end: Optional[str] = None):
    return returns_service.get_returns(window, end)
