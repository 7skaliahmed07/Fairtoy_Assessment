import csv
import io
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ..services import Service
from .deps import service
from . import schemas as s
from .errors import responses
from ..analytics.reports import get_analytics_reports

router = APIRouter(prefix="/api")
# FastAPI documents a 422 on any route with parameters; declaring it here swaps its default body for our envelope.
NOT_FOUND = responses(404, 422)
WRITE = responses(403, 404, 409, 422)


Svc = Depends(service)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/finishers")
def list_finishers(svc: Service = Svc) -> list[s.Finisher]:
    return svc.list_finishers()


@router.get("/finishers/{finisher_id}/summary", responses=NOT_FOUND)
def get_summary(finisher_id: str, svc: Service = Svc) -> s.ExposureSummary:
    return svc.summary(finisher_id)


@router.get("/finishers/{finisher_id}/action-plan", responses=NOT_FOUND)
def get_action_plan(finisher_id: str, svc: Service = Svc) -> s.ActionPlan:
    return svc.action_plan(finisher_id)


@router.get("/finishers/{finisher_id}/toys", responses=NOT_FOUND)
def list_toys(finisher_id: str, svc: Service = Svc) -> list[s.ToyRow]:
    return svc.list_toys(finisher_id)


@router.get("/finishers/{finisher_id}/toys/{toy_id}", responses=NOT_FOUND)
def get_toy(finisher_id: str, toy_id: str, svc: Service = Svc) -> s.ToyDetail:
    return svc.toy_detail(finisher_id, toy_id)


@router.get("/finishers/{finisher_id}/suppliers", responses=NOT_FOUND)
def list_suppliers(finisher_id: str, svc: Service = Svc) -> list[s.SupplierRow]:
    return svc.list_suppliers(finisher_id)


@router.get("/finishers/{finisher_id}/suppliers/{supplier_id}", responses=NOT_FOUND)
def get_supplier(finisher_id: str, supplier_id: str, svc: Service = Svc) -> s.SupplierDetail:
    return svc.supplier_detail(finisher_id, supplier_id)


@router.get("/finishers/{finisher_id}/suppliers/{supplier_id}/flag-preview", responses=NOT_FOUND)
def preview_flag(
    finisher_id: str, supplier_id: str, also: list[str] = Query(default=[]), svc: Service = Svc
) -> s.FlagPreview:
    return svc.flag_preview(finisher_id, supplier_id, also)


@router.get("/finishers/{finisher_id}/retailer-notice", responses=NOT_FOUND)
def get_retailer_notice(finisher_id: str, svc: Service = Svc) -> s.RetailerNotice:
    return svc.retailer_notice(finisher_id)


@router.get("/finishers/{finisher_id}/retailer-notice.csv", responses=NOT_FOUND, response_class=Response)
def get_retailer_notice_csv(finisher_id: str, svc: Service = Svc) -> Response:
    n = svc.retailer_notice(finisher_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["toy_id", "toy_name", "action", "units_per_year", "parts_to_check"])
    for action, toys in (("recall", n.recall), ("hold pending verification", n.hold)):
        for t in toys:
            w.writerow([t.toy_id, t.toy_name, action, t.units_per_year, "; ".join(t.parts_to_check)])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{finisher_id}-retailer-notice.csv"'})


@router.post("/suppliers/{supplier_id}/flag", status_code=201, responses=WRITE)
def flag_supplier(supplier_id: str, body: s.FlagCreate, svc: Service = Svc) -> s.FlagResult:
    return svc.flag(supplier_id, body)


@router.post("/suppliers/{supplier_id}/flag/verify", responses=WRITE)
def verify_flag(supplier_id: str, body: s.FlagVerify, svc: Service = Svc) -> s.FlagOut:
    return svc.verify(supplier_id, body)


@router.post("/suppliers/{supplier_id}/flag/clear", responses=WRITE)
def clear_flag(supplier_id: str, body: s.FlagClear, svc: Service = Svc) -> s.FlagOut:
    return svc.clear(supplier_id, body)

@router.get("/analytics/reports")
def get_analytics_report():
    return get_analytics_reports()