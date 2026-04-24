"""
store.py  —  ClassMind in-memory data store  (DB-integrated)

The in-memory `sessions` dict remains the source of truth for live
WebSocket performance. After every mutation, a background asyncio task
persists the change to PostgreSQL via db_ops.py.

Public interface is UNCHANGED — all imports in main.py still work.
"""
import time, uuid, random, string, asyncio
from typing import Dict

# ── global store ──────────────────────────────────────────────────
sessions: Dict[str, dict] = {}   # session_code -> session dict

# ── id helpers ────────────────────────────────────────────────────
def gen_code() -> str:
    for _ in range(20):
        c = "".join(random.choices(string.digits, k=6))
        if c not in sessions:
            return c
    raise RuntimeError("Cannot generate unique code")

def gen_id(prefix="") -> str:
    return prefix + uuid.uuid4().hex[:8]

def now() -> float:
    return time.time()

# ── session factory ───────────────────────────────────────────────
def new_session(code: str, teacher_name: str) -> dict:
    return {
        "code":             code,
        "teacher_name":     teacher_name,
        "status":           "waiting",   # waiting|active|paused|ended
        "mode":             "live",      # live|test
        "created_at":       now(),
        # websockets (never persisted)
        "teacher_ws":       None,
        "ws_clients":       {},          # student_id -> WebSocket
        # roster
        "students":         {},          # student_id -> student dict
        "waiting_room":     [],          # [student_id, ...]
        "kicked":           set(),
        "allowed_students": set(),
        "active_rolls":     set(),
        # tasks
        "tasks":            [],
        "current_task_idx": -1,
        "responses":        {},          # task_id -> {student_id -> response}
        "delivery_seq":     0,
        "task_deliveries":  {},
        "student_current_task": {},
        # groups
        "groups":           [],
        # communication
        "chat_messages":    [],
        "doubts":           [],
        "raised_hands":     [],
        # content
        "content_files":    {},
        "quiz":             None,
        # test mode
        "test_state": {
            "active":        False,
            "start_time":    None,
            "duration_secs": 0,
            "task_ids":      [],
            "submitted":     set(),
            "scores":        {},
            "leaderboard":   [],
            "quiz":          None,
            "answers":       {},
        },
    }

# ── student factory ───────────────────────────────────────────────
def new_student(name: str, anonymous: bool = True) -> dict:
    sid = gen_id()
    return {
        "id":             sid,
        "name":           name,
        "real_name":      name,
        "anonymous":      anonymous,
        "status":         "waiting",
        "score":          0,
        "correct":        0,
        "total_answered": 0,
        "hint_requests":  0,
        "joined_at":      now(),
        "last_seen":      now(),
        "allowed_students": set(),
        "active_rolls": set(),
        # coding analytics
        "coding_score":       0,
        "coding_submitted":   False,
        "test_cases_passed":  0,
        "total_test_cases":   0,
        "coding_time_taken":  0,
    }

# ── task factory ──────────────────────────────────────────────────
def new_task(d: dict) -> dict:
    return {
        "id":              gen_id("t"),
        "question":        d.get("question", ""),
        "type":            d.get("type", "mcq"),
        "options":         d.get("options", []),
        "correct_answer":  d.get("correct_answer", d.get("answer", "")),
        "topic":           d.get("topic", "General"),
        "difficulty":      d.get("difficulty", "medium"),
        "hint":            d.get("hint"),
        "hint_visibility": d.get("hint_visibility", "on_request"),
        "time_limit":      d.get("time_limit"),
        "long_answer":     bool(d.get("long_answer", False)),
        "content_file":    d.get("content_file"),
        "created_at":      now(),
    }

# ── helpers ───────────────────────────────────────────────────────
DIFF_SCORE = {"easy": 5, "medium": 10, "hard": 20}

def score_for(task: dict) -> int:
    return DIFF_SCORE.get(task.get("difficulty", "medium"), 10)

def safe_task(task: dict) -> dict:
    """Strip correct_answer and hide hint unless visibility=always."""
    t = {k: v for k, v in task.items() if k != "correct_answer"}
    t["id"] = str(t.get("id") or "")
    t["question"] = str(t.get("question") or "")
    t["type"] = str(t.get("type") or "mcq")
    t["options"] = t.get("options") or []
    t["topic"] = str(t.get("topic") or "General")
    t["difficulty"] = str(t.get("difficulty") or "medium")
    t["hint_visibility"] = str(t.get("hint_visibility") or "on_request")
    if t.get("hint_visibility") != "always":
        t["hint"] = None
    return t

def get_session(code: str):
    """Return session or None."""
    return sessions.get(code)


# ── background DB sync helpers ────────────────────────────────────
# Called from main.py via asyncio.create_task() — never blocks.

def _bg(coro):
    """Schedule a coroutine as a background task safely."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.create_task(coro)
    except RuntimeError:
        pass  # No running loop (e.g. during tests) — silently skip


def db_sync_session(code: str):
    """Fire-and-forget: persist session metadata to DB."""
    from db_ops import persist_session
    s = sessions.get(code)
    if s:
        _bg(persist_session(code, s))


def db_sync_student(code: str, student: dict):
    """Fire-and-forget: persist one student to DB."""
    from db_ops import persist_student
    _bg(persist_student(code, student))


def db_sync_task(code: str, task: dict, sequence: int = 0):
    """Fire-and-forget: persist one task to DB."""
    from db_ops import persist_task
    _bg(persist_task(code, task, sequence))


def db_sync_delivery(code: str, delivery: dict):
    """Fire-and-forget: persist a task delivery record to DB."""
    from db_ops import persist_delivery
    _bg(persist_delivery(code, delivery))


def db_sync_response(code: str, task_id: str, student_id: str, response: dict, score: int = 0):
    """Fire-and-forget: persist a student response to DB."""
    from db_ops import persist_response
    _bg(persist_response(code, task_id, student_id, response, score))


def db_sync_chat(code: str, msg: dict):
    """Fire-and-forget: persist a chat message to DB."""
    from db_ops import persist_chat
    _bg(persist_chat(code, msg))


def db_sync_doubt(code: str, doubt: dict):
    """Fire-and-forget: persist a doubt to DB."""
    from db_ops import persist_doubt
    _bg(persist_doubt(code, doubt))


def db_sync_event(code: str, student_id: str, event_type: str, metadata: dict = None):
    """Fire-and-forget: persist a classroom event to DB."""
    from db_ops import persist_event
    _bg(persist_event(code, student_id, event_type, metadata))
