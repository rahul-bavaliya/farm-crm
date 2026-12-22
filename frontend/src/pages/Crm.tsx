import { useState } from "react";
import { Link } from "react-router";
import { api, day, type Farm, today, type User, useApi } from "../api";
import { act, Field, Form, State } from "../ui";

type Kind = "contacts" | "tasks" | "activity";
const PATH = { contacts: "/contacts", tasks: "/tasks", activity: "/activities" };
const blank = (v: Record<string, string>) => Object.fromEntries(Object.entries(v).map(([k, x]) => [k, x === "" ? null : x]));

/** Contacts, tasks or notes. On a farm page it is limited to that farm. */
export default function Crm({ kind, user, farmId }: { kind: Kind; user: User; farmId?: string }) {
  const staffUser = user.role !== "farmer";
  const list = useApi<any[]>(PATH[kind] + (farmId ? `?farm_id=${farmId}` : ""));
  const farms = useApi<Farm[]>(farmId ? null : "/farms");
  const staff = useApi<{ id: string; name: string }[]>(kind === "tasks" && staffUser ? "/staff" : null);
  const [error, setError] = useState("");
  const add = async (v: Record<string, string>) => {
    await api(PATH[kind], "POST", { ...blank(v), farm_id: farmId ?? (v.farm_id || null) });
    list.reload();
  };
  const remove = (id: string, what: string) => confirm(`Delete ${what}?`) && act(async () => { await api(`${PATH[kind]}/${id}`, "DELETE"); list.reload(); }, setError);
  const title = { contacts: "Contacts", tasks: "Tasks and follow-ups", activity: "Notes, visits and calls" }[kind];
  const H = farmId ? "h3" : "h1";
  return (
    <div className={farmId ? "card" : ""}>
      <H>{title}</H>
      {!staffUser && <p className="muted">Only you can see these.</p>}
      <div className="cols wide-left">
        <div>
          <State error={list.error || error} loading={!list.data && !list.error} />
          {list.data?.length === 0 && <p className="muted">None yet.</p>}
          <ul className="items">
            {list.data?.map((x) => (
              <li key={x.id} className={x.done_at ? "done" : ""}>
                {kind === "tasks" && <input type="checkbox" checked={!!x.done_at} aria-label={`Done: ${x.title}`}
                  onChange={(e) => { const done = e.target.checked; act(async () => { await api(`/tasks/${x.id}`, "PATCH", { done }); list.reload(); }, setError); }} />}
                <div>
                  {kind === "contacts" && <><strong>{x.name}</strong> {x.relationship && <span className="muted">{x.relationship}</span>}<br />
                    {x.phone && <a href={`tel:${x.phone}`}>{x.phone}</a>} {x.email && <a href={`mailto:${x.email}`}>{x.email}</a>}</>}
                  {kind === "tasks" && <><strong>{x.title}</strong> <span className={!x.done_at && x.due_on && x.due_on < today() ? "bad" : "muted"}>{x.kind}{x.due_on && `, due ${day(x.due_on)}`}{x.assigned_name && `, ${x.assigned_name}`}</span></>}
                  {kind === "activity" && <><span className="muted">{day(x.happened_on)}, {x.kind}, {x.created_name ?? "former user"}</span><p className="body">{x.body}</p></>}
                  {!farmId && x.farm_name && <> <Link to={`/farms/${x.farm_id}`}>{x.farm_name}</Link></>}
                </div>
                <button className="link" onClick={() => remove(x.id, x.name ?? x.title ?? "this entry")}>Delete</button>
              </li>
            ))}
          </ul>
        </div>
        <Form button="Add" onSubmit={add} clear>
          {kind === "contacts" && <>
            <Field label="Name"><input name="name" required /></Field>
            <Field label="Relationship to the farm"><input name="relationship" placeholder="Owner, operator, agronomist" /></Field>
            <Field label="Phone"><input name="phone" type="tel" /></Field>
            <Field label="Email"><input name="email" type="email" /></Field></>}
          {kind === "tasks" && <>
            <Field label="Type"><select name="kind"><option value="task">Task</option><option value="follow-up">Follow-up</option></select></Field>
            <Field label="What needs doing"><input name="title" required /></Field>
            <Field label="Due"><input name="due_on" type="date" /></Field>
            {staffUser && <Field label="Given to"><select name="assigned_to"><option value="">Anyone</option>{staff.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>}</>}
          {kind === "activity" && <>
            <Field label="Type"><select name="kind"><option value="note">Note</option><option value="visit">Visit</option><option value="call">Call</option></select></Field>
            <Field label="Date"><input name="happened_on" type="date" defaultValue={today()} required /></Field>
            <Field label="What happened"><textarea name="body" rows={4} required /></Field></>}
          {!farmId && <Field label="Farm"><select name="farm_id"><option value="">No farm</option>{farms.data?.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</select></Field>}
        </Form>
      </div>
    </div>
  );
}
