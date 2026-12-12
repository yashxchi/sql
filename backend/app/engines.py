"""Real MySQL / SQL Server execution with one isolated database + login per student. — YASHXCHI

Isolation model
  * Each student gets their own database `s_<sid>` and their own DB login limited to that database.
  * Student queries always run with THAT login, never with admin credentials.
  * Admin credentials stay in server-side environment variables.
"""
import hashlib
import hmac
import re
import threading
import time
from contextlib import closing

import pymysql
import pymysql.cursors
from pymysql.constants import CLIENT

try:
    import pyodbc
except ImportError:  # allows MySQL-only local development without ODBC installed
    pyodbc = None

from . import config as C
from .seed import SEED_SQL
from .sqlnames import NEEDS_DB_LIST, UserError, check_blocked, plan_mssql, prepare, split_go


STUDENT_DB = "StudentDB"


def user_of(sid: str) -> str:
    return f"s_{sid}"


def prefix_of(sid: str) -> str:
    return f"s_{sid}__"


def like_of(sid: str) -> str:  # LIKE pattern matching every database of this student
    return f"s\\_{sid}\\_\\_%"


def db_password(sid: str) -> str:
    return "Pw1!" + hmac.new(C.SECRET.encode(), b"pw:" + sid.encode(), hashlib.sha256).hexdigest()[:32]


def default_ctx(sid: str) -> str:
    return prefix_of(sid) + STUDENT_DB


def short(sid, real):
    p = prefix_of(sid)
    return real[len(p):] if real and real.startswith(p) else real


def _unmap(out, prefix):
    f = lambda v: v.replace(prefix, "") if isinstance(v, str) else v
    out["messages"] = [f(m) for m in out["messages"]]
    out["error"] = f(out["error"])
    for rs in out["results"]:
        rs["columns"] = [f(c) for c in rs["columns"]]
        rs["rows"] = [[f(v) for v in r] for r in rs["rows"]]
    return out


def _result(sid, results, messages, error, elapsed, ctx):
    out = {"ok": error is None, "results": results, "messages": messages, "error": error, "elapsedMs": elapsed,
           "database": short(sid, ctx), "_ctx": ctx}
    return _unmap(out, prefix_of(sid))


def _jsonable(v):
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if v == v and v not in (float("inf"), float("-inf")) else str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "0x" + bytes(v).hex()
    return str(v)


def _collect(cur, results, messages, is_mssql=False) -> bool:
    """Drain every result set of a batch. Returns True if a result was cut at MAX_ROWS."""
    seen_msgs = 0
    while True:
        if is_mssql:  # PRINT / informational messages
            msgs = list(getattr(cur, "messages", None) or [])
            if len(msgs) < seen_msgs:
                seen_msgs = 0
            for m in msgs[seen_msgs:]:
                messages.append(re.sub(r"^\[Microsoft\]\[ODBC[^\]]*\]\[SQL Server\]", "", str(m[1])).strip())
            seen_msgs = len(msgs)
        if cur.description:
            cols = [d[0] or "(No column name)" for d in cur.description]
            rows = cur.fetchmany(C.MAX_ROWS + 1)
            truncated = len(rows) > C.MAX_ROWS
            rows = rows[: C.MAX_ROWS]
            results.append({
                "columns": cols,
                "rows": [[_jsonable(x) for x in r] for r in rows],
                "truncated": truncated,
                "rowCount": len(rows),
            })
            if truncated:
                messages.append(
                    f"Result limited to the first {C.MAX_ROWS} rows. Add WHERE / TOP / LIMIT to narrow it. "
                    "Any statements after this one were not run."
                )
                return True
        else:
            n = cur.rowcount
            if n is not None and n >= 0:
                messages.append(f"({n} row{'s' if n != 1 else ''} affected)")
            elif is_mssql:
                messages.append("Commands completed successfully.")
        if not cur.nextset():
            return False


def _group_schema(rows):
    tables = {}
    for t, c, d in rows:
        tables.setdefault(t, []).append({"name": c, "type": d})
    return [{"name": t, "columns": cols} for t, cols in tables.items()]


