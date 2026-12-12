"use client";
// SQLLab main screen — by YASHXCHI
import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Monaco, OnMount } from "@monaco-editor/react";
import { api, DbInfo, Engine, QueryResponse } from "@/lib/api";
import { registerCompletions } from "@/lib/completions";
import Explorer from "./Explorer";
import ResultsPanel, { ResultTab } from "./ResultsPanel";

const Editor = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => <div className="empty">Loading editor…</div>,
});

const DEFAULT_SQL = "SELECT * FROM Employees;";
type Pane = "editor" | "results";

export default function Playground() {
  const [engine, setEngine] = useState<Engine>("mssql");
  const [dbs, setDbs] = useState<DbInfo[]>([]);
  const [current, setCurrent] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [resp, setResp] = useState<QueryResponse | null>(null);
  const [pane, setPane] = useState<Pane>("editor");
  const [rtab, setRtab] = useState<ResultTab>("results");
  const [drawer, setDrawer] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [hasSelection, setHasSelection] = useState(false);

  const editorRef = useRef<Parameters<OnMount>[0] | null>(null);
  const runRef = useRef<() => void>(() => {});
  const ctxRef = useRef({ engine, tables: [] as DbInfo["tables"], dbs: [] as string[] });
  const loadSeq = useRef(0);
  const cur = dbs.find((d) => d.name === current);
  ctxRef.current = { engine, tables: cur ? cur.tables : dbs.flatMap((d) => d.tables), dbs: dbs.map((d) => d.name) };

  useEffect(() => {
    const saved = localStorage.getItem("sqllab.engine");
    if (saved === "mysql" || saved === "mssql") setEngine(saved);
    const mq = window.matchMedia("(max-width: 899px)");
    const on = () => setMobile(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  const loadSchema = useCallback(async (e: Engine, reset = false) => {
    const seq = ++loadSeq.current;
    setLoading(true); setLoadErr(null);
    try {
      const s = reset ? await api.reset(e) : await api.schema(e);
      if (seq !== loadSeq.current) return;
      setDbs(s.databases); setCurrent(s.current);
    } catch (err) {
      if (seq === loadSeq.current) setLoadErr((err as Error).message);
    } finally {
      if (seq === loadSeq.current) setLoading(false);
    }
  }, []);

  useEffect(() => { loadSchema(engine); }, [engine, loadSchema]);

  const run = useCallback(async () => {
    const ed = editorRef.current;
    if (!ed || running) return;
    const sel = ed.getSelection();
    const model = ed.getModel();
    const sql = sel && !sel.isEmpty() && model ? model.getValueInRange(sel) : ed.getValue();
    setPane("results");
    if (!sql.trim()) {
      setResp({ ok: false, results: [], messages: [], error: "Nothing to run. Write a query first.", elapsedMs: 0 });
      setRtab("messages");
      return;
    }
    setRunning(true);
    try {
      const r = await api.query(engine, sql);
      setResp(r);
      if (r.database !== undefined) setCurrent(r.database);
      setRtab(r.error ? "messages" : r.results.length ? "results" : "messages");
      if (/\b(create|alter|drop|rename)\b|\bselect\b[\s\S]*\binto\b/i.test(sql)) loadSchema(engine);
    } catch (err) {
      setResp({ ok: false, results: [], messages: [], error: (err as Error).message, elapsedMs: 0 });
      setRtab("messages");
    } finally {
      setRunning(false);
    }
  }, [engine, running, loadSchema]);
  runRef.current = run;

  const onMount: OnMount = (editor, monaco: Monaco) => {
    editorRef.current = editor;
    editor.onDidChangeCursorSelection(() => {
      const selection = editor.getSelection();
      setHasSelection(Boolean(selection && !selection.isEmpty()));
    });
    editor.setValue(localStorage.getItem("sqllab.sql") || DEFAULT_SQL);
    editor.onDidChangeModelContent(() => localStorage.setItem("sqllab.sql", editor.getValue()));
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runRef.current());
    editor.addCommand(monaco.KeyCode.F5, () => runRef.current());
    registerCompletions(monaco, () => ctxRef.current);
  };

  const clear = () => {
    editorRef.current?.setValue("");
    editorRef.current?.focus();
  };

  const reset = async () => {
    if (!window.confirm("Reset everything? All your databases and changes will be deleted and StudentDB will be restored to the original sample data.")) return;
    setResp(null);
    await loadSchema(engine, true);
    setResp({ ok: true, results: [], messages: ["All databases were reset. StudentDB has the original sample data again."], error: null, elapsedMs: 0 });
    setRtab("messages");
  };

  const pickTable = (db: string, name: string) => {
    editorRef.current?.setValue(db === current ? `SELECT * FROM ${name};` : `USE ${db};\nSELECT * FROM ${name};`);
    setDrawer(false); setPane("editor");
  };
  const pickDb = (db: string) => {
    editorRef.current?.setValue(`USE ${db};`);
    setDrawer(false); setPane("editor");
  };

  const switchEngine = (e: Engine) => {
    localStorage.setItem("sqllab.engine", e);
    setEngine(e); setResp(null);
  };

  return (
    <div className="app">
      <header className="topbar">
        <button className="btn icon menu" aria-label="Toggle Database Explorer" onClick={() => setDrawer((d) => !d)}>☰</button>
        <div className="brand">SQLLab<span className="by">by YASHXCHI</span></div>
        <select className="engine" value={engine} onChange={(e) => switchEngine(e.target.value as Engine)} aria-label="Database engine">
          <option value="mssql">SQL Server (T-SQL)</option>
          <option value="mysql">MySQL</option>
        </select>
        <div className="actions desk">
          <button className="btn run" onClick={run} disabled={running || loading}>{running ? "Running…" : hasSelection ? "▶ Run selection" : "▶ Run"}</button>
          <button className="btn" onClick={clear}>Clear</button>
          <button className="btn" onClick={reset} disabled={loading}>Reset all</button>
        </div>
      </header>

      <div className="main">
        {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
        <div className={`explorerWrap ${drawer ? "open" : ""}`}>
          <Explorer engine={engine} current={current} databases={dbs} loading={loading} error={loadErr}
            onRetry={() => loadSchema(engine)} onPickTable={pickTable} onPickDb={pickDb} />
        </div>

        <main className="center" data-pane={pane}>
          <div className="mtabs">
            <button className={pane === "editor" ? "on" : ""} onClick={() => setPane("editor")}>Editor</button>
            <button className={pane === "results" ? "on" : ""} onClick={() => setPane("results")}>
              Results{resp ? (resp.error ? " ✖" : " ✔") : ""}
            </button>
          </div>
          <div className="editorWrap">
            <Editor
              height="100%"
              language={engine === "mysql" ? "mysql" : "sql"}
              theme="vs-dark"
              onMount={onMount}
              options={{
                fontSize: mobile ? 16 : 14, minimap: { enabled: false }, lineNumbers: "on", lineNumbersMinChars: 3,
                glyphMargin: false, folding: false, wordWrap: "on", scrollBeyondLastLine: false, automaticLayout: true,
                tabSize: 2, insertSpaces: true, autoIndent: "full", padding: { top: 10 },
                quickSuggestions: { other: true, comments: false, strings: false },
                acceptSuggestionOnEnter: "off", renderLineHighlight: "line", overviewRulerLanes: 0,
                fontFamily: "'JetBrains Mono','Cascadia Code',Consolas,monospace",
              }}
            />
            <div className="wm" aria-hidden>YASHXCHI</div>
          </div>
          <ResultsPanel resp={resp} running={running} tab={rtab} onTab={setRtab} />
        </main>
      </div>

      <div className="mbar">
        <button className="btn" onClick={clear}>Clear</button>
        <button className="btn run big" onClick={run} disabled={running || loading}>{running ? "Running…" : hasSelection ? "▶ Run selection" : "▶ Run"}</button>
        <button className="btn" onClick={reset} disabled={loading}>Reset</button>
      </div>
      <footer className="status">
        <span>{engine === "mssql" ? "Microsoft SQL Server" : "MySQL"} · {current ?? "no database selected"}</span>
        <span>SQLLab © YASHXCHI</span>
      </footer>
    </div>
  );
}
