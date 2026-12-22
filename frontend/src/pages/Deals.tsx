import { useState } from "react";
import { Link } from "react-router";
import { api, day, type Farm, today, useApi } from "../api";
import { act, Field, Form, State } from "../ui";

const STAGES = [["new", "New"], ["talking", "Talking"], ["quoted", "Quoted"], ["won", "Won"], ["lost", "Lost"]] as const;
const money = (rows: any[]) => Object.entries(rows.reduce((t: Record<string, number>, d) => (d.value ? { ...t, [d.currency]: (t[d.currency] ?? 0) + d.value } : t), {}))
  .map(([c, n]) => `${n.toLocaleString()} ${c}`).join(" + ");

/** The sales team's shared board. Drag a card, or use its menu. */
export default function Deals() {
  const { data, error, reload } = useApi<any[]>("/deals");
  const farms = useApi<Farm[]>("/farms"), staff = useApi<{ id: string; name: string }[]>("/staff");
  const [problem, setProblem] = useState("");
  const [over, setOver] = useState("");
  const move = (id: string, stage: string) => act(async () => { await api(`/deals/${id}`, "PATCH", { stage }); reload(); }, setProblem);
  return (
    <>
      <h1>Deals</h1>
      <p className="muted">{data && money(data.filter((d) => !["won", "lost"].includes(d.stage))) ? `Open: ${money(data.filter((d) => !["won", "lost"].includes(d.stage)))}` : "Shared by the whole sales team."}</p>
      <State error={error || problem} loading={!data && !error} />
      <details className="card"><summary>Add a deal</summary>
        <Form button="Add deal" clear onSubmit={async (v) => { await api("/deals", "POST", { ...Object.fromEntries(Object.entries(v).filter(([, x]) => x !== "")), ...(v.value ? { value: Number(v.value) } : {}) }); reload(); }}>
          <div className="inline">
            <Field label="What for"><input name="title" required placeholder="Seed order, soil sampling" /></Field>
            <Field label="Farm"><select name="farm_id"><option value="">No farm</option>{farms.data?.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select></Field>
            <Field label="Value"><input name="value" type="number" min="0.01" step="any" /></Field>
            <Field label="Currency"><select name="currency"><option>USD</option><option>CAD</option></select></Field>
            <Field label="Expected by"><input name="close_on" type="date" /></Field>
            <Field label="Who"><select name="owner_id"><option value="">Anyone</option>{staff.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
          </div></Form></details>
      <div className="board">
        {STAGES.map(([key, label]) => {
          const rows = (data ?? []).filter((d) => d.stage === key);
          return (
            <section key={key} className={over === key ? "over" : ""} onDragOver={(e) => { e.preventDefault(); setOver(key); }} onDragLeave={() => setOver("")}
              onDrop={(e) => { setOver(""); const id = e.dataTransfer.getData("text/plain"); if (data?.some((d) => d.id === id)) move(id, key); }}>
              <h3>{label} <span className="muted">{rows.length}</span></h3><p className="muted">{money(rows)}</p>
              {rows.map((d) => (
                <article key={d.id} className="card tilt" draggable onDragStart={(e) => e.dataTransfer.setData("text/plain", d.id)}>
                  <strong>{d.title}</strong>
                  <p>{d.value ? `${d.value.toLocaleString()} ${d.currency}` : <span className="muted">No value yet</span>}
                    {d.close_on && <><br /><span className={d.close_on < today() && !["won", "lost"].includes(key) ? "bad" : "muted"}>by {day(d.close_on)}</span></>}
                    {d.farm_name && <><br /><Link to={`/farms/${d.farm_id}`}>{d.farm_name}</Link></>}{d.owner_name && <><br /><span className="muted">{d.owner_name}</span></>}</p>
                  <div className="row"><select aria-label={`Stage of ${d.title}`} value={d.stage} onChange={(e) => move(d.id, e.target.value)}>{STAGES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
                    <button className="link" onClick={() => confirm(`Delete ${d.title}?`) && act(async () => { await api(`/deals/${d.id}`, "DELETE"); reload(); }, setProblem)}>Delete</button></div>
                </article>
              ))}
            </section>
          );
        })}
      </div>
    </>
  );
}
