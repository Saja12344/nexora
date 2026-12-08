from __future__ import annotations

from pathlib import Path
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import hash_password, require_roles
from ..config import BASE_DIR, settings
from ..db import get_db
from ..models import Department, ImportBatch, User
from ..seed import clear_performance_data, seed
from ..services import importer
from .auth_routes import user_out

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin_only = require_roles("admin")
SAMPLE_DIR = BASE_DIR / "sample_data"


# --------------------------------------------------------------------------- import


def _preview(db: Session, up: importer.PendingUpload, mapping: dict) -> dict:
    result = importer.validate(db, up.frame, mapping)
    return {
        "token": up.token, "filename": up.filename, "columns": list(up.frame.columns), "mapping": mapping,
        "fields": [{"key": k, "label": v["label"], "required": v["required"]} for k, v in importer.FIELDS.items()],
        "raw_preview": up.frame.head(8).astype(str).replace({"nan": "", "None": ""}).to_dict("records"),
        "preview": result["rows"][:25], "issues": result["issues"][:500], "issues_truncated": len(result["issues"]) > 500,
        "summary": result["summary"],
    }


@router.post("/import/upload")
async def upload(file: UploadFile = File(...), sheet: str | None = Form(None), user: User = Depends(admin_only),
                 db: Session = Depends(get_db)):
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB")
    try:
        frame = importer.parse_file(file.filename or "", content, sheet)
    except importer.ImportError_ as exc:
        raise HTTPException(422, str(exc)) from None
    token = importer.store_upload(file.filename or "upload", frame, user.id)
    up = importer.get_upload(token, user.id)
    return _preview(db, up, importer.suggest_mapping(list(frame.columns)))


class MappingIn(BaseModel):
    token: str
    mapping: dict[str, str | None]
    skip_invalid: bool = True


def _clean_mapping(mapping: dict[str, str | None]) -> dict[str, str | None]:
    unknown = set(mapping) - set(importer.FIELDS)
    if unknown:
        raise HTTPException(422, f"Unknown fields: {', '.join(sorted(unknown))}")
    used = [c for c in mapping.values() if c]
    if len(used) != len(set(used)):
        raise HTTPException(422, "Each column can be mapped to only one field")
    return {k: (mapping.get(k) or None) for k in importer.FIELDS}


@router.post("/import/validate")
def revalidate(body: MappingIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    try:
        up = importer.get_upload(body.token, user.id)
        return _preview(db, up, _clean_mapping(body.mapping))
    except importer.ImportError_ as exc:
        raise HTTPException(422, str(exc)) from None


@router.post("/import/commit")
def commit(body: MappingIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    mapping = _clean_mapping(body.mapping)
    try:
        up = importer.get_upload(body.token, user.id)
        result = importer.validate(db, up.frame, mapping)
    except importer.ImportError_ as exc:
        raise HTTPException(422, str(exc)) from None
    s = result["summary"]
    if any(i["code"] == "unmapped_required" for i in result["issues"]):
        raise HTTPException(422, "Map all required fields before importing")
    if s["errors"] and not body.skip_invalid:
        raise HTTPException(422, f"{s['errors']} validation error(s). Fix them or choose to skip invalid rows.")
    valid = [r for r in result["rows"] if r["valid"]]
    if not valid:
        raise HTTPException(422, "No valid rows to import")
    batch = ImportBatch(filename=up.filename, user_id=user.id, rows_total=s["total_rows"], mapping=mapping)
    db.add(batch)
    db.flush()
    try:
        counts = importer.apply_flat_frame(db, pd.DataFrame(valid), source="import", batch_id=batch.id)
    except Exception:
        db.rollback()
        raise HTTPException(500, "Import failed; no changes were saved.") from None
    batch.rows_created, batch.rows_updated = counts["created"], counts["updated"]
    batch.rows_skipped = s["total_rows"] - len(valid)
    db.commit()
    importer.drop_upload(body.token)
    return {"batch_id": batch.id, "created": counts["created"], "updated": counts["updated"],
            "skipped": batch.rows_skipped, "totals": importer.counts(db)}


@router.get("/import/batches")
def batches(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.execute(select(ImportBatch).order_by(ImportBatch.created_at.desc()).limit(30)).scalars().all()
    return [{"id": b.id, "filename": b.filename, "created_at": b.created_at.isoformat(), "rows_total": b.rows_total,
             "created": b.rows_created, "updated": b.rows_updated, "skipped": b.rows_skipped} for b in rows]


@router.get("/import/template")
def template(_: User = Depends(admin_only)):
    header = ",".join(importer.FIELDS)
    example = "EMP-101,Sample Person,Sales,Account Executive,,Closed revenue,,SAR,0.6,higher,SAL-G1,2026-11,400000,385000"
    return Response(f"{header}\n{example}\n", media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="nexora_import_template.csv"'})


SAMPLES = {"performance-csv": "nexora_sample_performance.csv", "performance-xlsx": "nexora_sample_performance.xlsx",
           "errors-csv": "nexora_sample_with_errors.csv"}


@router.get("/import/samples/{name}")
def sample_file(name: str, _: User = Depends(admin_only)):
    fname = SAMPLES.get(name)
    path: Path | None = SAMPLE_DIR / fname if fname else None
    if path is None or not path.exists():
        raise HTTPException(404, "Sample not found")
    return FileResponse(path, filename=fname)


# --------------------------------------------------------------------------- data management


@router.get("/stats")
def stats(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return importer.counts(db)


@router.post("/data/reset-demo")
def reset_demo(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    seed(db, force=True)
    return {"ok": True, "totals": importer.counts(db),
            "note": "Demo data restored. User accounts were reset to the demo accounts."}


@router.post("/data/clear-performance")
def clear_performance(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    clear_performance_data(db)
    return {"ok": True, "totals": importer.counts(db),
            "note": "Employees, individual goals and records removed. Departments, organization/department goals and users kept."}


# --------------------------------------------------------------------------- users


@router.get("/users")
def users(_: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.execute(select(User).order_by(User.role, User.email)).scalars()]


class UserIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    role: Literal["admin", "manager", "executive"]
    department_id: int | None = None
    password: str = Field(min_length=10, max_length=200)


@router.post("/users", status_code=201)
def create_user(body: UserIn, _: User = Depends(admin_only), db: Session = Depends(get_db)):
    if db.execute(select(User.id).where(func.lower(User.email) == body.email.lower())).first():
        raise HTTPException(409, "A user with this email already exists")
    if body.role == "manager" and body.department_id is None:
        raise HTTPException(422, "Managers must be assigned to a department")
    if body.department_id is not None and db.get(Department, body.department_id) is None:
        raise HTTPException(422, "Department not found")
    u = User(email=body.email.lower(), name=body.name, role=body.role,
             department_id=body.department_id if body.role == "manager" else None,
             password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    return user_out(u)


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, me: User = Depends(admin_only), db: Session = Depends(get_db)):
    if user_id == me.id:
        raise HTTPException(422, "You cannot delete your own account")
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "User not found")
    db.delete(u)
    db.commit()
    return Response(status_code=204)
