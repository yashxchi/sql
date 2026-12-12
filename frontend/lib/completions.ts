// Basic SQL autocomplete for Monaco — by YASHXCHI
import type { Monaco } from "@monaco-editor/react";
import type { Engine, Table } from "./api";

const COMMON = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "INSERT INTO", "VALUES", "UPDATE", "SET",
  "DELETE FROM", "CREATE DATABASE", "DROP DATABASE", "USE", "CREATE TABLE", "ALTER TABLE", "ADD", "DROP TABLE", "TRUNCATE TABLE", "JOIN", "INNER JOIN", "LEFT JOIN",
  "RIGHT JOIN", "FULL OUTER JOIN", "CROSS JOIN", "ON", "AS", "DISTINCT", "UNION", "UNION ALL", "INTERSECT", "IN", "NOT",
  "NULL", "IS NULL", "IS NOT NULL", "AND", "OR", "BETWEEN", "LIKE", "EXISTS", "CASE", "WHEN", "THEN", "ELSE", "END", "ASC",
  "DESC", "PRIMARY KEY", "FOREIGN KEY", "REFERENCES", "DEFAULT", "UNIQUE", "CHECK", "CREATE INDEX", "CREATE VIEW", "INT",
  "VARCHAR", "DECIMAL", "DATE", "BEGIN", "COMMIT", "ROLLBACK", "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "UPPER",
  "LOWER", "SUBSTRING", "COALESCE", "CAST"];
const MSSQL = ["TOP", "LEN", "GETDATE", "ISNULL", "DATEDIFF", "DATEADD", "NVARCHAR", "IDENTITY(1,1)", "OFFSET", "FETCH NEXT",
  "PRINT", "GO", "DECLARE", "CHARINDEX", "STRING_AGG", "WAITFOR DELAY", "BEGIN TRANSACTION", "SELECT TOP 10 * FROM"];
const MYSQL = ["LIMIT", "CURDATE", "NOW", "IFNULL", "LENGTH", "AUTO_INCREMENT", "CONCAT", "GROUP_CONCAT", "SHOW TABLES", "SHOW DATABASES",
  "DESCRIBE", "DATE_ADD", "DATEDIFF", "START TRANSACTION", "SLEEP"];

export function registerCompletions(
  monaco: Monaco,
  ctx: () => { engine: Engine; tables: Table[]; dbs: string[] },
) {
  const disposables = ["sql", "mysql"].map((lang) =>
    monaco.languages.registerCompletionItemProvider(lang, {
      triggerCharacters: ["."],
      provideCompletionItems(model, position) {
        const w = model.getWordUntilPosition(position);
        const range = { startLineNumber: position.lineNumber, endLineNumber: position.lineNumber, startColumn: w.startColumn, endColumn: w.endColumn };
        const { engine, tables, dbs } = ctx();
        const K = monaco.languages.CompletionItemKind;
        const items = [
          ...dbs.map((d) => ({ label: d, kind: K.Module, insertText: d, detail: "database", range })),
          ...tables.map((t) => ({ label: t.name, kind: K.Struct, insertText: t.name, detail: "table", range })),
          ...tables.flatMap((t) => t.columns.map((c) => ({
            label: c.name, kind: K.Field, insertText: c.name, detail: `${t.name}.${c.name} · ${c.type}`, range,
          }))),
          ...[...COMMON, ...(engine === "mssql" ? MSSQL : MYSQL)].map((k) => ({
            label: k, kind: K.Keyword, insertText: k, range, sortText: "z" + k,
          })),
        ];
        return { suggestions: items };
      },
    }),
  );
  return () => disposables.forEach((d) => d.dispose());
}
