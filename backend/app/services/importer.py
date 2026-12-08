"""Excel/CSV import pipeline: parse -> map columns -> validate -> preview -> commit.

Each upload is held in memory under a short-lived token between preview and commit, so
the user can adjust the column mapping and re-validate without re-uploading.
"""
from __future__ import annotations

import io
import re
import secrets
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Department, Employee, Goal, PerformanceRecord

ALLOWED_EXTENSIONS = (".csv", ".xlsx", ".xls")
MAX_ROWS = 50_000
UPLOAD_TTL_SECONDS = 30 * 60

# System fields. ``required`` fields must be mapped and non-empty on every row.
FIELDS: dict[str, dict] = {
    "employee_id": {"required": True, "label": "Employee ID",
                    "synonyms": ["employee id", "emp id", "employee code", "staff id", "id", "رقم الموظف", "الرقم الوظيفي"]},
    "employee_name": {"required": True, "label": "Employee name",
                      "synonyms": ["employee name", "name", "full name", "employee", "اسم الموظف", "الموظف", "الاسم"]},
    "department": {"required": True, "label": "Department",
                   "synonyms": ["department", "dept", "team", "division", "القسم", "الإدارة", "الادارة"]},
    "job_title": {"required": False, "label": "Job title",
                  "synonyms": ["job title", "title", "position", "role", "المسمى الوظيفي", "الوظيفة"]},
    "goal_code": {"required": False, "label": "Goal code",
                  "synonyms": ["goal code", "goal id", "kpi code", "kpi id", "رمز الهدف"]},
    "goal_name": {"required": True, "label": "Goal / KPI name",
                  "synonyms": ["goal name", "goal", "kpi", "kpi name", "objective", "metric", "اسم الهدف", "المؤشر", "الهدف الفردي"]},
    "goal_name_ar": {"required": False, "label": "Goal name (Arabic)", "synonyms": ["goal name ar", "اسم الهدف بالعربية"]},
    "unit": {"required": False, "label": "Unit", "synonyms": ["unit", "uom", "measure", "الوحدة"]},
    "weight": {"required": False, "label": "Weight", "synonyms": ["weight", "weighting", "الوزن"]},
    "direction": {"required": False, "label": "Direction (higher/lower)",
                  "synonyms": ["direction", "polarity", "better", "الاتجاه"]},
    "department_goal_code": {"required": False, "label": "Department goal code",
                             "synonyms": ["department goal code", "parent goal", "parent goal code", "dept goal",
                                          "رمز هدف القسم"]},
    "period": {"required": True, "label": "Period (month)",
               "synonyms": ["period", "month", "date", "reporting period", "الفترة", "الشهر"]},
    "target": {"required": True, "label": "Target",
               "synonyms": ["target", "goal value", "plan", "planned", "المستهدف", "الهدف", "القيمة المستهدفة"]},
    "actual": {"required": True, "label": "Actual",
               "synonyms": ["actual", "achieved", "achievement", "result", "actual value", "المحقق", "الفعلي", "الإنجاز"]},
}


class ImportError_(ValueError):
    """Raised for file-level problems (unreadable, wrong type, empty)."""


@dataclass
class PendingUpload:
    token: str
    filename: str
    frame: pd.DataFrame
    user_id: int
    created: float = field(default_factory=time.time)


_PENDING: dict[str, PendingUpload] = {}


def _purge() -> None:
    now = time.time()
    for k in [k for k, v in _PENDING.items() if now - v.created > UPLOAD_TTL_SECONDS]:
        _PENDING.pop(k, None)


def store_upload(filename: str, frame: pd.DataFrame, user_id: int) -> str:
    _purge()
    token = secrets.token_urlsafe(18)
    _PENDING[token] = PendingUpload(token, filename, frame, user_id)
    return token


def get_upload(token: str, user_id: int) -> PendingUpload:
    _purge()
    up = _PENDING.get(token)
    if up is None or up.user_id != user_id:
        raise ImportError_("Upload not found or expired. Please upload the file again.")
    return up


def drop_upload(token: str) -> None:
    _PENDING.pop(token, None)


# --------------------------------------------------------------------------- parsing


