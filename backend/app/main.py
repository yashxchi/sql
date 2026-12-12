"""SQLLab API — by YASHXCHI"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import config as C
from .engines import ENGINES, default_ctx

Engine = Literal["mysql", "mssql"]


def _require_engine(engine: str):
    if engine not in C.ENABLED_ENGINES:
        raise HTTPException(503, f"{engine.upper()} is disabled on this SQLLab server.")

# ---- tiny session registry (which student DBs exist, when last used) -------------------------
os.makedirs(C.DATA_DIR, exist_ok=True)
_db = sqlite3.connect(os.path.join(C.DATA_DIR, "sessions.db"), check_same_thread=False)
_db_lock = threading.Lock()
_db.execute("CREATE TABLE IF NOT EXISTS dbs (sid TEXT, engine TEXT, last_seen REAL, PRIMARY KEY (sid, engine))")
_db.execute("CREATE TABLE IF NOT EXISTS ctx (sid TEXT, engine TEXT, db TEXT, PRIMARY KEY (sid, engine))")
_db.commit()


def _get_ctx(sid, engine):
    with _db_lock:
        row = _db.execute("SELECT db FROM ctx WHERE sid=? AND engine=?", (sid, engine)).fetchone()
    return row[0] if row else default_ctx(sid)


def _set_ctx(sid, engine, value):
    with _db_lock:
        _db.execute("INSERT INTO ctx VALUES (?,?,?) ON CONFLICT(sid, engine) DO UPDATE SET db=excluded.db", (sid, engine, value))
        _db.commit()


def _touch(sid, engine):
    with _db_lock:
        _db.execute("INSERT INTO dbs VALUES (?,?,?) ON CONFLICT(sid, engine) DO UPDATE SET last_seen=excluded.last_seen",
                    (sid, engine, time.time()))
        _db.commit()


def _known(sid, engine):
    with _db_lock:
        return _db.execute("SELECT 1 FROM dbs WHERE sid=? AND engine=?", (sid, engine)).fetchone() is not None


def _forget(sid, engine):
    with _db_lock:
        _db.execute("DELETE FROM dbs WHERE sid=? AND engine=?", (sid, engine))
        _db.execute("DELETE FROM ctx WHERE sid=? AND engine=?", (sid, engine))
        _db.commit()


def _cleanup_loop():
    while True:
        time.sleep(1800)
        cutoff = time.time() - C.SESSION_TTL_HOURS * 3600
        with _db_lock:
            old = _db.execute("SELECT sid, engine FROM dbs WHERE last_seen < ?", (cutoff,)).fetchall()
        for sid, engine in old:
            try:
                ENGINES[engine].drop(sid)
                _forget(sid, engine)
            except Exception:
                pass


@asynccontextmanager
async def lifespan(_):
    if "mssql" in C.ENABLED_ENGINES:
        try:
            ENGINES["mssql"].lock_down()
        except Exception:
            pass  # SQL Server may still be starting; harmless to skip
    threading.Thread(target=_cleanup_loop, daemon=True).start()
    yield



app = FastAPI(
    title="SQLLab API — by YASHXCHI",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=C.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



@app.middleware("http")
async def brand(request, call_next):
    resp = await call_next(request)
    resp.headers["X-Powered-By"] = "SQLLab by YASHXCHI"
    return resp


# ---- session tokens ---------------------------------------------------------------------------
def _sign(sid):
    return hmac.new(C.SECRET.encode(), b"sess:" + sid.encode(), hashlib.sha256).hexdigest()[:32]


def sid_from(x_session: str | None) -> str:
    try:
        sid, sig = (x_session or "").split(".")
        if re.fullmatch(r"[0-9a-f]{16}", sid) and hmac.compare_digest(sig, _sign(sid)):
            return sid
    except ValueError:
        pass
    raise HTTPException(401, "Invalid session")


_locks: dict = {}
_slots = threading.BoundedSemaphore(C.MAX_CONCURRENT)


def _ready(engine, sid):
    if not _known(sid, engine):
        ENGINES[engine].ensure(sid)
    _touch(sid, engine)


def _schema(engine, sid):
    _ready(engine, sid)
    return ENGINES[engine].schema(sid, _get_ctx(sid, engine))


class QueryIn(BaseModel):
    engine: Engine
    sql: str = Field(max_length=C.MAX_SQL_CHARS)


class EngineIn(BaseModel):
    engine: Engine



@app.get("/api/health")
def health():
    return {
        "ok": True,
        "app": "SQLLab by YASHXCHI",
        "status": "running",
        "engines": C.ENABLED_ENGINES,
        "max_concurrent_queries": C.MAX_CONCURRENT
    }


@app.post("/api/session")
def new_session():
    sid = secrets.token_hex(8)
    return {"token": f"{sid}.{_sign(sid)}"}


@app.get("/api/schema")
def schema(engine: Engine, x_session: str | None = Header(None)):
    _require_engine(engine)
    sid = sid_from(x_session)
    try:
        return _schema(engine, sid)
    except Exception:
        raise HTTPException(503, "The database engine is not available right now. Please try again in a moment.")


@app.post("/api/query")
def query(body: QueryIn, x_session: str | None = Header(None)):
    _require_engine(body.engine)
    sid = sid_from(x_session)
    lock = _locks.setdefault((sid, body.engine), threading.Lock())
    if not lock.acquire(blocking=False):
        raise HTTPException(429, "A query is already running. Wait for it to finish.")
    if not _slots.acquire(blocking=False):
        lock.release()
        raise HTTPException(503, "The server is busy. Try again in a few seconds.")
    try:
        sql = body.sql
        if not sql.strip(" \t\r\n;"):
            return {"ok": True, "results": [], "messages": ["Nothing to execute."], "error": None, "elapsedMs": 0,
                    "database": None}
        try:
            _ready(body.engine, sid)
        except Exception:
            raise HTTPException(503, "The database engine is not available right now. Please try again in a moment.")
        out = ENGINES[body.engine].execute(sid, sql, _get_ctx(sid, body.engine))
        _set_ctx(sid, body.engine, out.pop("_ctx"))
        return out
    finally:
        _slots.release()
        lock.release()


@app.post("/api/reset")
def reset(body: EngineIn, x_session: str | None = Header(None)):
    _require_engine(body.engine)
    sid = sid_from(x_session)
    try:
        ENGINES[body.engine].drop(sid)
        _forget(sid, body.engine)
        return _schema(body.engine, sid)
    except Exception:
        raise HTTPException(503, "Could not reset the database. Please try again.")
