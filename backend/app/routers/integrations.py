"""Integration status, manual sync and sync history (admin only)."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..integrations.sync_service import registry, run_sync
from ..models import SyncRun, User
from ..rbac import admin_user

router = APIRouter(prefix="/api/integrations", tags=["integrations"])
BANNER = "Simulation Mode – Not Connected to a Real LMS"


def _run(r: SyncRun) -> dict:
    return {"id": r.id, "connector": r.connector, "mode": r.mode, "status": r.status, "fetched": r.fetched, "created": r.created_count,
            "updated": r.updated_count, "skipped": r.skipped_count, "error_count": len(r.errors or []), "triggered_by": r.triggered_by,
            "started_at": r.started_at.isoformat(timespec="minutes"), "finished_at": r.finished_at.isoformat(timespec="minutes") if r.finished_at else None}


@router.get("/status")
def status(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    reg = registry()
    out = []
    for key, c in reg.items():
        last = db.scalar(select(SyncRun).where(SyncRun.connector == c.name).order_by(SyncRun.id.desc()).limit(1))
        out.append({"key": key, **c.status(), "last_sync": _run(last) if last else None})
    return {"banner": BANNER, "real_lms_connected": False, "connectors": out,
            "sso_note": "Single sign-on (OIDC/SAML) is a separate authentication feature and is not part of data sync."}


@router.post("/{key}/sync")
def sync(key: str, request: Request, db: Session = Depends(get_db), actor: User = Depends(admin_user)):
    if key not in ("simulated", "real"):
        raise HTTPException(404, "Unknown connector. CSV files are loaded through the Data Import wizard.")
    if key not in registry():
        raise HTTPException(404, "The simulated LMS is switched off (ENABLE_SIMULATED_LMS=false).")
    c = registry()[key]
    run = run_sync(db, c, actor)
    audit.log(db, actor, "lms_sync", "integration", key, {"status": run.status, "fetched": run.fetched}, request.client.host if request.client else "")
    return {**_run(run), "errors": (run.errors or [])[:50], "banner": BANNER if c.mode == "simulation" else None}


@router.get("/history")
def history(db: Session = Depends(get_db), _: User = Depends(admin_user)):
    return [_run(r) for r in db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(50)).all()]


@router.get("/history/{rid}")
def run_detail(rid: int, db: Session = Depends(get_db), _: User = Depends(admin_user)):
    r = db.get(SyncRun, rid)
    if not r:
        raise HTTPException(404, "Sync run not found")
    return {**_run(r), "errors": (r.errors or [])[:200]}