def parse_file(filename: str, content: bytes, sheet: str | None = None) -> pd.DataFrame:
    name = (filename or "").lower()
    if not name.endswith(ALLOWED_EXTENSIONS):
        raise ImportError_("Unsupported file type. Upload a .csv or .xlsx file.")
    if not content:
        raise ImportError_("The uploaded file is empty.")
    try:
        if name.endswith(".csv"):
            text = None
            for enc in ("utf-8-sig", "cp1256", "latin-1"):
                try:
                    text = content.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False, sep=None, engine="python")
        else:
            df = pd.read_excel(io.BytesIO(content), sheet_name=sheet or 0, dtype=object)
    except ImportError_:
        raise
    except Exception as exc:  # pandas raises many types for malformed files
        raise ImportError_(f"Could not read the file: {exc}") from exc
    df = df.dropna(how="all")
    df.columns = [str(c).strip() for c in df.columns]
    if df.empty or len(df.columns) == 0:
        raise ImportError_("The file contains no data rows.")
    if len(df) > MAX_ROWS:
        raise ImportError_(f"The file has {len(df)} rows; the maximum is {MAX_ROWS}.")
    if len(set(df.columns)) != len(df.columns):
        raise ImportError_("The file has duplicate column headers. Make each header unique.")
    return df.reset_index(drop=True)


# --------------------------------------------------------------------------- mapping


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    s = re.sub(r"[_\-./]+", " ", s)
    return re.sub(r"\s+", " ", s)


def suggest_mapping(columns: list[str]) -> dict[str, str | None]:
    """Map system field -> source column using exact field names and synonyms."""
    norm_cols = {_norm(c): c for c in columns}
    mapping: dict[str, str | None] = {}
    taken: set[str] = set()
    for fname, meta in FIELDS.items():
        candidates = [_norm(fname)] + [_norm(s) for s in meta["synonyms"]]
        hit = next((norm_cols[c] for c in candidates if c in norm_cols and norm_cols[c] not in taken), None)
        mapping[fname] = hit
        if hit:
            taken.add(hit)
    return mapping


# --------------------------------------------------------------------------- validation

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def parse_period(value) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (datetime, pd.Timestamp)):
        return f"{value.year:04d}-{value.month:02d}"
    s = str(value).strip()
    if not s:
        return None
    for pat, order in ((r"^(\d{4})[-/.](\d{1,2})(?:[-/.]\d{1,2})?(?:[ T].*)?$", "ym"), (r"^(\d{1,2})[-/.](\d{4})$", "my")):
        m = re.match(pat, s)
        if m:
            y, mo = (int(m.group(1)), int(m.group(2))) if order == "ym" else (int(m.group(2)), int(m.group(1)))
            return f"{y:04d}-{mo:02d}" if 1 <= mo <= 12 and 2000 <= y <= 2100 else None
    m = re.match(r"^([A-Za-z]{3,9})[\s\-/,]+(\d{4})$", s)
    if m and m.group(1)[:3].lower() in _MONTHS:
        return f"{int(m.group(2)):04d}-{_MONTHS[m.group(1)[:3].lower()]:02d}"
    return None


def parse_number(value) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace("٬", "").replace(",", "").replace("%", "")
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")).replace("٫", ".")
    s = re.sub(r"(?i)^(sar|usd|\$|ر\.س)\s*|\s*(sar|usd|ر\.س)$", "", s)
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == ""


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").upper()[:24] or "GOAL"


