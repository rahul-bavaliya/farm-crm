import { Link } from "react-router";
import { area, day, type Farm, place, today, type User, useApi } from "../api";
import { State } from "../ui";

export default function Home({ user }: { user: User }) {
  const farms = useApi<Farm[]>("/farms");
  const tasks = useApi<any[]>("/tasks");
  const activity = useApi<any[]>("/activities");
  const open = (tasks.data ?? []).filter((t) => !t.done_at);
  const due = open.filter((t) => t.due_on && t.due_on <= today());
  const mine = user.role === "sales" ? open.filter((t) => t.assigned_to === user.id || !t.assigned_to) : open;
  const farmer = user.role === "farmer";
  if (!farms.data) return <State error={farms.error} loading={!farms.error} />;
  return (
    <>
      <h1>{farmer ? "My farm" : user.role === "sales" ? "Today" : "Overview"}</h1>
      <div className="tiles">
        <Link to={farmer ? "/map" : "/farms"}><b>{farms.data.length}</b> {farms.data.length === 1 ? "farm" : "farms"}</Link>
        <Link to="/tasks"><b>{open.length}</b> open tasks</Link>
        <Link to="/tasks"><b>{due.length}</b> due today or late</Link>
      </div>
      {!farms.data.length && <section className="card"><h3>Add {farmer ? "your" : "the first"} farm</h3>
        <p>Open the <Link to="/map">map</Link> to see real fields across the US and Canada. Click one for its crops, soil, weather and water, and save the ones you work with.</p></section>}
      {farmer && farms.data.map((f) => (
        <Link className="card row" key={f.id} to={`/farms/${f.id}`}><strong>{f.name}</strong><span>{area(f.area_ha, f.country)}</span><span className="muted">{place(f)}</span></Link>
      ))}
      <div className="cols">
        <section className="card"><h3>Next tasks</h3><State error={tasks.error} />
          {mine.length ? <ul>{mine.slice(0, 8).map((t) => <li key={t.id}>{t.title} <span className={t.due_on && t.due_on < today() ? "bad" : "muted"}>{t.due_on ? `due ${day(t.due_on)}` : "no due date"}</span></li>)}</ul> : <p className="muted">Nothing open.</p>}</section>
        <section className="card"><h3>Latest notes and visits</h3><State error={activity.error} />
          {activity.data?.length ? <ul>{activity.data.slice(0, 6).map((a) => <li key={a.id}><span className="muted">{day(a.happened_on)}, {a.kind}{a.farm_name && `, ${a.farm_name}`}</span><br />{a.body}</li>)}</ul> : <p className="muted">None yet.</p>}</section>
      </div>
    </>
  );
}
