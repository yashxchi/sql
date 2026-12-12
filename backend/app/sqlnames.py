"""Tiny SQL tokenizer + per-student database namespacing. — YASHXCHI

Students write `CREATE DATABASE School; USE School;` exactly like on a real server. Behind the scenes every database
belongs to one student and lives under the private name `s_<id>__School`. This module rewrites ONLY database-name
positions (CREATE/DROP/ALTER DATABASE, USE, and `db.table` / `db.schema.table` qualifiers) and the engines strip the
prefix again from everything shown to the student. The rewritten SQL is then executed by the real engine.
"""
import re
from dataclasses import dataclass


class UserError(Exception):
    """An error message that is safe to show to the student as-is."""


@dataclass
class Tok:
    kind: str  # ws | comment | string | qident | word | num | punct
    text: str
    start: int
    end: int


NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
NEEDS_DB_LIST = re.compile(r"\.|\b(USE|DATABASE|SCHEMA)\b", re.I)


def _scan_quoted(sql, i, q, backslash):
    j, n = i + 1, len(sql)
    while j < n:
        ch = sql[j]
        if backslash and ch == "\\":
            j += 2
            continue
        if ch == q:
            if j + 1 < n and sql[j + 1] == q:
                j += 2
                continue
            return j + 1
        j += 1
    return n


def tokenize(sql, mysql):
    toks, i, n = [], 0, len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            j = i
            while j < n and sql[j].isspace():
                j += 1
            kind = "ws"
        elif sql.startswith("--", i) or (mysql and c == "#"):
            j = sql.find("\n", i)
            j, kind = (n if j < 0 else j), "comment"
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            j, kind = (n if j < 0 else j + 2), "comment"
        elif c == "'" or (mysql and c == '"'):
            j, kind = _scan_quoted(sql, i, c, mysql), "string"
        elif (mysql and c == "`") or (not mysql and c == '"'):
            j, kind = _scan_quoted(sql, i, c, False), "qident"
        elif not mysql and c == "[":
            j = i + 1
            while j < n:
                if sql[j] == "]":
                    if j + 1 < n and sql[j + 1] == "]":
                        j += 2
                        continue
                    j += 1
                    break
                j += 1
            kind = "qident"
        elif c.isalpha() or c in "_@" or (c == "#" and not mysql):
            j = i + 1
            while j < n and (sql[j].isalnum() or sql[j] in "_$@#"):
                j += 1
            kind = "word"
        elif c.isdigit():
            j = i + 1
            while j < n and (sql[j].isalnum() or sql[j] == "."):
                j += 1
            kind = "num"
        else:
            j, kind = i + 1, "punct"
        toks.append(Tok(kind, sql[i:j], i, j))
        i = j
    return toks


def _sig(toks):
    return [t for t in toks if t.kind not in ("ws", "comment")]


def _up(t):
    return t.text.upper() if t.kind == "word" else ""


def ident_value(t):
    if t.kind == "word":
        return t.text
    if t.kind == "qident":
        q = t.text[-1]
        return t.text[1:-1].replace(q + q, q)
    return None


def _requote(t, name):
    if t.kind == "word":
        return name
    o, c = t.text[0], t.text[-1]
    return o + name.replace(c, c + c) + c


@dataclass
class Prepared:
    sql: str
    created: list


def prepare(sql, mysql, prefix, known):
    """Rewrite database names to the student's private namespace."""
    toks = tokenize(sql, mysql)
    s = _sig(toks)
    norm = (lambda x: x) if mysql else (lambda x: x.lower())
    targets, created = set(), []

    for i, t in enumerate(s):  # CREATE / DROP / ALTER DATABASE <names>
        if not (_up(t) == "DATABASE" or (mysql and _up(t) == "SCHEMA")) or i == 0:
            continue
        verb = _up(s[i - 1])
        if verb not in ("CREATE", "DROP", "ALTER"):
            continue
        j = i + 1
        if j < len(s) and _up(s[j]) == "IF":
            j += 1
            if j < len(s) and _up(s[j]) == "NOT":
                j += 1
            if j < len(s) and _up(s[j]) == "EXISTS":
                j += 1
        while j < len(s):
            v = ident_value(s[j])
            if v is None or _up(s[j]) == "CURRENT":
                break
            if verb == "CREATE":
                if not NAME_OK.match(v):
                    raise UserError(f"'{v}' is not a valid database name. Use letters, digits and underscores, "
                                    "starting with a letter (max 40 characters).")
                created.append(v)
            targets.add(id(s[j]))
            j += 1
            if not mysql and verb == "DROP" and j < len(s) and s[j].text == ",":
                j += 1
                continue
            break

    kn = {norm(x) for x in known} | {norm(x) for x in created}
    for i, t in enumerate(s):
        if id(t) in targets:
            continue
        v = ident_value(t)
        if v is None or norm(v) not in kn:
            continue
        if _up(s[i - 1]) == "USE" if i else False:
            targets.add(id(t))
            continue
        if i and s[i - 1].text == ".":
            continue
        if i + 1 >= len(s) or s[i + 1].text != ".":
            continue
        if not mysql:  # T-SQL: only db.schema.object or db..object is a database qualifier
            k = i + 2
            three = (k < len(s) and s[k].text == ".") or (k + 1 < len(s) and ident_value(s[k]) is not None and s[k + 1].text == ".")
            if not three:
                continue
        targets.add(id(t))

    strs = set()  # DB_ID('School') / DB_ID(N'School') -> point at the student's private name
    for i, t in enumerate(s):
        if not mysql and _up(t) == "DB_ID" and i + 2 < len(s) and s[i + 1].text == "(":
            j = i + 3 if _up(s[i + 2]) == "N" else i + 2
            if j < len(s) and s[j].kind == "string" and norm(s[j].text[1:-1]) in kn:
                strs.add(id(s[j]))

    out = []
    for t in toks:
        if id(t) in strs:
            out.append("'" + prefix + t.text[1:-1] + "'")
        else:
            out.append(_requote(t, prefix + ident_value(t)) if id(t) in targets else t.text)
    return Prepared("".join(out), list(dict.fromkeys(created)))