def validate(db: Session, df: pd.DataFrame, mapping: dict[str, str | None]) -> dict:
    """Validate a raw frame against a mapping. Returns normalized rows, issues and a summary."""
    issues: list[dict] = []
    unknown_cols = [c for c in mapping.values() if c and c not in df.columns]
    if unknown_cols:
        raise ImportError_(f"Mapped columns not in file: {', '.join(unknown_cols)}")
    missing_required = [f for f, meta in FIELDS.items() if meta["required"] and not mapping.get(f)]
    for f in missing_required:
        issues.append({"row": None, "field": f, "severity": "error", "code": "unmapped_required",
                       "message": f"Required field '{FIELDS[f]['label']}' is not mapped to any column."})
    if missing_required:
        return {"rows": [], "issues": issues, "summary": _summary(len(df), [], issues)}

    known_depts = {d.name.lower(): d for d in db.execute(select(Department)).scalars()}
    known_depts.update({d.code.lower(): d for d in known_depts.values()})
    dept_goal_codes = set(db.execute(select(Goal.code).where(Goal.level == "department")).scalars())
    existing = {(c, p) for c, p in db.execute(
        select(Goal.code, PerformanceRecord.period).join(PerformanceRecord, PerformanceRecord.goal_id == Goal.id))}

    rows: list[dict] = []
    seen: dict[tuple, int] = {}
    emp_identity: dict[str, tuple] = {}
    new_depts: set[str] = set()
    for idx, raw in df.iterrows():
        line = int(idx) + 2  # header is line 1 in the spreadsheet
        get = lambda f: raw[mapping[f]] if mapping.get(f) else None  # noqa: E731
        row_errors: list[dict] = []

        def err(field_: str, code: str, msg: str, severity: str = "error") -> None:
            (row_errors if severity == "error" else issues).append(
                {"row": line, "field": field_, "column": mapping.get(field_), "severity": severity, "code": code,
                 "message": msg})

        for f, meta in FIELDS.items():
            if meta["required"] and _blank(get(f)):
                err(f, "missing_value", f"Missing value for '{meta['label']}'.")
        target, actual = parse_number(get("target")), parse_number(get("actual"))
        for f, val in (("target", target), ("actual", actual)):
            if not _blank(get(f)) and val is None:
                err(f, "not_a_number", f"'{get(f)}' is not a valid number.")
            elif val is not None and val < 0:
                err(f, "negative_value", f"{FIELDS[f]['label']} cannot be negative ({val:g}).")
        period = parse_period(get("period"))
        if not _blank(get("period")) and period is None:
            err("period", "invalid_period", f"'{get('period')}' is not a recognised month (use YYYY-MM).")
        weight = 1.0
        if not _blank(get("weight")):
            w = parse_number(get("weight"))
            if w is None or w <= 0:
                err("weight", "invalid_weight", f"Weight must be a positive number (got '{get('weight')}').")
            else:
                weight = w
        direction = "higher"
        if not _blank(get("direction")):
            d = str(get("direction")).strip().lower()
            if d in ("higher", "high", "up", "max", "أعلى", "اعلى"):
                direction = "higher"
            elif d in ("lower", "low", "down", "min", "أقل", "اقل"):
                direction = "lower"
            else:
                err("direction", "invalid_direction", f"Direction must be 'higher' or 'lower' (got '{get('direction')}').")
        if target == 0 and direction == "higher":
            err("target", "zero_target", "Target is 0; achievement cannot be calculated for this row.", "warning")

        emp_id = str(get("employee_id")).strip() if not _blank(get("employee_id")) else ""
        emp_name = str(get("employee_name")).strip() if not _blank(get("employee_name")) else ""
        dept = str(get("department")).strip() if not _blank(get("department")) else ""
        goal_name = str(get("goal_name")).strip() if not _blank(get("goal_name")) else ""
        goal_code = str(get("goal_code")).strip() if not _blank(get("goal_code")) else (
            f"{_slug(goal_name)}-{emp_id}" if goal_name and emp_id else "")
        dg_code = str(get("department_goal_code")).strip() if not _blank(get("department_goal_code")) else ""

        if emp_id:
            ident = (emp_name.lower(), dept.lower())
            if emp_id in emp_identity and emp_identity[emp_id] != ident:
                err("employee_id", "inconsistent_employee",
                    f"Employee {emp_id} appears with a different name or department on another row.", "warning")
            emp_identity.setdefault(emp_id, ident)
        if dept and dept.lower() not in known_depts and dept.lower() not in new_depts:
            new_depts.add(dept.lower())
            err("department", "new_department", f"Department '{dept}' does not exist and will be created.", "warning")
        if dg_code and dg_code not in dept_goal_codes:
            err("department_goal_code", "unknown_department_goal",
                f"Department goal '{dg_code}' not found; the goal will be imported as unaligned.", "warning")

        key = (emp_id, goal_code, period)
        if emp_id and goal_code and period:
            if key in seen:
                err("goal_code", "duplicate_record",
                    f"Duplicate of row {seen[key]} (same employee, goal and period); this row will be skipped.")
            else:
                seen[key] = line

        issues.extend(row_errors)
        rows.append({
            "row": line, "valid": not row_errors, "employee_id": emp_id, "employee_name": emp_name,
            "department": dept, "job_title": None if _blank(get("job_title")) else str(get("job_title")).strip(),
            "goal_code": goal_code, "goal_name": goal_name,
            "goal_name_ar": None if _blank(get("goal_name_ar")) else str(get("goal_name_ar")).strip(),
            "unit": "" if _blank(get("unit")) else str(get("unit")).strip(), "weight": weight, "direction": direction,
            "department_goal_code": dg_code if dg_code in dept_goal_codes else "", "period": period,
            "target": target, "actual": actual,
            "action": "update" if (goal_code, period) in existing else "create",
        })
    return {"rows": rows, "issues": issues, "summary": _summary(len(df), rows, issues)}


