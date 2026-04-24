"""Initial ClassMind schema

Revision ID: 0001_initial
Revises: 
Create Date: 2025-01-01 00:00:00.000000
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── sessions ──────────────────────────────────────────────────
    op.create_table(
        "sessions",
        sa.Column("session_code", sa.String(16), primary_key=True),
        sa.Column("teacher_name", sa.String(128), nullable=False),
        sa.Column("status",       sa.String(16),  nullable=False, server_default="waiting"),
        sa.Column("mode",         sa.String(16),  nullable=False, server_default="live"),
        sa.Column("created_at",   sa.Float(),     nullable=False),
        sa.Column("ended_at",     sa.Float(),     nullable=True),
    )

    # ── students ──────────────────────────────────────────────────
    op.create_table(
        "students",
        sa.Column("student_id",       sa.String(32),  primary_key=True),
        sa.Column("session_code",     sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("name",             sa.String(128), nullable=False),
        sa.Column("real_name",        sa.String(128), nullable=False),
        sa.Column("roll",             sa.String(64),  nullable=True),
        sa.Column("class",            sa.String(64),  nullable=True),
        sa.Column("anonymous",        sa.Boolean(),   nullable=False, server_default="true"),
        sa.Column("status",           sa.String(16),  nullable=False, server_default="waiting"),
        sa.Column("score",            sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("correct",          sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("total_answered",   sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("hint_requests",    sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("coding_score",     sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("coding_submitted", sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("joined_at",        sa.Float(),     nullable=False),
        sa.Column("last_seen",        sa.Float(),     nullable=False),
    )
    op.create_index("ix_students_session_code", "students", ["session_code"])
    op.create_index("ix_students_status",       "students", ["session_code", "status"])

    # ── tasks ──────────────────────────────────────────────────────
    op.create_table(
        "tasks",
        sa.Column("task_id",         sa.String(32),  primary_key=True),
        sa.Column("session_code",    sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("question",        sa.Text(),      nullable=False),
        sa.Column("type",            sa.String(16),  nullable=False, server_default="mcq"),
        sa.Column("options",         postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("correct_answer",  sa.String(512), nullable=False, server_default=""),
        sa.Column("topic",           sa.String(128), nullable=False, server_default="General"),
        sa.Column("difficulty",      sa.String(16),  nullable=False, server_default="medium"),
        sa.Column("hint",            sa.Text(),      nullable=True),
        sa.Column("hint_visibility", sa.String(32),  nullable=False, server_default="on_request"),
        sa.Column("time_limit",      sa.Integer(),   nullable=True),
        sa.Column("long_answer",     sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("created_at",      sa.Float(),     nullable=False),
        sa.Column("sequence",        sa.Integer(),   nullable=False, server_default="0"),
    )
    op.create_index("ix_tasks_session_code", "tasks", ["session_code"])

    # ── task_deliveries ────────────────────────────────────────────
    op.create_table(
        "task_deliveries",
        sa.Column("delivery_id",     sa.String(32),  primary_key=True),
        sa.Column("session_code",    sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id",         sa.String(32),  sa.ForeignKey("tasks.task_id",         ondelete="CASCADE"), nullable=False),
        sa.Column("target_type",     sa.String(16),  nullable=False),
        sa.Column("target_id",       sa.String(64),  nullable=False),
        sa.Column("target_label",    sa.String(128), nullable=False, server_default=""),
        sa.Column("recipients",      postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("sent_to",         postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("acknowledged_by", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("sequence_number", sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("task_index",      sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("total_tasks",     sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("sent_at",         sa.Float(),     nullable=False),
        sa.Column("last_attempt_at", sa.Float(),     nullable=True),
    )
    op.create_index("ix_deliveries_session", "task_deliveries", ["session_code"])
    op.create_index("ix_deliveries_task",    "task_deliveries", ["task_id"])

    # ── responses ──────────────────────────────────────────────────
    op.create_table(
        "responses",
        sa.Column("response_id",   sa.String(32),  primary_key=True),
        sa.Column("session_code",  sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("task_id",       sa.String(32),  sa.ForeignKey("tasks.task_id",         ondelete="CASCADE"), nullable=False),
        sa.Column("student_id",    sa.String(32),  sa.ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False),
        sa.Column("answer",        sa.Text(),      nullable=False, server_default=""),
        sa.Column("is_correct",    sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("score_awarded", sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("time_taken",    sa.Float(),     nullable=True),
        sa.Column("submitted_at",  sa.Float(),     nullable=False),
    )
    op.create_index("ix_responses_session", "responses", ["session_code"])
    op.create_index("ix_responses_student", "responses", ["student_id"])
    op.create_index("ix_responses_task",    "responses", ["task_id"])
    op.create_index("ix_responses_unique",  "responses", ["task_id", "student_id"], unique=True)

    # ── chat_messages ──────────────────────────────────────────────
    op.create_table(
        "chat_messages",
        sa.Column("chat_id",      sa.String(32),  primary_key=True),
        sa.Column("session_code", sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_id",    sa.String(32),  nullable=False),
        sa.Column("sender_name",  sa.String(128), nullable=False, server_default=""),
        sa.Column("sender_type",  sa.String(16),  nullable=False, server_default="student"),
        sa.Column("content",      sa.Text(),      nullable=False),
        sa.Column("chat_type",    sa.String(16),  nullable=False, server_default="global"),
        sa.Column("target_id",    sa.String(64),  nullable=True),
        sa.Column("timestamp",    sa.Float(),     nullable=False),
    )
    op.create_index("ix_chat_session", "chat_messages", ["session_code"])

    # ── doubts ─────────────────────────────────────────────────────
    op.create_table(
        "doubts",
        sa.Column("doubt_id",     sa.String(32),  primary_key=True),
        sa.Column("session_code", sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id",   sa.String(32),  sa.ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False),
        sa.Column("student_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("question",     sa.Text(),      nullable=False),
        sa.Column("answer",       sa.Text(),      nullable=True),
        sa.Column("resolved",     sa.Boolean(),   nullable=False, server_default="false"),
        sa.Column("created_at",   sa.Float(),     nullable=False),
        sa.Column("resolved_at",  sa.Float(),     nullable=True),
    )
    op.create_index("ix_doubts_session", "doubts", ["session_code"])
    op.create_index("ix_doubts_student", "doubts", ["student_id"])

    # ── events ─────────────────────────────────────────────────────
    op.create_table(
        "events",
        sa.Column("event_id",     sa.String(32),  primary_key=True),
        sa.Column("session_code", sa.String(16),  sa.ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id",   sa.String(32),  sa.ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False),
        sa.Column("event_type",   sa.String(32),  nullable=False),
        sa.Column("metadata",     postgresql.JSONB(), nullable=True),
        sa.Column("timestamp",    sa.Float(),     nullable=False),
    )
    op.create_index("ix_events_session", "events", ["session_code"])
    op.create_index("ix_events_student", "events", ["student_id"])


def downgrade() -> None:
    op.drop_table("events")
    op.drop_table("doubts")
    op.drop_table("chat_messages")
    op.drop_table("responses")
    op.drop_table("task_deliveries")
    op.drop_table("tasks")
    op.drop_table("students")
    op.drop_table("sessions")
