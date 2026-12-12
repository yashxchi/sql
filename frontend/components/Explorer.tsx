// Database Explorer — by YASHXCHI
import type { DbInfo, Engine } from "@/lib/api";

interface Props {
  engine: Engine;
  current: string | null;
  databases: DbInfo[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onPickTable: (db: string, table: string) => void;
  onPickDb: (db: string) => void;
}

export default function Explorer({ engine, current, databases, loading, error, onRetry, onPickTable, onPickDb }: Props) {
  return (
    <aside className="explorer" aria-label="Database Explorer">
      <div className="paneTitle">Database Explorer</div>
      <div className="tree">
        <div className="node root">{engine === "mssql" ? "SQL Server (T-SQL)" : "MySQL"}</div>
        {loading && <div className="muted pad">Preparing your databases…</div>}
        {error && (
          <div className="pad">
            <div className="errText">{error}</div>
            <button className="btn small" onClick={onRetry}>Try again</button>
          </div>
        )}
        {!loading && !error && databases.length === 0 && (
          <div className="muted pad">No databases yet. Run <code>CREATE DATABASE MyDb;</code></div>
        )}
        {!loading && !error && databases.map((d) => (
          <details key={d.name} open={d.name === current || databases.length === 1} className="lvl1">
            <summary>
              <button className={`tblBtn ${d.name === current ? "cur" : ""}`} onClick={(e) => { e.preventDefault(); onPickDb(d.name); }}
                title={`USE ${d.name}`}>{d.name}</button>
              {d.name === current && <span className="muted"> (current)</span>}
            </summary>
            {d.tables.length === 0 && <div className="muted pad2">No tables</div>}
            {d.tables.map((t) => (
              <details key={t.name} className="lvl2">
                <summary>
                  <button className="tblBtn" onClick={(e) => { e.preventDefault(); onPickTable(d.name, t.name); }}
                    title={`SELECT * FROM ${t.name}`}>{t.name}</button>
                </summary>
                <ul className="cols">
                  {t.columns.map((c) => (
                    <li key={c.name}>{c.name} <span className="muted">{c.type}</span></li>
                  ))}
                </ul>
              </details>
            ))}
          </details>
        ))}
      </div>
    </aside>
  );
}