# ---- SQL Server: GO batches and CREATE/DROP DATABASE statements ---------------------------------
GO_RE = re.compile(r"(?im)^[ \t]*GO[ \t]*(?:\d+)?[ \t]*(?:--.*)?$")
REAL_OK = re.compile(r"^[A-Za-z0-9_]+$")
NESTED_CREATE = ("CREATE DATABASE must be its own statement in SQLLab (not inside IF / BEGIN blocks or dynamic SQL). "
                 "Example:  CREATE DATABASE School;")
OPTIONS_MSG = ("CREATE DATABASE options (file locations, collation, ...) are not supported in SQLLab. "
               "Use the plain form:  CREATE DATABASE School;")


def split_go(sql):
    return GO_RE.split(sql)


def plan_mssql(batch):
    """Split one T-SQL batch into ('sql', text) | ('create', real) | ('drop', [real], if_exists) steps."""
    toks = tokenize(batch, False)
    s = _sig(toks)
    ops, i = [], 0
    while i < len(s):
        u = _up(s[i])
        if u in ("CREATE", "DROP") and i + 1 < len(s) and _up(s[i + 1]) == "DATABASE":
            if not (i == 0 or s[i - 1].text == ";"):
                if u == "CREATE":
                    raise UserError(NESTED_CREATE)
                i += 2
                continue  # nested DROP DATABASE runs natively (the student owns the database)
            j, if_exists = i + 2, False
            if j < len(s) and _up(s[j]) == "IF":
                if u == "CREATE":
                    raise UserError(NESTED_CREATE.replace("must be its own statement", "does not support IF NOT EXISTS; it must be its own statement"))
                j += 1
                if j < len(s) and _up(s[j]) == "EXISTS":
                    j += 1
                if_exists = True
            names = []
            while True:
                v = ident_value(s[j]) if j < len(s) else None
                if v is None or not REAL_OK.match(v):
                    raise UserError(f"A valid database name is expected after {u} DATABASE.")
                names.append(v)
                j += 1
                if u == "DROP" and j < len(s) and s[j].text == ",":
                    j += 1
                    continue
                break
            end = s[j - 1].end
            if j < len(s):
                if s[j].text == ";":
                    end, j = s[j].end, j + 1
                elif "\n" not in batch[s[j - 1].end:s[j].start]:
                    raise UserError(OPTIONS_MSG)
            ops.append((s[i].start, end, u, names, if_exists))
            i = j
            continue
        i += 1

    plan, pos = [], 0
    for start, end, u, names, if_exists in ops:
        seg = batch[pos:start]
        if seg.strip(" \t\r\n;"):
            plan.append(("sql", seg))
        plan.append(("create", names[0]) if u == "CREATE" else ("drop", names, if_exists))
        pos = end
    tail = batch[pos:]
    if tail.strip(" \t\r\n;"):
        plan.append(("sql", tail))
    return plan


BLOCKED_MSSQL = re.compile(
    r"\b(BACKUP|RESTORE)\s+(DATABASE|LOG)\b|\b(OPENROWSET|OPENDATASOURCE|OPENQUERY)\b|\bBULK\s+INSERT\b|\bxp_\w+|"
    r"\bsp_(configure|password|addlogin|addsrvrolemember|attach_db|detach_db|renamedb|OA\w+|addlinkedserver)\b|"
    r"\bALTER\s+(LOGIN|SERVER)\b|\bALTER\s+DATABASE\b[^;]*?\b(ADD|MODIFY|REMOVE)\s+(LOG\s+)?FILE(GROUP)?\b|"
    r"\bALTER\s+DATABASE\b[^;]*?\bMODIFY\s+NAME\b", re.I)
BLOCKED_MYSQL = re.compile(r"\b(SET\s+PASSWORD|ALTER\s+USER|LOAD\s+DATA|INTO\s+(OUTFILE|DUMPFILE)|LOAD_FILE)\b", re.I)


def check_blocked(sql, mysql):
    if (BLOCKED_MYSQL if mysql else BLOCKED_MSSQL).search(sql):
        raise UserError("This command is disabled in SQLLab because it could affect the shared server.")
