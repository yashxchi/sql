# SQLLab — Online SQL Playground
**by YASHXCHI** · Practice SQL Server (T-SQL) and MySQL on real engines. No installs, no accounts.

```
Browser (GitHub Pages)  ──HTTPS──▶  Caddy ▶ FastAPI ──▶ MySQL 8.4         (real engine)
 Next.js + Monaco                                  └──▶ SQL Server 2022    (real engine, Express)
```
Each student gets a private session token (browser-local) → their own database `s_<id>` and their own DB login on each engine,
restricted to that database. Queries run with that login, never with admin credentials. Idle databases are dropped after 24 h.

## Run locally
```bash
cp .env.example .env            # fill in secrets
docker compose up -d --build    # API on http://localhost:8000 (SQL Server needs ~2 GB RAM, x86-64)
cd frontend && npm install && npm run dev      # http://localhost:3000
python scripts/smoke_test.py http://localhost:8000   # runs SELECT/INSERT/UPDATE/DELETE/DDL/JOIN/UNION/timeout/limit/isolation on both engines
```

## Deploy
1. **Frontend → GitHub Pages.** Repo *Settings → Pages → Source: GitHub Actions*. Add repo **variable** `API_URL` (e.g. `https://api.example.com`). Push to `main`.
2. **Backend → any Linux VPS (≥4 GB RAM, x86-64, Docker installed).** Point a DNS `A` record for `API_DOMAIN` at it. On the server create `~/sqllab/.env` from `.env.example`
   (set `ALLOWED_ORIGINS=https://<user>.github.io`). Add repo **secrets** `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`. Push to `main` → Actions deploys.
   (SQL Server cannot run on GitHub Pages or typical free web hosts; a small VPS is the simplest place for both engines.)

## It behaves like a real server
Students can run `CREATE DATABASE School;`, `USE School;`, `CREATE TABLE`, `ALTER`, `DROP DATABASE`, cross-database queries
(`School.dbo.Pupils` / `School.Pupils`), `SHOW DATABASES` / `sys.databases`, and (T-SQL) `GO` batch separators and `PRINT`.
The selected database is remembered between Runs, exactly like an SSMS session. Each student may own up to 5 databases per engine.

How isolation works: every database is stored as `s_<id>__<Name>`. SQLLab rewrites only database-name positions
(CREATE/DROP/ALTER DATABASE, USE, `db.` qualifiers, `DB_ID('name')`) before the real engine runs the SQL, and strips the prefix
from everything shown back. MySQL students hold a wildcard grant on their own prefix only. SQL Server students cannot create
databases themselves (that would need server-wide rights), so `CREATE/DROP DATABASE` statements are executed by the backend
on their behalf with ownership, size caps (64 MB) and a database limit; everything else runs under the student's own login.

Not supported (clear error shown): `CREATE DATABASE` inside `IF`/`BEGIN` blocks or dynamic SQL, file/collation options on
`CREATE DATABASE` (T-SQL), renaming or resizing databases, BACKUP/RESTORE, linked servers, xp_ procedures, `ALTER LOGIN`/`ALTER USER`.

## Safety limits (env-tunable)
10 s query timeout · 1000 rows max · 20 000 chars per query · one query at a time per student · 20 concurrent queries server-wide ·
3 connections per MySQL student · 64 MB per SQL Server student DB · admin passwords only in server `.env`.
MySQL event scheduler is off. Reset deletes all of a student's databases and restores StudentDB.

## Notes
* Every student starts with a sample database called **StudentDB** (Employees, Departments, Students).
* SQL Server runs as the free **Express** edition (licensed for production; Developer edition is not).
* Monaco loads from the jsDelivr CDN. Ctrl/Cmd+Enter or F5 runs; selected text runs alone.
* Uncommitted transactions don't persist between Runs (each Run is its own connection).
