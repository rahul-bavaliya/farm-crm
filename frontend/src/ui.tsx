import { type FormEvent, type ReactNode, useState } from "react";
import { day, type Section } from "./api";

export const NA = () => <span className="na">Not available</span>;

export function Provenance({ source, url, asOf, retrieved }: { source: string | null; url?: string | null; asOf?: string | null; retrieved?: string | null }) {
  if (!source) return null;
  return (
    <p className="prov">
      Source: {url ? <a href={url} target="_blank" rel="noreferrer">{source}</a> : source}
      {" · "}Data date: {asOf ? (/^\d{4}-\d\d-\d\d/.test(asOf) ? day(asOf) : asOf) : "not stated by the source"}
      {retrieved && <> · Checked {day(retrieved)}</>}
    </p>
  );
}

export function Table({ columns, rows, limit = 12 }: { columns: string[]; rows: ReactNode[][]; limit?: number }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <div className="scroll">
        <table>
          <thead><tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>
            {(all ? rows : rows.slice(0, limit)).map((r, i) => (
              <tr key={i}>{r.map((v, j) => <td key={j}>{v === null || v === undefined || v === "" ? <NA /> : v}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && <button className="link" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${rows.length} rows`}</button>}
    </>
  );
}

export function SectionCard({ s, children }: { s: Section; children?: ReactNode }) {
  return (
    <section className="card">
      <h3>{s.title}</h3>
      {s.status === "ok" ? (
        <>
          {s.note && <p className="note">{s.note}</p>}
          {children}
          <Table columns={s.columns} rows={s.rows} />
        </>
      ) : (
        <p><strong className={s.status === "error" ? "bad" : "na"}>
          {s.status === "error" ? "Could not load" : s.status === "setup" ? "Needs setup" : "Not available"}</strong>. {s.reason}</p>
      )}
      <Provenance source={s.source} url={s.source_url} asOf={s.as_of} retrieved={s.retrieved_at} />
    </section>
  );
}

/** A form that shows its own error, blocks double sends, and clears after success when asked to. */
export function Form({ onSubmit, button, children, clear }: { onSubmit: (v: Record<string, string>) => Promise<unknown>; button: string; children: ReactNode; clear?: boolean }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setError("");
    try {
      await onSubmit(Object.fromEntries(new FormData(form)) as Record<string, string>);
      if (clear) form.reset();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit}>
      {children}
      {error && <p className="bad" role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Working…" : button}</button>
    </form>
  );
}

export const Field = ({ label, children }: { label: string; children: ReactNode }) => <label className="field"><span>{label}</span>{children}</label>;

export const State = ({ error, loading }: { error?: string; loading?: boolean }) =>
  error ? <p className="bad" role="alert">{error}</p> : loading ? <p className="muted">Loading…</p> : null;

export function act(fn: () => Promise<unknown>, setError: (m: string) => void) {
  setError("");
  fn().catch((e: Error) => setError(e.message));
}
