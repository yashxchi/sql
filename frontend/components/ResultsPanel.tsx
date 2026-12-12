// Results + Messages — by YASHXCHI
import type { Cell, QueryResponse } from "@/lib/api";

export type ResultTab = "results" | "messages";
interface Props {
  resp: QueryResponse | null;
  running: boolean;
  tab: ResultTab;
  onTab: (t: ResultTab) => void;
}

const NUMERIC = /^-?\d+(\.\d+)?$/;
const isNum = (v: Cell) => typeof v === "number" || (typeof v === "string" && NUMERIC.test(v));

export default function ResultsPanel({ resp, running, tab, onTab }: Props) {
  const total = resp ? resp.results.reduce((n, r) => n + r.rowCount, 0) : 0;
  return (
    <section className="results" aria-label="Results">
      <div className="rtabs">
        <button className={tab === "results" ? "on" : ""} onClick={() => onTab("results")}>
          Results{resp && resp.results.length ? ` (${total})` : ""}
        </button>
        <button className={tab === "messages" ? "on" : ""} onClick={() => onTab("messages")}>
          Messages{resp?.error ? " ●" : ""}
        </button>
        <span className="rstat">
          {running ? "Executing…" : resp ? `${resp.ok ? "✔" : "✖"} ${total} row${total === 1 ? "" : "s"} · ${resp.elapsedMs} ms` : ""}
        </span>
      </div>
      <div className="rbody">
        {tab === "results" && (
          <>
            {!resp && !running && <div className="empty">Run a query to see results here. Press Ctrl+Enter or tap Run.</div>}
            {resp && !resp.results.length && !running && (
              <div className="empty">{resp.error ? "The query failed. See Messages." : "The command ran but returned no result set."}</div>
            )}
            {resp?.results.map((rs, i) => (
              <div className="tableWrap" key={i}>
                <table>
                  <thead>
                    <tr><th className="rn">#</th>{rs.columns.map((c, j) => <th key={j}>{c}</th>)}</tr>
                  </thead>
                  <tbody>
                    {rs.rows.map((row, r) => (
                      <tr key={r}>
                        <td className="rn">{r + 1}</td>
                        {row.map((v, c) => (
                          <td key={c} className={v === null ? "nul" : isNum(v) ? "num" : ""}>{v === null ? "NULL" : String(v)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="rcount">{rs.rowCount} record{rs.rowCount === 1 ? "" : "s"}{rs.truncated ? " (limited)" : ""}</div>
              </div>
            ))}
          </>
        )}
        {tab === "messages" && (
          <div className="msgs">
            {!resp && <div className="empty">No messages yet.</div>}
            {resp?.messages.map((m, i) => <div key={i} className="msg">{m}</div>)}
            {resp?.error && <div className="msg err">{resp.error}</div>}
            {resp && !resp.error && <div className="msg ok">Completed in {resp.elapsedMs} ms.</div>}
          </div>
        )}
      </div>
    </section>
  );
}