class MySQLEngine:
    name = "mysql"

    def __init__(self):
        self._lock = threading.Lock()

    def _admin(self):
        return pymysql.connect(host=C.MYSQL_HOST, port=C.MYSQL_PORT, user="root", password=C.MYSQL_ROOT_PASSWORD,
                               autocommit=True, connect_timeout=10)

    def _conn(self, sid, database, cursorclass=pymysql.cursors.SSCursor):
        return pymysql.connect(host=C.MYSQL_HOST, port=C.MYSQL_PORT, user=user_of(sid), password=db_password(sid),
                               database=database, client_flag=CLIENT.MULTI_STATEMENTS, autocommit=True,
                               connect_timeout=10, read_timeout=C.QUERY_TIMEOUT + 5, write_timeout=10,
                               charset="utf8mb4", cursorclass=cursorclass)

    def _open(self, sid, ctx):
        try:
            return self._conn(sid, ctx), ctx
        except pymysql.err.OperationalError as e:
            if ctx and e.args and e.args[0] in (1044, 1049):  # the selected database was dropped
                return self._conn(sid, None), None
            raise

    def _real_dbs(self, sid):
        with closing(self._admin()) as a, a.cursor() as c:
            c.execute("SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE %s ORDER BY schema_name",
                      (like_of(sid),))
            return [r[0] for r in c.fetchall()]

    def list_dbs(self, sid):
        return [short(sid, d) for d in self._real_dbs(sid)]

    def ensure(self, sid):
        user, pw, real = user_of(sid), db_password(sid), default_ctx(sid)
        with self._lock, closing(self._admin()) as a, a.cursor() as c:
            c.execute("SELECT 1 FROM mysql.user WHERE User=%s", (user,))
            if c.fetchone():
                return
            try:
                c.execute("CREATE USER %s@'%%' IDENTIFIED BY %s WITH MAX_USER_CONNECTIONS 3", (user, pw))
                c.execute(f"GRANT ALL PRIVILEGES ON `{like_of(sid).replace('%', '%%')}`.* TO %s@'%%'", (user,))
                c.execute(f"CREATE DATABASE `{real}` CHARACTER SET utf8mb4")
                with closing(self._conn(sid, real, pymysql.cursors.Cursor)) as s, s.cursor() as sc:
                    sc.execute(SEED_SQL)
                    while sc.nextset():
                        pass
            except Exception:
                self._drop_all(sid, c)
                raise

    def _drop_all(self, sid, c):
        c.execute("SELECT schema_name FROM information_schema.schemata WHERE schema_name LIKE %s", (like_of(sid),))
        for (d,) in c.fetchall():
            c.execute(f"DROP DATABASE IF EXISTS `{d}`")
        c.execute("DROP USER IF EXISTS %s@'%%'", (user_of(sid),))

    def drop(self, sid):
        with closing(self._admin()) as a, a.cursor() as c:
            self._drop_all(sid, c)

    def schema(self, sid, ctx):
        with closing(self._admin()) as a, a.cursor() as c:
            dbs = {d: {} for d in self._real_dbs(sid)}
            c.execute("SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns "
                      "WHERE table_schema LIKE %s ORDER BY table_schema, table_name, ordinal_position", (like_of(sid),))
            for d, t, col, ty in c.fetchall():
                dbs.setdefault(d, {}).setdefault(t, []).append({"name": col, "type": ty})
        return {"current": short(sid, ctx),
                "databases": [{"name": short(sid, d), "tables": [{"name": t, "columns": cols} for t, cols in tbls.items()]}
                              for d, tbls in dbs.items()]}

    def execute(self, sid, sql, ctx):
        results, messages, error, truncated = [], [], None, False
        t0 = time.perf_counter()
        conn = None
        try:
            check_blocked(sql, True)
            known = self.list_dbs(sid) if NEEDS_DB_LIST.search(sql) else []
            prep = prepare(sql, True, prefix_of(sid), known)
            if len(known) + len({c for c in prep.created if c not in known}) > C.MAX_DATABASES:
                raise UserError(f"You can have at most {C.MAX_DATABASES} databases. Drop one first (DROP DATABASE name;).")
            conn, ctx = self._open(sid, ctx)
        except UserError as e:
            return _result(sid, results, messages, str(e), 0, ctx)
        except Exception as e:
            return _result(sid, results, messages, f"Could not connect: {e}", 0, ctx)

        tid, killed = conn.thread_id(), threading.Event()

        def kill():
            killed.set()
            try:
                with closing(self._admin()) as a, a.cursor() as c:
                    c.execute(f"KILL QUERY {int(tid)}")
            except Exception:
                pass

        timer = threading.Timer(C.QUERY_TIMEOUT, kill)
        timer.start()
        try:
            cur = conn.cursor()
            cur.execute(prep.sql)
            truncated = _collect(cur, results, messages)
        except Exception as e:
            if killed.is_set():
                error = f"Query stopped: it ran longer than {C.QUERY_TIMEOUT} seconds."
            elif isinstance(e, pymysql.MySQLError) and len(e.args) == 2:
                error = f"ERROR {e.args[0]}: {e.args[1]}"
            else:
                error = f"Execution failed: {e}"
        if not truncated and not killed.is_set():  # remember which database the student is "in" (USE ...)
            try:
                c2 = conn.cursor()
                c2.execute("SELECT DATABASE()")
                ctx = c2.fetchone()[0]
            except Exception:
                pass
        elapsed = int((time.perf_counter() - t0) * 1000)
        timer.cancel()
        try:
            conn._force_close() if truncated or error else conn.close()
        except Exception:
            pass
        return _result(sid, results, messages, error, elapsed, ctx)


