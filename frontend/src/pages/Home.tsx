import { lazy, Suspense } from "react";
import { Link } from "react-router";
import { area, day, type Farm, place, today, type User, useApi } from "../api";
import { State } from "../ui";

const Field3D = lazy(() => import("../Field3D"));

export default function Home({ user, tour }: { user: User; tour: () => void }) {
  const farmer = user.role === "farmer";
  const farms = useApi<Farm[]>("/farms");
  const tasks = useApi<any[]>("/tasks");
  const activity = useApi<any[]>("/activities");
  const deals = useApi<any[]>(farmer ? null : "/deals");
  const open = (tasks.data ?? []).filter((t) => !t.done_at);
  const due = open.filter((t) => t.due_on && t.due_on <= today());
  const mine = user.role === "sales" ? open.filter((t) => t.assigned_to === user.id || !t.assigned_to) : open;
  if (!farms.data) return <State error={farms.error} loading={!farms.error} />;
  const has = farms.data.length > 0;
  return (
    <>
      <section className="banner"><Suspense fallback={null}><Field3D className="backdrop" /></Suspense>
        <div><h1>{farmer ? `Welcome, ${user.name}` : user.role === "sales" ? "Today" : "Overview"}</h1>
          <p>{farmer ? (has ? "Open a farm to see what to grow next and when." : "Start by finding your field on the map.") : "Farms, customers and work in one place."}</p>
          <p className="row"><Link className="button primary" to="/map">{farmer && !has ? "Find my field" : "Open the map"}</Link>{farmer && <button onClick={tour}>Take the tour</button>}</p></div></section>
      <div className="tiles">
        <Link className="tilt" to={farmer ? "/map" : "/farms"}><b>{farms.data.length}</b> {farms.data.length === 1 ? "farm" : "farms"}</Link>
        <Link className="tilt" to="/tasks"><b>{open.length}</b> open tasks</Link>
        <Link className="tilt" to="/tasks"><b>{due.length}</b> due today or late</Link>
        {deals.data && <Link className="tilt" to="/deals"><b>{deals.data.filter((d) => !["won", "lost"].includes(d.stage)).length}</b> open deals</Link>}
      </div>
      {farmer && has && <><h2>My farms</h2><div className="crops">{farms.data.map((f) => (
        <article className="card tilt" key={f.id}><h3><Link to={`/farms/${f.id}`}>{f.name}</Link></h3><p className="muted">{place(f)}<br />{area(f.area_ha, f.country)}</p>
          <p className="row"><Link className="button" to={`/farms/${f.id}?tab=grow`}>What to grow</Link><Link className="button" to={`/farms/${f.id}?tab=life`}>Crop life</Link></p></article>))}</div></>}
      {farmer && <section><h2>How this helps you</h2><div className="crops">
        {[["Before seeding", "See which crops had enough season in the last ten years, and when your soil is usually warm enough."],
          ["While it grows", "Know when to expect flowering and ripening, so you can plan scouting, custom work and holidays."],
          ["At harvest", "Book the combine and storage around the expected dates, and record your real ones."],
          ["When you sell", "Compare a buyer's offer with the official average for your state or province."]].map(([t, d]) => <article key={t} className="card"><h3>{t}</h3><p>{d}</p></article>)}</div></section>}
      {!has && !farmer && <section className="card"><h3>Add the first farm</h3>
        <p>Open the <Link to="/map">map</Link> to see real fields across the US and Canada. Click one for its crops, soil, weather and water, and save the ones you work with.</p></section>}
      <div className="cols">
        <section className="card"><h3>Next tasks</h3><State error={tasks.error} />
          {mine.length ? <ul>{mine.slice(0, 8).map((t) => <li key={t.id}>{t.title} <span className={t.due_on && t.due_on < today() ? "bad" : "muted"}>{t.due_on ? `due ${day(t.due_on)}` : "no due date"}</span></li>)}</ul> : <p className="muted">Nothing open.</p>}</section>
        <section className="card"><h3>Latest notes and visits</h3><State error={activity.error} />
          {activity.data?.length ? <ul>{activity.data.slice(0, 6).map((a) => <li key={a.id}><span className="muted">{day(a.happened_on)}, {a.kind}{a.farm_name && `, ${a.farm_name}`}</span><br />{a.body}</li>)}</ul> : <p className="muted">None yet.</p>}</section>
      </div>
    </>
  );
}
