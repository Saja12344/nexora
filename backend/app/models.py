"""Relational data model.

Goal hierarchy: organization -> department -> individual (via ``Goal.parent_id``).
Performance values are stored per goal and period (``YYYY-MM``) in ``PerformanceRecord``.
Department and organization progress is *rolled up* deterministically from children by the
analytics engine, so there is a single source of truth: individual records.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    name_ar: Mapped[str | None] = mapped_column(String(120), nullable=True)

    employees: Mapped[list[Employee]] = relationship(back_populates="department")


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    job_title: Mapped[str | None] = mapped_column(String(120), nullable=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"), index=True)

    department: Mapped[Department] = relationship(back_populates="employees")


GOAL_LEVELS = ("organization", "department", "individual")


class Goal(Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("level IN ('organization','department','individual')", name="ck_goal_level"),
        CheckConstraint("direction IN ('higher','lower')", name="ck_goal_direction"),
        CheckConstraint("rollup IN ('sum','average')", name="ck_goal_rollup"),
        CheckConstraint("weight > 0", name="ck_goal_weight"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    title_ar: Mapped[str | None] = mapped_column(String(200), nullable=True)
    level: Mapped[str] = mapped_column(String(16), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True, index=True)
    owner_employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True, index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("goals.id"), nullable=True, index=True)
    unit: Mapped[str] = mapped_column(String(32), default="%")
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    # 'higher' = more is better (revenue); 'lower' = less is better (cost, defects, response time)
    direction: Mapped[str] = mapped_column(String(8), default="higher")
    # How children roll up into this goal: 'sum' (same unit, additive) or 'average' of achievement %
    rollup: Mapped[str] = mapped_column(String(8), default="average")

    department: Mapped[Department | None] = relationship()
    owner: Mapped[Employee | None] = relationship()
    parent: Mapped[Goal | None] = relationship(remote_side="Goal.id")


class GoalDependency(Base):
    __tablename__ = "goal_dependencies"
    __table_args__ = (UniqueConstraint("goal_id", "depends_on_goal_id", name="uq_goal_dep"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    depends_on_goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    note: Mapped[str | None] = mapped_column(String(240), nullable=True)


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_created: Mapped[int] = mapped_column(Integer, default=0)
    rows_updated: Mapped[int] = mapped_column(Integer, default=0)
    rows_skipped: Mapped[int] = mapped_column(Integer, default=0)
    mapping: Mapped[dict] = mapped_column(JSON, default=dict)


class PerformanceRecord(Base):
    __tablename__ = "performance_records"
    __table_args__ = (
        UniqueConstraint("goal_id", "period", name="uq_record_goal_period"),
        CheckConstraint("target >= 0", name="ck_record_target"),
        CheckConstraint("actual >= 0", name="ck_record_actual"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), nullable=True, index=True)
    period: Mapped[str] = mapped_column(String(7), index=True)  # YYYY-MM
    target: Mapped[float] = mapped_column(Float)
    actual: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(16), default="seed")
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


ROLES = ("admin", "manager", "executive")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('admin','manager','executive')", name="ck_user_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    department: Mapped[Department | None] = relationship()


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    period: Mapped[str] = mapped_column(String(7))
    lang: Mapped[str] = mapped_column(String(2), default="en")
    scope: Mapped[str] = mapped_column(String(64), default="organization")
    ai_mode: Mapped[str] = mapped_column(String(8), default="demo")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
