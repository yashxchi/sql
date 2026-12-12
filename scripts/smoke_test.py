#!/usr/bin/env python3
"""SQLLab smoke test — runs real queries through the API on both engines. — YASHXCHI
Usage: python scripts/smoke_test.py [http://localhost:8000] [mysql|mssql ...]
"""
import json, sys, urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
ENGINES = sys.argv[2:] or ["mssql", "mysql"]


def call(path, body=None, token=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", **({"X-Session": token} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def session():
    return call("/api/session", {})["token"]


fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if not cond else ""))
    fails += not cond


def q(engine, tok, sql):
    return call("/api/query", {"engine": engine, "sql": sql}, tok)


for eng in ENGINES:
    print(f"\n== {eng} ==")
    t, t2 = session(), session()
    top = "SELECT TOP 3 * FROM Employees" if eng == "mssql" else "SELECT * FROM Employees LIMIT 3"
    sleep = "WAITFOR DELAY '00:00:30'" if eng == "mssql" else "SELECT SLEEP(30)"
    r = q(eng, t, "SELECT * FROM Employees;"); check("SELECT * FROM Employees", r["ok"] and r["results"][0]["rowCount"] >= 10, r)
    r = q(eng, t, top); check("TOP/LIMIT", r["ok"] and r["results"][0]["rowCount"] == 3, r)
    r = q(eng, t, "INSERT INTO Employees VALUES (99,'Test User',30,'Male','IT',50000);"); check("INSERT", r["ok"], r)
    r = q(eng, t, "UPDATE Employees SET Salary = Salary + 1000 WHERE EmployeeID = 99;"); check("UPDATE", r["ok"], r)
    r = q(eng, t, "DELETE FROM Employees WHERE EmployeeID = 99;"); check("DELETE", r["ok"], r)
    r = q(eng, t, "CREATE TABLE Courses (CourseID INT PRIMARY KEY, Title VARCHAR(50));"); check("CREATE TABLE", r["ok"], r)
    r = q(eng, t, "ALTER TABLE Courses ADD Credits INT;"); check("ALTER TABLE", r["ok"], r)
    r = q(eng, t, "SELECT d.DepartmentName, COUNT(e.EmployeeID) AS Staff FROM Departments d LEFT JOIN Employees e ON e.Department = d.DepartmentName GROUP BY d.DepartmentName ORDER BY Staff DESC;")
    check("JOIN + GROUP BY", r["ok"] and r["results"][0]["rowCount"] == 6, r)
    r = q(eng, t, "SELECT Name FROM Employees WHERE Department='IT' UNION SELECT Name FROM Students WHERE Marks > 90;"); check("UNION", r["ok"] and r["results"][0]["rowCount"] >= 4, r)
    r = q(eng, t, "SELECT Name FROM Employees WHERE Salary > (SELECT AVG(Salary) FROM Employees);"); check("Subquery", r["ok"], r)
    r = q(eng, t, "SELECT 1 AS a; SELECT 2 AS b;"); check("Multiple result sets", r["ok"] and len(r["results"]) == 2, r)
    r = q(eng, t, "SELEC * FROM Employees"); check("Syntax error reported", (not r["ok"]) and r["error"], r)
    r = q(eng, t, "USE StudentDB;\nSELECT COUNT(*) AS n FROM Students;"); check("USE StudentDB accepted", r["ok"], r)
    r = q(eng, t, "SELECT a.EmployeeID FROM Employees a, Employees b, Employees c;")
    check("Row limit (1000)", r["ok"] and r["results"][0]["truncated"] and r["results"][0]["rowCount"] == 1000, r)
    r = q(eng, t, sleep); check("Timeout stops long query", (not r["ok"]) and "longer than" in (r["error"] or ""), r)
    r = q(eng, t2, "SELECT * FROM Courses;"); check("Isolation: other student has no Courses table", not r["ok"], r)
    r = q(eng, t2, "SELECT COUNT(*) FROM Employees;"); check("Isolation: other student still has own seed data", r["ok"], r)
    # ---- real-server behaviour: CREATE DATABASE / USE / cross-database / DROP -------------------
    qual = "School.dbo.Pupils" if eng == "mssql" else "School.Pupils"
    r = q(eng, t, "CREATE DATABASE School;"); check("CREATE DATABASE", r["ok"], r)
    r = q(eng, t, "CREATE DATABASE School;"); check("CREATE DATABASE twice -> 'already exists'", not r["ok"] and "School" in (r["error"] or "") and "s_" not in (r["error"] or ""), r)
    r = q(eng, t, "USE School;"); check("USE School", r["ok"] and r["database"] == "School", r)
    r = q(eng, t, "CREATE TABLE Pupils (Id INT PRIMARY KEY, Name VARCHAR(40)); INSERT INTO Pupils VALUES (1,'Asha'),(2,'Ravi');")
    check("Context persists between runs (table created in School)", r["ok"], r)
    r = q(eng, t, "SELECT * FROM Pupils;"); check("SELECT from School", r["ok"] and r["results"][0]["rowCount"] == 2, r)
    r = q(eng, t, "SELECT * FROM StudentDB." + ("dbo." if eng == "mssql" else "") + "Employees;"); check("Cross-database query", r["ok"] and r["results"][0]["rowCount"] >= 10, r)
    r = q(eng, t, "USE StudentDB; SELECT * FROM " + qual + ";"); check("db-qualified name after USE StudentDB", r["ok"] and r["results"][0]["rowCount"] == 2, r)
    r = q(eng, t, "SHOW DATABASES;" if eng == "mysql" else "SELECT name FROM sys.databases;")
    names = [x[0] for x in r["results"][0]["rows"]] if r["ok"] else []
    check("Database list shows own DBs without internal prefix", "School" in names and "StudentDB" in names and not any(str(n).startswith("s_") for n in names), names)
    r = q(eng, t2, "CREATE DATABASE School;"); check("Another student can create a DB with the same name", r["ok"], r)
    r = q(eng, t2, "SHOW DATABASES;" if eng == "mysql" else "SELECT name FROM sys.databases;")
    r2 = q(eng, t2, "SELECT * FROM " + qual + ";"); check("Isolation: other student's School is a different (empty) database", not r2["ok"], r2)
    for n in ("A1", "A2", "A3", "A4"):
        r = q(eng, t, f"CREATE DATABASE {n};")
    check("Database limit enforced (max 5)", not r["ok"] and "at most" in (r["error"] or ""), r)
    r = q(eng, t, "DROP DATABASE IF EXISTS A1; DROP DATABASE A2;" if eng == "mysql" else "DROP DATABASE IF EXISTS A1;\nDROP DATABASE A2;"); check("DROP DATABASE (several)", r["ok"], r)
    r = q(eng, t, "DROP DATABASE Nope;"); check("DROP missing DB gives readable error", not r["ok"] and "s_" not in (r["error"] or ""), r)
    r = q(eng, t, "USE School;"); r = q(eng, t, "DROP DATABASE School;"); check("DROP the current database", r["ok"], r)
    r = q(eng, t, "SELECT 1 AS still_works;"); check("Connection still usable after dropping current DB", r["ok"] or "database" in (r["error"] or "").lower(), r)
    if eng == "mssql":
        r = q(eng, t, "CREATE DATABASE G1;\nGO\nUSE G1;\nGO\nCREATE TABLE X (a INT);\nGO\nSELECT * FROM X;"); check("GO batch separators", r["ok"], r)
        r = q(eng, t, "PRINT 'hello';"); check("PRINT message", r["ok"] and "hello" in " ".join(r["messages"]), r)
        r = q(eng, t, "BACKUP DATABASE G1 TO DISK='/tmp/x.bak'"); check("BACKUP blocked", not r["ok"], r)
    s = call("/api/reset", {"engine": eng}, t)
    dbs = {d["name"]: [x["name"] for x in d["tables"]] for d in s["databases"]}
    check("Reset restores sample DB and removes extra databases", list(dbs) == ["StudentDB"] and "Employees" in dbs["StudentDB"] and "Courses" not in dbs["StudentDB"], s)

print("\nFAILED:" if fails else "\nALL PASSED", fails or "")
sys.exit(1 if fails else 0)
