import { useState } from "react";
import { api, day, type Role, type User, useApi } from "../api";
import { act, Field, Form, State, Table } from "../ui";

export default function Users({ me }: { me: User }) {
  const { data, error, reload } = useApi<(User & { active: boolean; created_at: string })[]>("/users");
  const [problem, setProblem] = useState("");
  const patch = (id: string, body: object) => act(async () => { await api(`/users/${id}`, "PATCH", body); reload(); }, setProblem);
  return (
    <>
      <h1>People</h1>
      <div className="cols wide-left">
        <div>
          <State error={error || problem} loading={!data && !error} />
          {data && <Table limit={100} columns={["Name", "Email", "Role", "Added", "Access"]} rows={data.map((u) => [
            u.name, u.email,
            u.id === me.id ? u.role : <select aria-label={`Role of ${u.name}`} value={u.role} onChange={(e) => patch(u.id, { role: e.target.value as Role })}><option>admin</option><option>sales</option><option>farmer</option></select>,
            day(u.created_at),
            u.id === me.id ? "You" : <button className="link" onClick={() => patch(u.id, { active: !u.active })}>{u.active ? "Active. Block" : "Blocked. Allow"}</button>,
          ])} />}
        </div>
        <div>
          <section className="card"><h3>Add a person</h3>
            <Form button="Add" clear onSubmit={async (v) => { await api("/users", "POST", v); reload(); }}>
              <Field label="Name"><input name="name" required /></Field>
              <Field label="Email"><input name="email" type="email" required /></Field>
              <Field label="Role"><select name="role"><option value="sales">Sales</option><option value="farmer">Farmer</option><option value="admin">Admin</option></select></Field>
              <Field label="First password (10 characters or more)"><input name="password" type="password" minLength={10} required autoComplete="new-password" /></Field>
            </Form></section>
          <section className="card"><h3>Set a new password</h3>
            <Form button="Set password" clear onSubmit={(v) => api(`/users/${v.id}`, "PATCH", { password: v.password })}>
              <Field label="Person"><select name="id">{data?.map((u) => <option key={u.id} value={u.id}>{u.name} ({u.email})</option>)}</select></Field>
              <Field label="New password"><input name="password" type="password" minLength={10} required autoComplete="new-password" /></Field>
            </Form></section>
        </div>
      </div>
    </>
  );
}
