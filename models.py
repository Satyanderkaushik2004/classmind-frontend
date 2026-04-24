"""
models.py  —  ClassMind SQLAlchemy ORM models

All tables that must be persisted to PostgreSQL live here.
Relationships mirror the in-memory store structure exactly so that
the analytics engine can be replayed from DB data alone.
"""

from __future__ import annotations

import time
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _now() -> float:
    return time.time()


# ══════════════════════════════════════════════════════════════════
#  1. SESSIONS
# ══════════════════════════════════════════════════════════════════

class DBSession(Base):
    """
    One classroom session created by a teacher.

    Maps to the top-level session dict in store.py:
        sessions[code] -> {...}
    """
    __tablename__ = "sessions"

    # The session_code IS the primary key (6-digit string like "123456")
    session_code: Mapped[str]    = mapped_column(String(16),  primary_key=True)
    teacher_name: Mapped[str]    = mapped_column(String(128), nullable=False)
    status:       Mapped[str]    = mapped_column(String(16),  nullable=False, default="waiting")
    mode:         Mapped[str]    = mapped_column(String(16),  nullable=False, default="live")
    created_at:   Mapped[float]  = mapped_column(Float,       nullable=False, default=_now)
    ended_at:     Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Relationships (populated lazily; loaded when needed)
    students:        Mapped[list["DBStudent"]]      = relationship(back_populates="session", cascade="all, delete-orphan")
    tasks:           Mapped[list["DBTask"]]         = relationship(back_populates="session", cascade="all, delete-orphan")
    task_deliveries: Mapped[list["DBTaskDelivery"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    responses:       Mapped[list["DBResponse"]]     = relationship(back_populates="session", cascade="all, delete-orphan")
    chat_messages:   Mapped[list["DBChatMessage"]]  = relationship(back_populates="session", cascade="all, delete-orphan")
    doubts:          Mapped[list["DBDoubt"]]        = relationship(back_populates="session", cascade="all, delete-orphan")
    events:          Mapped[list["DBEvent"]]        = relationship(back_populates="session", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<DBSession code={self.session_code} status={self.status}>"


# ══════════════════════════════════════════════════════════════════
#  2. STUDENTS
# ══════════════════════════════════════════════════════════════════

class DBStudent(Base):
    """
    A student who joined a session.

    Maps to: sessions[code]["students"][student_id] -> {...}
    """
    __tablename__ = "students"

    student_id:      Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:    Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    name:            Mapped[str]   = mapped_column(String(128), nullable=False)
    real_name:       Mapped[str]   = mapped_column(String(128), nullable=False)
    roll:            Mapped[Optional[str]] = mapped_column(String(64),  nullable=True)
    class_:          Mapped[Optional[str]] = mapped_column("class", String(64), nullable=True)
    anonymous:       Mapped[bool]  = mapped_column(Boolean,     nullable=False, default=True)
    status:          Mapped[str]   = mapped_column(String(16),  nullable=False, default="waiting")
    score:           Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    correct:         Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    total_answered:  Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    hint_requests:   Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    coding_score:    Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    coding_submitted:Mapped[bool]  = mapped_column(Boolean,     nullable=False, default=False)
    joined_at:       Mapped[float] = mapped_column(Float,       nullable=False, default=_now)
    last_seen:       Mapped[float] = mapped_column(Float,       nullable=False, default=_now)

    # Relationships
    session:   Mapped["DBSession"]    = relationship(back_populates="students")
    responses: Mapped[list["DBResponse"]] = relationship(back_populates="student", cascade="all, delete-orphan")
    doubts:    Mapped[list["DBDoubt"]]    = relationship(back_populates="student", cascade="all, delete-orphan")
    events:    Mapped[list["DBEvent"]]    = relationship(back_populates="student", cascade="all, delete-orphan")

    # Indexes for fast lookups
    __table_args__ = (
        Index("ix_students_session_code", "session_code"),
        Index("ix_students_status",       "session_code", "status"),
    )

    def __repr__(self) -> str:
        return f"<DBStudent id={self.student_id} name={self.name} session={self.session_code}>"


# ══════════════════════════════════════════════════════════════════
#  3. TASKS (QUESTIONS)
# ══════════════════════════════════════════════════════════════════

class DBTask(Base):
    """
    A question / task created by the teacher.

    Maps to: sessions[code]["tasks"][i] -> {...}
    """
    __tablename__ = "tasks"

    task_id:        Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:   Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    question:       Mapped[str]   = mapped_column(Text,        nullable=False)
    type:           Mapped[str]   = mapped_column(String(16),  nullable=False, default="mcq")
    # options stored as a JSON array e.g. ["A. Yes", "B. No"]
    options:        Mapped[Any]   = mapped_column(JSONB,       nullable=False, default=list)
    correct_answer: Mapped[str]   = mapped_column(String(512), nullable=False, default="")
    topic:          Mapped[str]   = mapped_column(String(128), nullable=False, default="General")
    difficulty:     Mapped[str]   = mapped_column(String(16),  nullable=False, default="medium")
    hint:           Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hint_visibility:Mapped[str]   = mapped_column(String(32),  nullable=False, default="on_request")
    time_limit:     Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    long_answer:    Mapped[bool]  = mapped_column(Boolean,     nullable=False, default=False)
    created_at:     Mapped[float] = mapped_column(Float,       nullable=False, default=_now)
    # position in the task list (for ordering)
    sequence:       Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)

    # Relationships
    session:    Mapped["DBSession"]           = relationship(back_populates="tasks")
    deliveries: Mapped[list["DBTaskDelivery"]] = relationship(back_populates="task", cascade="all, delete-orphan")
    responses:  Mapped[list["DBResponse"]]    = relationship(back_populates="task", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_tasks_session_code", "session_code"),
    )

    def __repr__(self) -> str:
        return f"<DBTask id={self.task_id} type={self.type}>"


# ══════════════════════════════════════════════════════════════════
#  4. TASK DELIVERIES
# ══════════════════════════════════════════════════════════════════

class DBTaskDelivery(Base):
    """
    Records WHEN and TO WHOM a task was sent.

    Maps to: sessions[code]["task_deliveries"][delivery_id] -> {...}
    """
    __tablename__ = "task_deliveries"

    delivery_id:    Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:   Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    task_id:        Mapped[str]   = mapped_column(String(32),  ForeignKey("tasks.task_id",         ondelete="CASCADE"), nullable=False)
    target_type:    Mapped[str]   = mapped_column(String(16),  nullable=False)   # all|student|group
    target_id:      Mapped[str]   = mapped_column(String(64),  nullable=False)
    target_label:   Mapped[str]   = mapped_column(String(128), nullable=False, default="")
    # recipients / sent_to / acknowledged_by stored as JSON arrays of student_id strings
    recipients:      Mapped[Any]  = mapped_column(JSONB, nullable=False, default=list)
    sent_to:         Mapped[Any]  = mapped_column(JSONB, nullable=False, default=list)
    acknowledged_by: Mapped[Any]  = mapped_column(JSONB, nullable=False, default=list)
    sequence_number: Mapped[int]  = mapped_column(Integer, nullable=False, default=0)
    task_index:      Mapped[int]  = mapped_column(Integer, nullable=False, default=0)
    total_tasks:     Mapped[int]  = mapped_column(Integer, nullable=False, default=0)
    sent_at:         Mapped[float]= mapped_column(Float,   nullable=False, default=_now)
    last_attempt_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Relationships
    session: Mapped["DBSession"] = relationship(back_populates="task_deliveries")
    task:    Mapped["DBTask"]    = relationship(back_populates="deliveries")

    __table_args__ = (
        Index("ix_deliveries_session", "session_code"),
        Index("ix_deliveries_task",    "task_id"),
    )

    def __repr__(self) -> str:
        return f"<DBTaskDelivery id={self.delivery_id} task={self.task_id}>"


# ══════════════════════════════════════════════════════════════════
#  5. RESPONSES (student answers)
# ══════════════════════════════════════════════════════════════════

class DBResponse(Base):
    """
    A single student's answer to a task.

    Maps to: sessions[code]["responses"][task_id][student_id] -> {...}
    """
    __tablename__ = "responses"

    response_id:  Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code: Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    task_id:      Mapped[str]   = mapped_column(String(32),  ForeignKey("tasks.task_id",         ondelete="CASCADE"), nullable=False)
    student_id:   Mapped[str]   = mapped_column(String(32),  ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False)
    answer:       Mapped[str]   = mapped_column(Text,        nullable=False, default="")
    is_correct:   Mapped[bool]  = mapped_column(Boolean,     nullable=False, default=False)
    score_awarded:Mapped[int]   = mapped_column(Integer,     nullable=False, default=0)
    time_taken:   Mapped[Optional[float]] = mapped_column(Float,   nullable=True)
    submitted_at: Mapped[float] = mapped_column(Float,       nullable=False, default=_now)

    # Relationships
    session: Mapped["DBSession"] = relationship(back_populates="responses")
    task:    Mapped["DBTask"]    = relationship(back_populates="responses")
    student: Mapped["DBStudent"] = relationship(back_populates="responses")

    __table_args__ = (
        Index("ix_responses_session",  "session_code"),
        Index("ix_responses_student",  "student_id"),
        Index("ix_responses_task",     "task_id"),
        # one response per student per task (enforced at application level too)
        Index("ix_responses_unique",   "task_id", "student_id", unique=True),
    )

    def __repr__(self) -> str:
        return f"<DBResponse student={self.student_id} task={self.task_id} correct={self.is_correct}>"


# ══════════════════════════════════════════════════════════════════
#  6. CHAT MESSAGES
# ══════════════════════════════════════════════════════════════════

class DBChatMessage(Base):
    """
    A single chat message (global / group / private).

    Maps to: sessions[code]["chat_messages"][i] -> {...}
    """
    __tablename__ = "chat_messages"

    chat_id:     Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    sender_id:   Mapped[str]   = mapped_column(String(32),  nullable=False)
    sender_name: Mapped[str]   = mapped_column(String(128), nullable=False, default="")
    sender_type: Mapped[str]   = mapped_column(String(16),  nullable=False, default="student")  # student|teacher
    content:     Mapped[str]   = mapped_column(Text,        nullable=False)
    chat_type:   Mapped[str]   = mapped_column(String(16),  nullable=False, default="global")   # global|group|private
    target_id:   Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    timestamp:   Mapped[float] = mapped_column(Float, nullable=False, default=_now)

    session: Mapped["DBSession"] = relationship(back_populates="chat_messages")

    __table_args__ = (
        Index("ix_chat_session", "session_code"),
    )


# ══════════════════════════════════════════════════════════════════
#  7. DOUBTS / QUESTIONS FROM STUDENTS
# ══════════════════════════════════════════════════════════════════

class DBDoubt(Base):
    """
    A doubt or question raised by a student during a session.

    Maps to: sessions[code]["doubts"][i] -> {...}
    """
    __tablename__ = "doubts"

    doubt_id:    Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    student_id:  Mapped[str]   = mapped_column(String(32),  ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False)
    student_name:Mapped[str]   = mapped_column(String(128), nullable=False, default="")
    question:    Mapped[str]   = mapped_column(Text,        nullable=False)
    answer:      Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved:    Mapped[bool]  = mapped_column(Boolean,     nullable=False, default=False)
    created_at:  Mapped[float] = mapped_column(Float,       nullable=False, default=_now)
    resolved_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    session: Mapped["DBSession"] = relationship(back_populates="doubts")
    student: Mapped["DBStudent"] = relationship(back_populates="doubts")

    __table_args__ = (
        Index("ix_doubts_session", "session_code"),
        Index("ix_doubts_student", "student_id"),
    )


# ══════════════════════════════════════════════════════════════════
#  8. EVENTS (raised hand, etc.)
# ══════════════════════════════════════════════════════════════════

class DBEvent(Base):
    """
    Classroom events: raised_hand, hand_lowered, joined, kicked, etc.

    Maps to: sessions[code]["raised_hands"] and similar lists.
    """
    __tablename__ = "events"

    event_id:    Mapped[str]   = mapped_column(String(32),  primary_key=True)
    session_code:Mapped[str]   = mapped_column(String(16),  ForeignKey("sessions.session_code", ondelete="CASCADE"), nullable=False)
    student_id:  Mapped[str]   = mapped_column(String(32),  ForeignKey("students.student_id",   ondelete="CASCADE"), nullable=False)
    event_type:  Mapped[str]   = mapped_column(String(32),  nullable=False)   # raised_hand|hand_lowered|kicked|approved
    metadata_:   Mapped[Any]   = mapped_column("metadata", JSONB, nullable=True)  # extra context
    timestamp:   Mapped[float] = mapped_column(Float, nullable=False, default=_now)

    session: Mapped["DBSession"] = relationship(back_populates="events")
    student: Mapped["DBStudent"] = relationship(back_populates="events")

    __table_args__ = (
        Index("ix_events_session", "session_code"),
        Index("ix_events_student", "student_id"),
    )
