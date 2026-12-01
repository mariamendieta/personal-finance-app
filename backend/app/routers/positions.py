"""Position-level API endpoints."""

from typing import Optional

from fastapi import APIRouter, Query

from ..services import positions_service

router = APIRouter(prefix="/api/positions", tags=["positions"])


@router.get("")
def positions(
    snapshot: str = Query(...),
    account: Optional[str] = None,
    bucket: Optional[str] = Query(None, description="Retirement, Taxable or Unknown"),
    account_type: Optional[str] = None,
    category: Optional[str] = None,
    q: Optional[str] = Query(None, description="Search ticker or description"),
):
    return positions_service.get_positions(snapshot, account, bucket, category, account_type, q)


@router.get("/concentration")
def concentration(snapshot: str = Query(...), top: int = Query(10, ge=1, le=50)):
    return positions_service.get_concentration(snapshot, top)


@router.get("/cash")
def cash_location(snapshot: str = Query(...)):
    return positions_service.get_cash_location(snapshot)
