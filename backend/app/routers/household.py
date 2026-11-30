"""Household financial picture endpoint."""

from fastapi import APIRouter

from ..services import household_service

router = APIRouter(prefix="/api/household", tags=["household"])


@router.get("")
def household():
    return household_service.get_household()
