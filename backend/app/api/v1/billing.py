from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_client_ip, get_current_user
from app.models.auth import User
from app.schemas.billing import (
    BatchPayStatusRequest,
    BatchReadingsRequest,
    BatchReadingsResponse,
    BillAdjustRequest,
    BillRowOut,
    ClearMonthReadingsRequest,
    ClearMonthReadingsResponse,
    DashboardSummaryOut,
    MonthlySheetOut,
    PayStatusRequest,
)
from app.services.billing_service import (
    adjust_bill_row,
    batch_toggle_pay_status,
    batch_update_readings,
    clear_month_readings,
    compute_dashboard_summary,
    get_monthly_sheet,
    toggle_pay_status,
)

router = APIRouter(tags=["billing"])


@router.get("/bills", response_model=MonthlySheetOut)
def read_monthly_bills(
    building_id: int = Query(...),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    include_vacant: bool = Query(default=True),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MonthlySheetOut:
    return get_monthly_sheet(
        db,
        building_id=building_id,
        year=year,
        month=month,
        include_vacant=include_vacant,
    )


@router.post("/bills/batch-readings", response_model=BatchReadingsResponse)
def post_batch_readings(
    payload: BatchReadingsRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchReadingsResponse:
    return batch_update_readings(db, payload, current_user, get_client_ip(request))


@router.post("/bills/clear-readings", response_model=ClearMonthReadingsResponse)
def post_clear_month_readings(
    payload: ClearMonthReadingsRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClearMonthReadingsResponse:
    return clear_month_readings(db, payload, current_user, get_client_ip(request))


@router.post("/bills/adjust", response_model=BillRowOut)
def post_adjust_bill(
    payload: BillAdjustRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillRowOut:
    return adjust_bill_row(db, payload, current_user, get_client_ip(request))


@router.post("/bills/pay-status", response_model=BillRowOut)
def post_pay_status(
    payload: PayStatusRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BillRowOut:
    return toggle_pay_status(db, payload, current_user, get_client_ip(request))


@router.post("/bills/batch-pay-status", response_model=list[BillRowOut])
def post_batch_pay_status(
    payload: BatchPayStatusRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BillRowOut]:
    return batch_toggle_pay_status(db, payload, current_user, get_client_ip(request))


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def read_dashboard_summary(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    building_id: int | None = Query(default=None),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardSummaryOut:
    return compute_dashboard_summary(db, year=year, month=month, building_id=building_id)
