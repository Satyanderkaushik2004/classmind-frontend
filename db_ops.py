"""
db_ops.py  —  ClassMind async database operations

ALL database writes go through this module.
These functions are designed to be called as asyncio background tasks
(fire-and-forget) so they never block WebSocket event handling.

Pattern:
    asyncio.create_task(db_ops.persist_session(session_code, session_dict))

Each function is self-contained: it opens its own DB session, commits,
and handles exceptions silently (logging errors without crashing the app).

This keeps main.py/store.py clean and the WebSocket loop non-blocking.
"""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from database import get_db
from models import (
    DBChatMessage,
    DBDoubt,
    DBEvent,
    DBResponse,
    DBSession,
    DBStudent,
    DBTask,
    DBTaskDelivery,
)

log = logging.getLogger("classmind.db_ops")


def _safe_float(val) -> Optional[float]:
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


# ══════════════════════════════════════════════════════════════════
#  SESSIONS
# ══════════════════════════════════════════════════════════════════

async def persist_session(code: str, session: dict) -> None:
    """
    Insert or update a session row.
    Called after: create_session, session_control (status change), end session.
    """
    try:
        async with get_db() as db:
            stmt = pg_insert(DBSession).values(
                session_code=code,
                teacher_name=session.get("teacher_name", ""),
                status=session.get("status", "waiting"),
                mode=session.get("mode", "live"),
                created_at=_safe_float(session.get("created_at")) or 0.0,
                ended_at=_safe_float(session.get("ended_at")),
            ).on_conflict_do_update(
                index_elements=["session_code"],
                set_={
                    "status":   pg_insert(DBSession).excluded.status,
                    "mode":     pg_insert(DBSession).excluded.mode,
                    "ended_at": pg_insert(DBSession).excluded.ended_at,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_session(%s) failed: %s", code, exc)


# ══════════════════════════════════════════════════════════════════
#  STUDENTS
# ══════════════════════════════════════════════════════════════════

async def persist_student(code: str, student: dict) -> None:
    """
    Insert or update a student row.
    Called after: join_session, approve, kick, score changes.
    """
    sid = student.get("id")
    if not sid:
        log.warning("persist_student: student has no id, skipping")
        return
    try:
        async with get_db() as db:
            stmt = pg_insert(DBStudent).values(
                student_id=sid,
                session_code=code,
                name=student.get("name", ""),
                real_name=student.get("real_name", student.get("name", "")),
                roll=student.get("roll"),
                class_=student.get("class"),
                anonymous=bool(student.get("anonymous", True)),
                status=student.get("status", "waiting"),
                score=int(student.get("score", 0)),
                correct=int(student.get("correct", 0)),
                total_answered=int(student.get("total_answered", 0)),
                hint_requests=int(student.get("hint_requests", 0)),
                coding_score=int(student.get("coding_score", 0)),
                coding_submitted=bool(student.get("coding_submitted", False)),
                joined_at=_safe_float(student.get("joined_at")) or 0.0,
                last_seen=_safe_float(student.get("last_seen")) or 0.0,
            ).on_conflict_do_update(
                index_elements=["student_id"],
                set_={
                    "status":          pg_insert(DBStudent).excluded.status,
                    "score":           pg_insert(DBStudent).excluded.score,
                    "correct":         pg_insert(DBStudent).excluded.correct,
                    "total_answered":  pg_insert(DBStudent).excluded.total_answered,
                    "hint_requests":   pg_insert(DBStudent).excluded.hint_requests,
                    "coding_score":    pg_insert(DBStudent).excluded.coding_score,
                    "coding_submitted":pg_insert(DBStudent).excluded.coding_submitted,
                    "last_seen":       pg_insert(DBStudent).excluded.last_seen,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_student(%s) failed: %s", sid, exc)


async def persist_all_students(code: str, session: dict) -> None:
    """Bulk-persist all students in a session (e.g. after score batch update)."""
    for student in session.get("students", {}).values():
        await persist_student(code, student)


# ══════════════════════════════════════════════════════════════════
#  TASKS
# ══════════════════════════════════════════════════════════════════

async def persist_task(code: str, task: dict, sequence: int = 0) -> None:
    """
    Insert or update a task row.
    Called after: create_task, upload_tasks_json.
    """
    tid = task.get("id")
    if not tid:
        return
    try:
        async with get_db() as db:
            stmt = pg_insert(DBTask).values(
                task_id=tid,
                session_code=code,
                question=task.get("question", ""),
                type=task.get("type", "mcq"),
                options=task.get("options", []),
                correct_answer=task.get("correct_answer", ""),
                topic=task.get("topic", "General"),
                difficulty=task.get("difficulty", "medium"),
                hint=task.get("hint"),
                hint_visibility=task.get("hint_visibility", "on_request"),
                time_limit=task.get("time_limit"),
                long_answer=bool(task.get("long_answer", False)),
                created_at=_safe_float(task.get("created_at")) or 0.0,
                sequence=sequence,
            ).on_conflict_do_update(
                index_elements=["task_id"],
                set_={
                    "question":        pg_insert(DBTask).excluded.question,
                    "correct_answer":  pg_insert(DBTask).excluded.correct_answer,
                    "options":         pg_insert(DBTask).excluded.options,
                    "hint":            pg_insert(DBTask).excluded.hint,
                    "sequence":        pg_insert(DBTask).excluded.sequence,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_task(%s) failed: %s", tid, exc)


async def delete_task_db(task_id: str) -> None:
    """Hard-delete a task and all its deliveries/responses from the DB."""
    try:
        async with get_db() as db:
            task = await db.get(DBTask, task_id)
            if task:
                await db.delete(task)
    except Exception as exc:
        log.error("delete_task_db(%s) failed: %s", task_id, exc)


# ══════════════════════════════════════════════════════════════════
#  TASK DELIVERIES
# ══════════════════════════════════════════════════════════════════

async def persist_delivery(code: str, delivery: dict) -> None:
    """
    Insert or update a task delivery row.
    Called after: create_delivery_record, deliver_recorded_task (sent_to update).
    """
    did = delivery.get("id")
    if not did:
        return
    try:
        async with get_db() as db:
            stmt = pg_insert(DBTaskDelivery).values(
                delivery_id=did,
                session_code=code,
                task_id=delivery.get("task_id", ""),
                target_type=delivery.get("target_type", "all"),
                target_id=delivery.get("target_id", "all"),
                target_label=delivery.get("target_label", ""),
                recipients=delivery.get("recipients", []),
                sent_to=delivery.get("sent_to", []),
                acknowledged_by=delivery.get("acknowledged_by", []),
                sequence_number=int(delivery.get("sequence", 0)),
                task_index=int(delivery.get("task_index", 0)),
                total_tasks=int(delivery.get("total_tasks", 0)),
                sent_at=_safe_float(delivery.get("created_at")) or 0.0,
                last_attempt_at=_safe_float(delivery.get("last_attempt_at")),
            ).on_conflict_do_update(
                index_elements=["delivery_id"],
                set_={
                    "sent_to":         pg_insert(DBTaskDelivery).excluded.sent_to,
                    "acknowledged_by": pg_insert(DBTaskDelivery).excluded.acknowledged_by,
                    "last_attempt_at": pg_insert(DBTaskDelivery).excluded.last_attempt_at,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_delivery(%s) failed: %s", did, exc)


# ══════════════════════════════════════════════════════════════════
#  RESPONSES
# ══════════════════════════════════════════════════════════════════

async def persist_response(
    code:         str,
    task_id:      str,
    student_id:   str,
    response:     dict,
    score_awarded:int = 0,
) -> None:
    """
    Upsert a student response (one per student per task).
    Called after: submit_response.
    """
    try:
        async with get_db() as db:
            # Generate a stable response_id from task_id + student_id
            response_id = f"r_{task_id}_{student_id}"

            stmt = pg_insert(DBResponse).values(
                response_id=response_id,
                session_code=code,
                task_id=task_id,
                student_id=student_id,
                answer=response.get("answer", ""),
                is_correct=bool(response.get("correct", False)),
                score_awarded=score_awarded,
                time_taken=_safe_float(response.get("time_taken")),
                submitted_at=_safe_float(response.get("submitted_at")) or 0.0,
            ).on_conflict_do_update(
                index_elements=["task_id", "student_id"],
                set_={
                    "answer":       pg_insert(DBResponse).excluded.answer,
                    "is_correct":   pg_insert(DBResponse).excluded.is_correct,
                    "score_awarded":pg_insert(DBResponse).excluded.score_awarded,
                    "time_taken":   pg_insert(DBResponse).excluded.time_taken,
                    "submitted_at": pg_insert(DBResponse).excluded.submitted_at,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_response(%s/%s) failed: %s", task_id, student_id, exc)


# ══════════════════════════════════════════════════════════════════
#  CHAT MESSAGES
# ══════════════════════════════════════════════════════════════════

async def persist_chat(code: str, msg: dict) -> None:
    """Insert a chat message. Messages are never updated."""
    mid = msg.get("id")
    if not mid:
        return
    try:
        async with get_db() as db:
            # Determine sender type from sender_id (teacher has no student record)
            sender_type = "teacher" if msg.get("sender_id") == "teacher" else "student"
            stmt = pg_insert(DBChatMessage).values(
                chat_id=mid,
                session_code=code,
                sender_id=msg.get("sender_id", ""),
                sender_name=msg.get("sender_name", ""),
                sender_type=sender_type,
                content=msg.get("content", ""),
                chat_type=msg.get("chat_type", "global"),
                target_id=msg.get("target_id"),
                timestamp=_safe_float(msg.get("timestamp")) or 0.0,
            ).on_conflict_do_nothing()   # duplicate id → ignore
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_chat(%s) failed: %s", mid, exc)


# ══════════════════════════════════════════════════════════════════
#  DOUBTS
# ══════════════════════════════════════════════════════════════════

async def persist_doubt(code: str, doubt: dict) -> None:
    """Insert or update a doubt (upsert on doubt_id)."""
    did = doubt.get("id")
    if not did:
        return
    try:
        async with get_db() as db:
            stmt = pg_insert(DBDoubt).values(
                doubt_id=did,
                session_code=code,
                student_id=doubt.get("student_id", ""),
                student_name=doubt.get("student_name", ""),
                question=doubt.get("text", ""),
                answer=doubt.get("answer"),
                resolved=bool(doubt.get("resolved", False)),
                created_at=_safe_float(doubt.get("created_at")) or 0.0,
                resolved_at=_safe_float(doubt.get("resolved_at")),
            ).on_conflict_do_update(
                index_elements=["doubt_id"],
                set_={
                    "answer":      pg_insert(DBDoubt).excluded.answer,
                    "resolved":    pg_insert(DBDoubt).excluded.resolved,
                    "resolved_at": pg_insert(DBDoubt).excluded.resolved_at,
                },
            )
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_doubt(%s) failed: %s", did, exc)


# ══════════════════════════════════════════════════════════════════
#  EVENTS
# ══════════════════════════════════════════════════════════════════

async def persist_event(
    code:       str,
    student_id: str,
    event_type: str,
    metadata:   Optional[dict] = None,
    timestamp:  Optional[float] = None,
) -> None:
    """
    Insert a classroom event (raised_hand, kicked, approved, etc.).
    Events are append-only (no updates).
    """
    import time
    try:
        async with get_db() as db:
            event_id = "ev_" + uuid.uuid4().hex[:12]
            stmt = pg_insert(DBEvent).values(
                event_id=event_id,
                session_code=code,
                student_id=student_id,
                event_type=event_type,
                metadata_=metadata or {},
                timestamp=timestamp or time.time(),
            ).on_conflict_do_nothing()
            await db.execute(stmt)
    except Exception as exc:
        log.error("persist_event(%s/%s) failed: %s", code, event_type, exc)


# ══════════════════════════════════════════════════════════════════
#  HISTORICAL QUERY HELPERS (for reports / admin dashboards)
# ══════════════════════════════════════════════════════════════════

async def load_session_history(code: str) -> Optional[dict]:
    """
    Load a full session from the database (for post-session replays/reports).
    Returns a dict in the same shape as store.new_session() or None.
    """
    try:
        async with get_db() as db:
            sess_row = await db.get(DBSession, code)
            if not sess_row:
                return None

            # Students
            students_q  = await db.execute(select(DBStudent).where(DBStudent.session_code == code))
            student_rows = students_q.scalars().all()
            students = {r.student_id: _student_to_dict(r) for r in student_rows}

            # Tasks
            tasks_q = await db.execute(
                select(DBTask)
                .where(DBTask.session_code == code)
                .order_by(DBTask.sequence)
            )
            task_rows = tasks_q.scalars().all()
            tasks = [_task_to_dict(r) for r in task_rows]

            # Responses
            resp_q = await db.execute(select(DBResponse).where(DBResponse.session_code == code))
            resp_rows = resp_q.scalars().all()
            responses: dict = {}
            for r in resp_rows:
                responses.setdefault(r.task_id, {})[r.student_id] = {
                    "answer":       r.answer,
                    "correct":      r.is_correct,
                    "time_taken":   r.time_taken,
                    "submitted_at": r.submitted_at,
                }

            # Deliveries
            del_q = await db.execute(
                select(DBTaskDelivery).where(DBTaskDelivery.session_code == code)
            )
            del_rows = del_q.scalars().all()
            task_deliveries = {r.delivery_id: _delivery_to_dict(r) for r in del_rows}

            # Chat
            chat_q = await db.execute(
                select(DBChatMessage)
                .where(DBChatMessage.session_code == code)
                .order_by(DBChatMessage.timestamp)
            )
            chat_rows = chat_q.scalars().all()
            chat_messages = [_chat_to_dict(r) for r in chat_rows]

            # Doubts
            doubt_q = await db.execute(select(DBDoubt).where(DBDoubt.session_code == code))
            doubt_rows = doubt_q.scalars().all()
            doubts = [_doubt_to_dict(r) for r in doubt_rows]

            return {
                "code":           sess_row.session_code,
                "teacher_name":   sess_row.teacher_name,
                "status":         sess_row.status,
                "mode":           sess_row.mode,
                "created_at":     sess_row.created_at,
                "students":       students,
                "tasks":          tasks,
                "responses":      responses,
                "task_deliveries":task_deliveries,
                "chat_messages":  chat_messages,
                "doubts":         doubts,
                # Runtime-only fields (not stored in DB)
                "teacher_ws":     None,
                "ws_clients":     {},
                "waiting_room":   [],
                "kicked":         set(),
                "allowed_students": set(),
                "active_rolls":   set(),
                "current_task_idx": -1,
                "delivery_seq":   max((d["sequence"] for d in task_deliveries.values()), default=0),
                "student_current_task": {},
                "groups":         [],
                "raised_hands":   [],
                "content_files":  {},
                "quiz":           None,
                "test_state": {
                    "active": False, "start_time": None,
                    "duration_secs": 0, "task_ids": [],
                    "submitted": set(), "scores": {},
                    "leaderboard": [], "quiz": None, "answers": {},
                },
            }

    except Exception as exc:
        log.error("load_session_history(%s) failed: %s", code, exc)
        return None


async def list_all_sessions() -> list[dict]:
    """Return summary rows for all sessions ever created."""
    try:
        async with get_db() as db:
            q = await db.execute(select(DBSession).order_by(DBSession.created_at.desc()))
            rows = q.scalars().all()
            return [
                {
                    "session_code": r.session_code,
                    "teacher_name": r.teacher_name,
                    "status":       r.status,
                    "mode":         r.mode,
                    "created_at":   r.created_at,
                    "ended_at":     r.ended_at,
                }
                for r in rows
            ]
    except Exception as exc:
        log.error("list_all_sessions failed: %s", exc)
        return []


# ── private converters ─────────────────────────────────────────────

def _student_to_dict(r: DBStudent) -> dict:
    return {
        "id":             r.student_id,
        "name":           r.name,
        "real_name":      r.real_name,
        "roll":           r.roll,
        "class":          r.class_,
        "anonymous":      r.anonymous,
        "status":         r.status,
        "score":          r.score,
        "correct":        r.correct,
        "total_answered": r.total_answered,
        "hint_requests":  r.hint_requests,
        "coding_score":   r.coding_score,
        "coding_submitted": r.coding_submitted,
        "joined_at":      r.joined_at,
        "last_seen":      r.last_seen,
    }


def _task_to_dict(r: DBTask) -> dict:
    return {
        "id":              r.task_id,
        "question":        r.question,
        "type":            r.type,
        "options":         r.options or [],
        "correct_answer":  r.correct_answer,
        "topic":           r.topic,
        "difficulty":      r.difficulty,
        "hint":            r.hint,
        "hint_visibility": r.hint_visibility,
        "time_limit":      r.time_limit,
        "long_answer":     r.long_answer,
        "created_at":      r.created_at,
    }


def _delivery_to_dict(r: DBTaskDelivery) -> dict:
    return {
        "id":              r.delivery_id,
        "sequence":        r.sequence_number,
        "task_id":         r.task_id,
        "target_type":     r.target_type,
        "target_id":       r.target_id,
        "target_label":    r.target_label,
        "recipients":      r.recipients or [],
        "sent_to":         r.sent_to or [],
        "acknowledged_by": r.acknowledged_by or [],
        "created_at":      r.sent_at,
        "last_attempt_at": r.last_attempt_at,
        "task_index":      r.task_index,
        "total_tasks":     r.total_tasks,
    }


def _chat_to_dict(r: DBChatMessage) -> dict:
    return {
        "id":          r.chat_id,
        "sender_id":   r.sender_id,
        "sender_name": r.sender_name,
        "content":     r.content,
        "chat_type":   r.chat_type,
        "target_id":   r.target_id,
        "timestamp":   r.timestamp,
    }


def _doubt_to_dict(r: DBDoubt) -> dict:
    return {
        "id":           r.doubt_id,
        "student_id":   r.student_id,
        "student_name": r.student_name,
        "text":         r.question,
        "answer":       r.answer,
        "resolved":     r.resolved,
        "created_at":   r.created_at,
        "resolved_at":  r.resolved_at,
    }
