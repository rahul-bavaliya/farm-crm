import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, area, day, type FarmDetail, type PublicField, place, type Section, type User, useApi } from "../api";
import { Bars } from "../charts";
import { act, Field, Form, NA, Provenance, SectionCard, State, Table } from "../ui";
import Crm from "./Crm";
import Profit from "./Profit";
import { CropLife, MyCrops, WhatToGrow } from "./Planner";

const PUBLIC: [string, string][] = [["overview", "Overview"], ["grow", "What to grow"], ["life", "Crop life"], ["profit", "Profit"], ["crops", "Past crops"], ["yields", "Yields"], ["soil", "Soil"], ["weather", "Weather"], ["water", "Water"], ["analysis", "Analysis"]];
const SAVED: [string, string][] = [...PUBLIC.slice(0, 4), ["mine", "My records"], ...PUBLIC.slice(4), ["work", "Work"]];

/** What each kind of information is good for, in plain words. */
const WHY: Record<string, string> = {
  grow: "Use this in winter, when you order seed. It shows which crops had enough season here and when to put them in.",
  life: "Use this to plan scouting, custom work, the combine and storage around the dates each stage is expected.",
  profit: "See the lowest price you can accept, and which crop leaves the most after your own costs.",
  mine: "Keep your real seeding, harvest and sale records in one place, so next year's plan starts from facts.",
  crops: "Past crops show how long a disease or weed has had the same host. A break usually helps.",
  yields: "Your own yields next to the area average show whether a poor year was the weather or the field.",
  soil: "The mapped soil tells you how water moves and where problems start. Add your soil tests to plan fertilizer.",
  weather: "Rain and heat by month explain why a season went well or badly, and what is normal here.",
  water: "Nearby wells and drought history help with decisions on irrigation, dugouts and crop insurance.",
  analysis: "Rotation, drought and yield side by side, worked out from the records on the other tabs.",
};
const DEFAULT_CROP = { US: "corn", CA: "canola" } as const;
const Why = ({ tab }: { tab: string }) => (WHY[tab] ? <p className="why"><b>Why it helps</b> {WHY[tab]}</p> : null);

function Tabs({ tabs, tab, setTab }: { tabs: [string, string][]; tab: string; setTab: (t: string) => void }) {
  return <><div className="tabs" role="tablist">{tabs.map(([k, t]) => <button key={k} role="tab" aria-selected={k === tab} onClick={() => setTab(k)}>{t}</button>)}</div><Why tab={tab} /></>;
}

/** The open tab and chosen crop live in the address, so a link or a refresh keeps them. */
function useTab(tabs: [string, string][]) {
  const [q, setQ] = useSearchParams();
  const tab = tabs.some(([k]) => k === q.get("tab")) ? q.get("tab")! : "overview";
  return { tab, crop: q.get("crop"), setTab: (t: string) => setQ({ tab: t }, { replace: true }), setCrop: (crop: string, to = "life") => setQ({ tab: to, crop }, { replace: tab === to }) };
}

export default function FarmPage({ user }: { user: User }) {
  const { id } = useParams();
  const { data: farm, error, reload } = useApi<FarmDetail>(`/farms/${id}`);
  const { tab, crop, setTab, setCrop } = useTab(SAVED);
  if (!farm) return <State error={error} loading={!error} />;
  return (
    <>
      <h1>{farm.name}</h1>
      <p className="muted">{place(farm)} · {area(farm.area_ha, farm.country)} inside the boundary</p>
      <Tabs tabs={SAVED} tab={tab} setTab={setTab} />
      {tab === "overview" && <Overview farm={farm} user={user} reload={reload} />}
      {tab === "grow" && <WhatToGrow base={`/farms/${farm.id}`} onPick={(c) => setCrop(c)} />}
      {tab === "life" && <CropLife base={`/farms/${farm.id}`} crop={crop ?? DEFAULT_CROP[farm.country]} setCrop={setCrop} country={farm.country} />}
      {tab === "profit" && <Profit base={`/farms/${farm.id}`} farmId={farm.id} country={farm.country} areaHa={farm.area_ha} crop={crop ?? DEFAULT_CROP[farm.country]} setCrop={(c) => setCrop(c, "profit")} />}
      {tab === "mine" && <MyCrops farmId={farm.id} country={farm.country} areaHa={farm.area_ha} onPick={(c) => setCrop(c)} />}
      {tab === "crops" && <Facts base={`/farms/${farm.id}`} kind="crops" />}
      {tab === "yields" && <><Records farm={farm} what="yields" /><Facts base={`/farms/${farm.id}`} kind="yields" /></>}
      {tab === "soil" && <><Records farm={farm} what="soil-tests" /><Facts base={`/farms/${farm.id}`} kind="soil" /></>}
      {tab === "weather" && <Facts base={`/farms/${farm.id}`} kind="weather" />}
      {tab === "water" && <><Facts base={`/farms/${farm.id}`} kind="water" /><Facts base={`/farms/${farm.id}`} kind="drought" /></>}
      {tab === "analysis" && <Analysis base={`/farms/${farm.id}`} records />}
      {tab === "work" && (["contacts", "tasks", "activity"] as const).map((k) => <Crm key={k} kind={k} user={user} farmId={farm.id} />)}
    </>
  );
}