def _summary(total: int, rows: list[dict], issues: list[dict]) -> dict:
    valid = [r for r in rows if r["valid"]]
    return {
        "total_rows": total,
        "valid_rows": len(valid),
        "invalid_rows": total - len(valid) if rows else total,
        "errors": sum(1 for i in issues if i["severity"] == "error"),
        "warnings": sum(1 for i in issues if i["severity"] == "warning"),
        "will_create": sum(1 for r in valid if r["action"] == "create"),
        "will_update": sum(1 for r in valid if r["action"] == "update"),
        "periods": sorted({r["period"] for r in valid if r["period"]}),
        "employees": len({r["employee_id"] for r in valid}),
        "duplicates": sum(1 for i in issues if i["code"] == "duplicate_record"),
        "missing_values": sum(1 for i in issues if i["code"] == "missing_value"),
    }


# --------------------------------------------------------------------------- apply


def _dept_code_for(db: Session, name: str) -> str:
    base = re.sub(r"[^A-Za-z]", "", name).upper()[:3] or "DEP"
    code, n = base, 1
    while db.execute(select(Department.id).where(Department.code == code)).first():
        n += 1
        code = f"{base}{n}"
    return code


def apply_flat_frame(db: Session, df: pd.DataFrame, source: str = "import", batch_id: int | None = None) -> dict:
    """Upsert departments, employees, individual goals and records from normalized rows.

    ``df`` columns: employee_id, employee_name, department, job_title, goal_code, goal_name, goal_name_ar,
    unit, weight, direction, department_goal_code, period, target, actual (department_code optional).
    """
    depts = {d.name.lower(): d for d in db.execute(select(Department)).scalars()}
    depts.update({d.code.lower(): d for d in list(depts.values())})
    emps = {e.code: e for e in db.execute(select(Employee)).scalars()}
    goals = {g.code: g for g in db.execute(select(Goal)).scalars()}
    records = {(r.goal_id, r.period): r for r in db.execute(select(PerformanceRecord)).scalars()}
    created = updated = 0
    for r in df.to_dict("records"):
        dkey = str(r["department"]).lower()
        dept = depts.get(dkey) or depts.get(str(r.get("department_code") or "").lower())
        if dept is None:
            dept = Department(code=r.get("department_code") or _dept_code_for(db, r["department"]), name=r["department"])
            db.add(dept)
            db.flush()
            depts[dkey] = dept
            depts[dept.code.lower()] = dept
        emp = emps.get(r["employee_id"])
        if emp is None:
            emp = Employee(code=r["employee_id"], name=r["employee_name"], job_title=r.get("job_title") or None,
                           department_id=dept.id)
            db.add(emp)
            db.flush()
            emps[emp.code] = emp
        else:
            emp.name, emp.department_id = r["employee_name"], dept.id
            if r.get("job_title"):
                emp.job_title = r["job_title"]
        parent = goals.get(r.get("department_goal_code") or "")
        goal = goals.get(r["goal_code"])
        if goal is None:
            goal = Goal(code=r["goal_code"], title=r["goal_name"], title_ar=r.get("goal_name_ar") or None,
                        level="individual", department_id=dept.id, owner_employee_id=emp.id,
                        parent_id=parent.id if parent and parent.level == "department" else None,
                        unit=r.get("unit") or "", weight=float(r.get("weight") or 1.0),
                        direction=r.get("direction") or "higher", rollup="sum")
            db.add(goal)
            db.flush()
            goals[goal.code] = goal
        elif goal.level == "individual":
            goal.title, goal.weight = r["goal_name"], float(r.get("weight") or goal.weight)
            goal.unit = r.get("unit") or goal.unit
            goal.direction = r.get("direction") or goal.direction
            goal.department_id, goal.owner_employee_id = dept.id, emp.id
            if parent and parent.level == "department":
                goal.parent_id = parent.id
        rec = records.get((goal.id, r["period"]))
        if rec is None:
            rec = PerformanceRecord(goal_id=goal.id, employee_id=emp.id, period=r["period"], target=float(r["target"]),
                                    actual=float(r["actual"]), source=source, import_batch_id=batch_id)
            db.add(rec)
            records[(goal.id, r["period"])] = rec
            created += 1
        else:
            rec.target, rec.actual, rec.employee_id = float(r["target"]), float(r["actual"]), emp.id
            rec.source, rec.import_batch_id = source, batch_id
            updated += 1
    db.flush()
    return {"created": created, "updated": updated}


def counts(db: Session) -> dict:
    return {
        "departments": db.scalar(select(func.count(Department.id))),
        "employees": db.scalar(select(func.count(Employee.id))),
        "goals": db.scalar(select(func.count(Goal.id))),
        "records": db.scalar(select(func.count(PerformanceRecord.id))),
    }
