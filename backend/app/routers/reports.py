"""CSV / PDF reports, scoped to the caller's permissions."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import audit, reports
from ..db import get_db
from ..models import User
from ..pdfmini import table_pdf
from ..rbac import staff_user
from .analytics import build_rows
from .management import list_mentors

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def catalogue(user: User = Depends(staff_user)):
    return [{"key": k, "title": t} for k, t in reports.REPORTS.items() if k != "mentor-workload" or user.role == "admin"]


@router.get("/{kind}.{fmt}")
def download(kind: str, fmt: str, request: Request, cohort_id: Optional[int] = None, course: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(staff_user)):
    if kind not in reports.REPORTS or fmt not in ("csv", "pdf"):
        raise HTTPException(404, "Unknown report")
    if kind == "mentor-workload" and user.role != "admin":
        raise HTTPException(403, "Admin access required")
    rows = build_rows(db, user, cohort_id, course)
    mentors = list_mentors(db, user) if kind == "mentor-workload" else None
    headers, data = reports.build(kind, rows, mentors)
    audit.log(db, user, "report_downloaded", "report", kind, {"format": fmt, "rows": len(data)}, request.client.host if request.client else "")
    name = f"{kind}-{date.today().isoformat()}.{fmt}"
    if fmt == "csv":
        return Response(reports.to_csv(headers, data), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})
    scope = "all students" if user.role == "admin" else f"students assigned to {user.full_name}"
    pdf = table_pdf(reports.REPORTS[kind], f"{scope} - generated {date.today().isoformat()}", headers,
                    [["" if v is None else v for v in r] for r in data], footer="Decision support only - not an automated decision")
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})