/** Everything public about a field or parcel, before anyone saves it. */
export function FieldPage({ user }: { user: User }) {
  const { layer = "", fid = "" } = useParams();
  const go = useNavigate();
  const base = `/public/${layer}/${encodeURIComponent(fid)}`;
  const { data: field, error } = useApi<PublicField>(base);
  const { tab, crop, setTab, setCrop } = useTab(PUBLIC);
  if (!field) return <State error={error} loading={!error} />;
  const staff = user.role !== "farmer";
  return (
    <>
      <h1>{field.name}</h1>
      <p className="muted">{place(field)} · {area(field.area_ha, field.country)} inside the boundary · <Link to={`/map?at=${field.lon.toFixed(5)},${field.lat.toFixed(5)}`}>Show on the map</Link></p>
      <Tabs tabs={PUBLIC} tab={tab} setTab={setTab} />
      {tab === "overview" && <><div className="cols">
        <section className="card"><h3>Boundary</h3><Outline farm={field} /><p className="note">{field.boundary_note}</p>
          <Provenance source={field.boundary_source} url={field.boundary_url} asOf={field.boundary_as_of} retrieved={field.boundary_retrieved_at} /></section>
        <div>
          {staff && <section className="card"><h3>Owner of record</h3>
            {field.owner_name ? <><p><strong>{field.owner_name}</strong><br />{field.owner_address ?? <NA />}</p>
              <Provenance source={field.boundary_source} url={field.boundary_url} asOf={field.boundary_as_of} retrieved={field.boundary_retrieved_at} /></>
              : <p><NA />. This boundary's source does not publish an owner.</p>}</section>}
          <section className="card"><h3>{field.saved_id ? "Saved as a farm" : "Work with this farm"}</h3>
            {field.saved_id ? <Link className="button" to={`/farms/${field.saved_id}`}>Open the farm</Link>
              : <><p className="note">Save it to add contacts, notes, visits, tasks, yield records and soil tests.</p>
                <Form button="Save as a farm" onSubmit={async (v) => { const f = await api("/farms/from-source", "POST", { layer, feature_id: fid, name: v.name }); go(`/farms/${f.id}`); }}>
                  <Field label="Farm name"><input name="name" required /></Field></Form></>}
          </section></div></div>
        <Facts base={base} kind="crops" /></>}
      {tab === "grow" && <WhatToGrow base={base} onPick={(c) => setCrop(c)} />}
      {tab === "life" && <CropLife base={base} crop={crop ?? DEFAULT_CROP[field.country]} setCrop={setCrop} country={field.country} />}
      {tab === "profit" && <Profit base={base} country={field.country} areaHa={field.area_ha} crop={crop ?? DEFAULT_CROP[field.country]} setCrop={(c) => setCrop(c, "profit")} />}
      {tab === "crops" && <Facts base={base} kind="crops" />}
      {tab === "yields" && <><section className="card"><h3>This field's own yield</h3><p><NA />. No public source publishes yields for a single field. Save it as a farm to add records.</p></section><Facts base={base} kind="yields" /></>}
      {tab === "soil" && <Facts base={base} kind="soil" />}
      {tab === "weather" && <Facts base={base} kind="weather" />}
      {tab === "water" && <><Facts base={base} kind="water" /><Facts base={base} kind="drought" /></>}
      {tab === "analysis" && <Analysis base={base} />}
    </>
  );
}

function Outline({ farm }: { farm: Pick<FarmDetail, "geometry" | "lat"> }) {
  const polys = farm.geometry.type === "Polygon" ? [farm.geometry.coordinates] : farm.geometry.coordinates;
  const pts = polys.flat(2) as number[][];
  const k = Math.cos((farm.lat * Math.PI) / 180);
  const xs = pts.map((p) => p[0] * k), ys = pts.map((p) => -p[1]);
  const x0 = Math.min(...xs), y0 = Math.min(...ys), size = Math.max(Math.max(...xs) - x0, Math.max(...ys) - y0) || 1;
  const d = polys.flat().map((r) => "M" + (r as number[][]).map((p) => `${((p[0] * k - x0) / size) * 180 + 10},${((-p[1] - y0) / size) * 180 + 10}`).join("L") + "Z").join("");
  return <svg className="outline" viewBox="0 0 200 200" role="img" aria-label="Farm outline, north up"><path d={d} fillRule="evenodd" /></svg>;
}

function Overview({ farm, user, reload }: { farm: FarmDetail; user: User; reload: () => void }) {
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const go = useNavigate();
  const farmers = useApi<User[]>(user.role === "admin" ? "/users" : null);
  const save = async (path: string, method: string, body: object) => { await api(`/farms/${farm.id}${path}`, method, body); setEditing(false); reload(); };
  return (
    <div className="cols">
      <section className="card"><h3>Boundary</h3><Outline farm={farm} />
        <Provenance source={farm.boundary_source} url={farm.boundary_url} asOf={farm.boundary_as_of} retrieved={farm.boundary_retrieved_at} /></section>
      <div>
        <section className="card"><h3>Owner of record</h3>
          {farm.owner_name ? <p><strong>{farm.owner_name}</strong><br />{farm.owner_address ?? <NA />}</p>
            : <p><NA />. {farm.country === "CA" ? "Canadian provinces do not publish owner names for free." : "This boundary's source does not publish an owner."}</p>}
          <Provenance source={farm.owner_source} url={farm.owner_url} asOf={farm.owner_as_of} retrieved={farm.owner_retrieved_at} />
          {editing ? <Form button="Save owner" onSubmit={(v) => save("/owner", "PUT", v)}>
            <Field label="Owner name"><input name="owner_name" required defaultValue={farm.owner_name ?? ""} /></Field>
            <Field label="Address"><input name="owner_address" defaultValue={farm.owner_address ?? ""} /></Field>
            <Field label="How do you know?"><input name="source" required placeholder="Told by the owner, land title no." /></Field></Form>
            : <button className="link" onClick={() => setEditing(true)}>{farm.owner_name ? "Correct the owner" : "Add the owner"}</button>}
        </section>
        <section className="card"><h3>Farmer account</h3>
          <p>{farm.farmer ? `${farm.farmer.name} (${farm.farmer.email})` : "No farmer is linked to this farm."}</p>
          {farm.can_share && <label className="check"><input type="checkbox" checked={farm.share_records} onChange={(e) => { const share_records = e.target.checked; act(() => save("", "PATCH", { share_records }), setError); }} /> Share this farm, its yields, soil tests and crop dates with the sales team</label>}
          {farm.private_records > 0 && <p className="note">{farm.private_records} record(s) are private to the farmer.</p>}
          {user.role === "admin" && <Field label="Link a farmer"><select value={farm.farmer?.id ?? ""} onChange={(e) => { const farmer_id = e.target.value || null; act(() => save("/farmer", "PUT", { farmer_id }), setError); }}>
            <option value="">None</option>{farmers.data?.filter((u) => u.role === "farmer").map((u) => <option key={u.id} value={u.id}>{u.name} ({u.email})</option>)}</select></Field>}
        </section>
        {farm.can_edit && <section className="card"><h3>Change this farm</h3>
          <Form button="Rename" onSubmit={(v) => save("", "PATCH", v)}><Field label="Name"><input name="name" required defaultValue={farm.name} /></Field></Form>
          <button className="link bad" onClick={() => confirm(`Delete ${farm.name} with all its records, contacts, notes and tasks? This cannot be undone.`) && act(async () => { await api(`/farms/${farm.id}`, "DELETE"); go("/"); }, setError)}>Delete farm</button></section>}
        <State error={error} />
      </div>
    </div>
  );
}

function Facts({ base, kind }: { base: string; kind: string }) {
  const { data, error } = useApi<Section[]>(`${base}/facts/${kind}`);
  if (!data) return error ? <State error={error} /> : <p className="muted">Asking the official source. This can take up to a minute the first time.</p>;
  return <>{data.map((s) => <SectionCard key={s.id} s={s}>{s.id === "weather-history" && <Rain months={s.data.months} />}</SectionCard>)}</>;
}

function Rain({ months }: { months: any[] }) {
  return <Bars title="Precipitation by month" unit="mm" bars={[...months].slice(0, 36).reverse().map((m) => ({
    label: m.month, value: m.rain_mm, faded: !m.complete, tip: `${m.month}: ${m.rain_mm} mm${m.complete ? "" : `, ${m.days} days so far`}`,
  }))} />;
}

const RECORDS = {
  yields: {
    title: "This farm's yield records", header: "year,crop,yield,yield_unit,area,area_unit,source",
    help: "yield_unit is bu/ac, kg/ha, t/ha, lb/ac, ton/ac or cwt/ac. area_unit is ac or ha. source says where the number came from, such as a combine monitor or scale tickets.",
    columns: ["Year", "Crop", "Yield", "Area", "Source", "Entered", ""],
    row: (r: any) => [r.year, r.crop, `${r.yield_value} ${r.yield_unit}`, r.area === null ? null : `${r.area} ${r.area_unit}`, r.source, day(r.created_at)],
    preview: (r: any) => [r.year, r.crop, `${r.yield_value} ${r.yield_unit}`, r.area === null ? null : `${r.area} ${r.area_unit}`, r.source],
  },
  "soil-tests": {
    title: "This farm's soil tests", header: "sampled_on,lab,field,depth,ph,organic_matter_pct,nitrogen_ppm,phosphorus_ppm,potassium_ppm",
    help: "sampled_on looks like 2025-04-30. Leave a value empty if the lab did not test it.",
    columns: ["Sampled", "Lab", "Field", "Depth", "pH", "Organic matter %", "N ppm", "P ppm", "K ppm", ""],
    row: (r: any) => [day(r.sampled_on), r.lab, r.field, r.depth, r.ph, r.organic_matter_pct, r.nitrogen_ppm, r.phosphorus_ppm, r.potassium_ppm],
    preview: (r: any) => [day(r.sampled_on), r.lab, r.field, r.depth, r.ph, r.organic_matter_pct, r.nitrogen_ppm, r.phosphorus_ppm, r.potassium_ppm],
  },
};

function Records({ farm, what }: { farm: FarmDetail; what: "yields" | "soil-tests" }) {
  const cfg = RECORDS[what];
  const path = `/farms/${farm.id}/${what}`;
  const list = useApi<any[]>(path);
  const [csv, setCsv] = useState("");
  const [check, setCheck] = useState<{ rows: any[]; errors: { line: number; problem: string }[] } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const send = (save: boolean) => {
    setBusy(true);
    act(() => api(path, "POST", { csv, save }).then((r) => {
      if (r.saved) { setCsv(""); setCheck(null); list.reload(); } else setCheck(r);
    }).finally(() => setBusy(false)), setError);
  };
  return (
    <section className="card"><h3>{cfg.title}</h3>
      {farm.private_records > 0 && <p className="note">Some records are private to the farmer and are not shown.</p>}
      <State error={list.error || error} loading={!list.data && !list.error} />
      {list.data && (list.data.length ? <Table columns={cfg.columns} rows={list.data.map((r) => [...cfg.row(r),
        <button className="link" onClick={() => confirm("Delete this record?") && act(async () => { await api(`${path}/${r.id}`, "DELETE"); list.reload(); }, setError)}>Delete</button>])} />
        : <p><NA />. Nothing has been entered for this farm.</p>)}
      <details><summary>Import from CSV</summary>
        <p className="note">{cfg.help}</p>
        <p><a download={`${what}-template.csv`} href={`data:text/csv,${encodeURIComponent(cfg.header + "\n")}`}>Download an empty template</a></p>
        <Field label="Choose a CSV file"><input type="file" accept=".csv,text/csv" onChange={async (e) => { const f = e.target.files?.[0]; if (f) { setCsv(await f.text()); setCheck(null); } }} /></Field>
        <Field label="Or paste rows, with the header line"><textarea rows={5} value={csv} placeholder={cfg.header} onChange={(e) => { setCsv(e.target.value); setCheck(null); }} /></Field>
        {!check && <button className="primary" disabled={!csv.trim() || busy} onClick={() => send(false)}>Check</button>}
        {check && (check.errors.length ? <><p className="bad">Nothing was saved. Fix these lines and check again.</p><ul>{check.errors.slice(0, 20).map((e, i) => <li key={i}>Line {e.line}: {e.problem}</li>)}</ul></>
          : <><Table columns={what === "yields" ? cfg.columns.slice(0, 5) : cfg.columns.slice(0, -1)} rows={check.rows.map(cfg.preview)} />
            <button className="primary" disabled={busy} onClick={() => send(true)}>Save {check.rows.length} row(s)</button></>)}
      </details>
    </section>
  );
}

function Analysis({ base, records }: { base: string; records?: boolean }) {
  const rotation = useApi<any>(`${base}/analysis/rotation`);
  const drought = useApi<any>(`${base}/analysis/drought`);
  const yields = useApi<any>(records ? `${base}/analysis/yield` : null);
  const card = (title: string, q: { data?: any; error?: string }, body: (d: any) => React.ReactNode) => (
    <section className="card"><h3>{title}</h3>
      {!q.data ? (q.error ? <State error={q.error} /> : <p className="muted">Asking the official source…</p>)
        : q.data.status !== "ok" ? <p><NA />. {q.data.reason}</p>
          : <>{body(q.data)}{q.data.method && <p className="note">{q.data.method}</p>}<p className="prov">Calculated by this app from: {q.data.sources.join("; ")}</p></>}
    </section>
  );
  return (
    <>
      {card("Crop rotation", rotation, (d) => <>
        <ol className="rotation">{d.sequence.map((s: any) => <li key={s.year} className={d.repeat_years.includes(s.year) ? "repeat" : ""}><b>{s.year}</b>{s.crop}<small>{Math.round(s.share * 100)}% of the land{d.repeat_years.includes(s.year) && ", same as the year before"}</small></li>)}</ol>
        <p>{d.different_crops} different main crop(s) in {d.sequence.length} year(s). {d.longest_run > 1 ? `The longest run of one crop was ${d.longest_run} years.` : "No crop was repeated two years running."}</p></>)}
      {card("Drought", drought, (d) => <>
        <Bars title="Moderate drought or worse" unit={`${d.period} per year`} bars={d.years.map((y: any) => ({ label: String(y.year), value: y.moderate, tip: `${y.year}: ${y.moderate} of ${y.periods} ${d.period}` }))} />
        <Table columns={["Year", `${d.period} on record`, "Moderate or worse", "Severe or worse"]} rows={[...d.years].reverse().map((y: any) => [y.year, y.periods, y.moderate, y.severe])} /></>)}
      {records && card("Yield against the area average", yields, (d) => <>
        <p className="note">{d.note}</p>
        <Table columns={["Year", "Crop", "This farm", d.area_label, "Difference"]} rows={d.rows.map((r: any) => [r.year, `${r.crop} (official: ${r.official_crop})`, `${r.farm} ${r.unit}`, `${r.area} ${r.unit}`, r.difference === null ? null : `${r.difference > 0 ? "+" : ""}${(r.difference * 100).toFixed(1)}%`])} />
        {d.unmatched.length > 0 && <p className="note">No matching official average for: {d.unmatched.join(", ")}.</p>}</>)}
    </>
  );
}