class MSSQLEngine:
    name = "mssql"

    def __init__(self):
        self._lock = threading.Lock()

    def _cs(self, uid, pwd, database):
        return (f"DRIVER={{ODBC Driver 18 for SQL Server}};SERVER={C.MSSQL_HOST},{C.MSSQL_PORT};"
                f"UID={uid};PWD={{{pwd}}};DATABASE={database};Encrypt=yes;TrustServerCertificate=yes")

    def _admin(self):
        return pyodbc.connect(self._cs("sa", C.MSSQL_SA_PASSWORD, "master"), autocommit=True, timeout=10)

    def _conn(self, sid, database):
        return pyodbc.connect(self._cs(user_of(sid), db_password(sid), database), autocommit=True, timeout=10)

    def _open(self, sid, ctx):
        try:
            return self._conn(sid, ctx or "master"), ctx or "master"
        except pyodbc.Error:
            if ctx and ctx != "master":  # selected database no longer exists
                return self._conn(sid, "master"), "master"
            raise

    def lock_down(self):
        """Hide other students' database names from every login."""
        with closing(self._admin()) as a:
            a.execute("DENY VIEW ANY DATABASE TO public")

    def _real_dbs(self, sid):
        with closing(self._admin()) as a:
            return [r[0] for r in a.execute("SELECT name FROM sys.databases WHERE name LIKE ? ESCAPE '\\' ORDER BY name",
                                            like_of(sid).replace("\\\\", "\\")).fetchall()]

    def list_dbs(self, sid):
        return [short(sid, d) for d in self._real_dbs(sid)]

    def _admin_create(self, sid, real):
        if not real.startswith(prefix_of(sid)) or not re.fullmatch(r"[A-Za-z0-9_]+", real):
            raise UserError("Permission denied.")
        nice, user = short(sid, real), user_of(sid)
        with self._lock, closing(self._admin()) as a:
            dbs = [d.lower() for d in self._real_dbs(sid)]
            if real.lower() in dbs:
                raise UserError(f"Database '{nice}' already exists. Choose a different database name.")
            if len(dbs) >= C.MAX_DATABASES:
                raise UserError(f"You can have at most {C.MAX_DATABASES} databases. Drop one first (DROP DATABASE name;).")
            a.execute(f"CREATE DATABASE [{real}]")
            a.execute(f"ALTER AUTHORIZATION ON DATABASE::[{real}] TO [{user}]")
            for logical in (real, f"{real}_log"):  # cap storage per database
                try:
                    a.execute(f"ALTER DATABASE [{real}] MODIFY FILE (NAME = N'{logical}', MAXSIZE = 64MB)")
                except pyodbc.Error:
                    pass

    def _admin_drop(self, sid, names, if_exists):
        with closing(self._admin()) as a:
            for real in names:
                if not real.startswith(prefix_of(sid)) or not re.fullmatch(r"[A-Za-z0-9_]+", real):
                    raise UserError(f"Cannot drop the database '{real}', because it does not exist or you do not have permission.")
                if a.execute("SELECT DB_ID(?)", real).fetchone()[0] is None:
                    if if_exists:
                        continue
                    raise UserError(f"Cannot drop the database '{short(sid, real)}', because it does not exist or you do not have permission.")
                a.execute(f"ALTER DATABASE [{real}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
                a.execute(f"DROP DATABASE [{real}]")

    def ensure(self, sid):
        user, pw, real = user_of(sid), db_password(sid), default_ctx(sid)
        with closing(self._admin()) as a:
            if a.execute("SELECT 1 FROM sys.server_principals WHERE name = ?", user).fetchone():
                return
            a.execute(f"CREATE LOGIN [{user}] WITH PASSWORD = '{pw}', DEFAULT_DATABASE = [master], CHECK_POLICY = OFF")
        try:
            self._admin_create(sid, real)
            with closing(self._conn(sid, real)) as s:
                cur = s.cursor()
                cur.execute(SEED_SQL)
                while cur.nextset():
                    pass
        except Exception:
            self.drop(sid)
            raise

    def drop(self, sid):
        with closing(self._admin()) as a:
            for real in self._real_dbs(sid):
                a.execute(f"ALTER DATABASE [{real}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
                a.execute(f"DROP DATABASE [{real}]")
            if a.execute("SELECT 1 FROM sys.server_principals WHERE name = ?", user_of(sid)).fetchone():
                a.execute(f"DROP LOGIN [{user_of(sid)}]")

    def schema(self, sid, ctx):
        dbs = []
        with closing(self._admin()) as a:
            for real in self._real_dbs(sid):
                try:
                    rows = a.execute(f"SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE FROM [{real}].INFORMATION_SCHEMA.COLUMNS "
                                     "ORDER BY TABLE_NAME, ORDINAL_POSITION").fetchall()
                except pyodbc.Error:
                    rows = []
                dbs.append({"name": short(sid, real), "tables": _group_schema([tuple(r) for r in rows])})
        return {"current": short(sid, ctx), "databases": dbs}

    def execute(self, sid, sql, ctx):
        results, messages, error = [], [], None
        t0 = time.perf_counter()
        deadline = t0 + C.QUERY_TIMEOUT
        conn, ctx = None, ctx or "master"
        try:
            check_blocked(sql, False)
            known = self.list_dbs(sid) if NEEDS_DB_LIST.search(sql) else []
            prep = prepare(sql, False, prefix_of(sid), known)
            plan = []
            for batch in split_go(prep.sql):
                plan += plan_mssql(batch)
            for step in plan:
                if step[0] == "sql":
                    remaining = deadline - time.perf_counter()
                    if remaining <= 0:
                        raise UserError(f"Query stopped: it ran longer than {C.QUERY_TIMEOUT} seconds.")
                    if conn is None:
                        conn, ctx = self._open(sid, ctx)
                    conn.timeout = max(1, int(remaining + 0.99))
                    cur = conn.cursor()
                    cur.execute(step[1])
                    if _collect(cur, results, messages, is_mssql=True):
                        break
                elif step[0] == "create":
                    self._admin_create(sid, step[1])
                    messages.append("Commands completed successfully.")
                else:  # drop
                    names = {n.lower() for n in step[1]}
                    if conn is not None:
                        here = conn.cursor().execute("SELECT DB_NAME()").fetchone()[0]
                        if here and here.lower() in names:
                            conn.cursor().execute("USE [master]")
                            ctx = "master"
                    if ctx.lower() in names:
                        ctx = "master"
                    self._admin_drop(sid, step[1], step[2])
                    messages.append("Commands completed successfully.")
            if conn is not None:  # remember which database the student is "in" (USE ...)
                try:
                    ctx = conn.cursor().execute("SELECT DB_NAME()").fetchone()[0] or ctx
                except pyodbc.Error:
                    pass
        except UserError as e:
            error = str(e)
        except pyodbc.Error as e:
            text = str(e.args[1]) if len(e.args) > 1 else str(e)
            text = re.sub(r"^\[Microsoft\]\[ODBC[^\]]*\]\[SQL Server\]", "", text).strip()
            error = (f"Query stopped: it ran longer than {C.QUERY_TIMEOUT} seconds." if e.args and str(e.args[0]) == "HYT00"
                     else text)
            if conn is not None:
                try:
                    ctx = conn.cursor().execute("SELECT DB_NAME()").fetchone()[0] or ctx
                except pyodbc.Error:
                    pass
        except Exception as e:
            error = f"Execution failed: {e}"
        elapsed = int((time.perf_counter() - t0) * 1000)
        try:
            conn and conn.close()
        except Exception:
            pass
        return _result(sid, results, messages, error, elapsed, ctx)


ENGINES = {"mysql": MySQLEngine(), "mssql": MSSQLEngine()}
