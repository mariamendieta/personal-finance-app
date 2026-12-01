"""Portfolio API endpoints."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from ..services import portfolio_service, positions_service, target_service

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("/snapshots")
def snapshots():
    return portfolio_service.get_snapshots()


@router.get("/summary")
def summary(snapshot: str = Query(...)):
    return portfolio_service.get_summary(snapshot)


@router.get("/asset-allocation")
def asset_allocation(snapshot: str = Query(...)):
    return portfolio_service.get_asset_allocation(snapshot)


@router.get("/by-account")
def by_account(snapshot: str = Query(...)):
    return portfolio_service.get_by_account(snapshot)


@router.get("/retirement-vs-taxable")
def retirement_vs_taxable(snapshot: str = Query(...)):
    return portfolio_service.get_retirement_vs_taxable(snapshot)


@router.get("/compare")
def compare(current: str = Query(...), previous: str = Query(...)):
    return portfolio_service.get_comparison(current, previous)


@router.get("/drift")
def drift(snapshot: str = Query(...)):
    return target_service.get_drift(snapshot)


class TargetPayload(BaseModel):
    as_of: str
    source: str
    band_points: float = 5
    exclude: list[str] = []
    groups: dict[str, list[str]] = {}
    targets: dict[str, float]


@router.get("/target")
def get_target():
    return {"config": target_service.read_target(), "categories": positions_service.CATEGORIES}


@router.put("/target")
def put_target(payload: TargetPayload):
    try:
        return {"config": target_service.save_target(payload.model_dump())}
    except ValueError as e:
        raise HTTPException(status_code=422, detail=e.args[0])


@router.delete("/target")
def delete_target():
    return {"deleted": target_service.delete_target()}
