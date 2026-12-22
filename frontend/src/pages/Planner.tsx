import { lazy, Suspense, useState } from "react";
import { api, area, day, today, useApi } from "../api";
import { Bars } from "../charts";
import type { Moment } from "../Field3D";
import { act, Field, Form, NA, Provenance, State, Table } from "../ui";

const Field3D = lazy(() => import("../Field3D"));
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const short = (iso: string | null | undefined) => (iso ? new Date(iso + "T12:00").toLocaleDateString(undefined, { month: "short", day: "numeric" }) : "");
const span = (a?: string | null, b?: string | null) => (!a ? <NA /> : !b || a === b ? short(a) : `${short(a)} to ${short(b)}`);
const VERDICT = { good: ["✓", "Good fit"], check: ["!", "Worth checking"], risk: ["✕", "Risky here"] } as const;
const MARK = { good: "✓", check: "!", risk: "✕" } as const;
type Price = { unit: string; place: string; points: [string, number][] };
export type Prices = { prices: Record<string, Price>; source: string; url: string; retrieved_at: string };

export const priceOf = (p: Prices | undefined, crop: string): Price | undefined =>
  p?.prices[crop] ?? (["spring wheat", "winter wheat"].includes(crop) ? p?.prices.wheat : undefined);
export const month = (ym: string) => new Date(ym + "-15T12:00").toLocaleDateString(undefined, { month: "short", year: "numeric" });

/** The newest price, and the change from the same month a year before when both are published. */
export function PriceLine({ p }: { p?: Price }) {
  if (!p?.points.length) return <NA />;
  const [ym, now] = p.points.at(-1)!;
  const before = p.points.find(([m]) => m === `${Number(ym.slice(0, 4)) - 1}${ym.slice(4)}`)?.[1];
  const change = before ? now / before - 1 : null;
  return <><strong>{now.toLocaleString()}</strong> {p.unit}, {p.place}, {month(ym)}{change !== null && <span className="muted"> ({change >= 0 ? "up" : "down"} {Math.abs(change * 100).toFixed(0)}% in a year)</span>}</>;
}

/** Which crops fit this land next season, and why. */
export function WhatToGrow({ base, onPick }: { base: string; onPick: (crop: string) => void }) {
  const { data: d, error } = useApi<any>(`${base}/plan`);
  const prices = useApi<Prices>(`${base}/prices`);
  if (!d) return error ? <State error={error} /> : <p className="muted">Reading ten years of weather, this field's crops and what neighbours grow…</p>;
  return (
    <>
      <section className="card"><h3>Your season here</h3>
        <div className="facts">
          <div><b>{d.frost.last_spring ? short(d.frost.last_spring) : <NA />}</b>usual last spring frost</div>
          <div><b>{d.frost.first_fall ? short(d.frost.first_fall) : <NA />}</b>usual first fall frost</div>
          <div><b>{d.frost.frost_free_days ?? <NA />}</b>days without frost</div>
        </div>
        <p className="note">The middle value of the last {d.frost.years} years at 0 °C. NASA's grid is coarse, so low spots can freeze earlier and later than this.</p>
        <Provenance source="NASA POWER" url="https://power.larc.nasa.gov/" asOf={d.weather_to} /></section>
      <h2>Crops to consider for {d.year}</h2>
      <p className="note">Only crops grown within 8 km or already grown on this land are listed. This is information to discuss with your agronomist, not a promise of yield or price.</p>
      {!d.crops.length && <p><NA />. The crop maps show no known crop on or near this land.</p>}
      <div className="crops">
        {d.crops.map((c: any) => (
          <article key={c.crop} className={`card crop ${c.verdict}`}>
            <header><h3>{cap(c.crop)}</h3><span className={`badge ${c.verdict}`}><i aria-hidden="true">{VERDICT[c.verdict as "good"][0]}</i> {VERDICT[c.verdict as "good"][1]}</span></header>
            <dl>
              {c.seed?.basis === "usda" && <><dt>Usual planting in this state</dt><dd>{span(c.seed.from, c.seed.to)}</dd></>}
              {c.soil && <><dt>Soil usually warm enough from</dt><dd>{span(c.soil.from)} <small className="muted">({c.soil.min_c} °C)</small></dd></>}
              {c.seed_by && <><dt>Last date that beat frost in 8 of 10 years</dt><dd>{span(c.seed_by)}</dd></>}
              <dt>{c.harvest?.basis === "heat" ? "Ready if seeded then" : "Usual harvest"}</dt><dd>{c.harvest ? span(c.harvest.from, c.harvest.to) : <NA />}</dd>
              <dt>Latest price</dt><dd>{prices.data ? <PriceLine p={priceOf(prices.data, c.crop)} /> : prices.error ? <NA /> : "…"}</dd>
            </dl>
            <ul className="reasons">{c.reasons.map((r: any, i: number) => <li key={i} className={r.level}><i aria-hidden="true">{MARK[r.level as "good"]}</i>{r.text}</li>)}</ul>
            <button onClick={() => onPick(c.crop)}>See its life from seed to sale</button>
          </article>
        ))}
      </div>
      <section className="card"><h3>How these suggestions are made</h3>
        <ul>
          <li><b>Season:</b> we add up the daily heat at this place for each of the last ten years and check whether the crop's published need was met before frost.</li>
          <li><b>Soil:</b> the first week the top layer of soil averages the crop's published minimum.</li>
          <li><b>Neighbours:</b> the share of cropland within 8 km in the newest national crop map.</li>
          <li><b>Your field:</b> what the crop maps show here in earlier years.</li>
        </ul>
        <p className="note">Crop insurance seeding deadlines can be earlier than the last date shown. Check with your insurer. Price never changes the order of the list.</p>
        <p className="prov">Sources: <a href="https://power.larc.nasa.gov/">NASA POWER</a>; {d.nearby && <><a href={d.nearby.url}>{d.nearby.source}</a>; </>}<a href={d.usda.url}>{d.usda.name}</a>; <a href="https://landresources.montana.edu/soilfertility/documents/PDF/pub/GDDPlantStagesMT200103AG.pdf">Montana State University</a>; <a href="https://bookstore.ksre.ksu.edu/download/understanding-growing-degree-days_MF3740">Kansas State University</a>; <a href="https://extensionpubs.unl.edu/publication/g2122/2012/html/view">University of Nebraska</a>; <a href="https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/agribusiness-farmers-and-ranchers/crops-and-irrigation/soils-fertility-and-nutrients/soil-temperatures-and-seeding">Government of Saskatchewan</a>{prices.data && <>; <a href={prices.data.url}>{prices.data.source}</a></>}</p>
      </section>
    </>
  );
}

export const ALL = ["barley", "canola", "chickpeas", "corn", "cotton", "dry beans", "durum wheat", "flax", "lentils", "mustard", "oats", "peas", "rice", "sorghum", "soybeans", "spring wheat", "sugarbeets", "sunflower", "winter wheat"];

/** One crop from seeding to sale. With a farm, real dates and sales can be recorded. */
export function CropLife({ base, crop, setCrop, country }: { base: string; crop: string; setCrop: (c: string) => void; country: string }) {
  const [seeded, setSeeded] = useState("");
  const { data: d, error } = useApi<any>(`${base}/lifecycle?crop=${encodeURIComponent(crop)}${seeded ? `&seeded=${seeded}` : ""}`);
  const prices = useApi<Prices>(`${base}/prices`);
  const [at, setAt] = useState(0);
  const stages: any[] = d?.stages ?? [];
  const steps = d?.status === "ok" ? [
    { name: "Seeding", what: d.actual ? "The date you gave" : d.window ? "Middle of the usual planting window" : "Soil usually warm enough", from: d.seeded, to: d.seeded, reached: d.actual && d.seeded <= today() },
    ...stages,
    { name: "Harvest", what: d.window ? "When most of this state usually harvests" : "Once the crop is mature and dry enough to store", from: d.window?.harvest[0] ?? stages.at(-1)?.from ?? null, to: d.window?.harvest[1] ?? null, open: !d.window },
    { name: "Selling", what: "Compare the price below with your buyer's offer", from: null, to: null },
  ] : [];
  const i = Math.min(at, Math.max(0, steps.length - 1));
  const moment: Moment = i === 0 ? { phase: "seed", growth: 0.02 } : i === steps.length - 1 ? { phase: "sell", growth: 1 }
    : i === steps.length - 2 ? { phase: "harvest", growth: 1 } : { phase: "grow", growth: 0.12 + 0.88 * (i / Math.max(1, steps.length - 3)) };
  const p = priceOf(prices.data, crop);
  return (
    <>
      <section className="card inline">
        <Field label="Crop"><select value={crop} onChange={(e) => { setCrop(e.target.value); setAt(0); }}>{ALL.map((c) => <option key={c} value={c}>{cap(c)}</option>)}</select></Field>
        <Field label="Seeding date, if you know it"><input type="date" value={seeded} onChange={(e) => setSeeded(e.target.value)} /></Field>
      </section>
      <State error={error} />
      {!d && !error && <p className="muted">Working out the dates from the weather here…</p>}
      {d?.status === "not_available" && <section className="card"><p><NA />. {d.reason}</p></section>}
      {steps.length > 0 && <section className="life">
        <div className="scene"><Suspense fallback={null}><Field3D moment={moment} /></Suspense>
          <div className="caption"><b>{steps[i].name}</b><span>{steps[i].from ? <>{steps[i].reached ? "Reached " : steps[i].open ? "From " : "Expected "}{span(steps[i].from, steps[i].reached ? null : steps[i].to)}</> : i < steps.length - 1 ? "Not reached in most of the last ten years" : p ? <PriceLine p={p} /> : "No official price here"}</span><small>{steps[i].what}</small></div>
          <div className="steps"><button disabled={i === 0} onClick={() => setAt(i - 1)}>Back</button><input type="range" aria-label="Growth stage" aria-valuetext={steps[i].name} min={0} max={steps.length - 1} value={i} onChange={(e) => setAt(Number(e.target.value))} /><button className="primary" disabled={i === steps.length - 1} onClick={() => setAt(i + 1)}>Next</button></div>
        </div>
        <ol className="timeline">{steps.map((s, n) => <li key={n} className={(n === i ? "on " : "") + (s.reached ? "reached" : "")}><button aria-current={n === i ? "step" : undefined} onClick={() => setAt(n)}><b>{s.name}</b><span>{s.from ? span(s.from, s.reached ? null : s.to) : n === steps.length - 1 ? "After harvest" : "Not reached"}{s.after_frost && <em className="bad"> after usual first frost</em>}</span></button></li>)}</ol>
      </section>}
      {d?.status === "ok" && <section className="card">
        {stages.length > 0 ? <p>{d.actual && d.heat_so_far !== null ? `This crop has received ${d.heat_so_far.toLocaleString()} ${d.heat_unit} degree days so far. ` : ""}Stage dates add up daily heat at this place{d.actual ? ", using real weather up to " + short(d.weather_to) + " and" : " using"} the usual weather of the last ten years. {d.source.note}</p>
          : <p>No free source gives this crop's growth stages, so only the usual planting and harvest dates are shown.</p>}
        <Provenance source={d.source.name} url={d.source.url} asOf={d.source.as_of} />
        {stages.length > 0 && <Provenance source="NASA POWER" url="https://power.larc.nasa.gov/" asOf={d.weather_to} />}
      </section>}
      <Selling p={p} prices={prices} crop={crop} country={country} />
    </>
  );
}

function Selling({ p, prices, crop, country }: { p?: Price; prices: { data?: Prices; error?: string }; crop: string; country: string }) {
  return (
    <section className="card"><h3>Selling {crop}</h3>
      {!prices.data ? prices.error ? <State error={prices.error} /> : <p className="muted">Asking for the latest prices…</p> : !p ? <p><NA />. The official report has no price for this crop here.</p> : <>
        <p><PriceLine p={p} /></p>
        {p.points.length > 3 && <Bars title="Average farm price by month" unit={p.unit} bars={p.points.slice(-36).map(([m, v]) => ({ label: m, value: v, tip: `${month(m)}: ${v.toLocaleString()}` }))} />}
        <Table columns={["Month", p.unit]} rows={[...p.points].reverse().map(([m, v]) => [month(m), v.toLocaleString()])} limit={6} /></>}
      {prices.data && <Provenance source={prices.data.source} url={prices.data.url} asOf={p ? month(p.points.at(-1)![0]) : undefined} retrieved={prices.data.retrieved_at} />}
      <h3 style={{ marginTop: "1.2rem" }}>Before you sell</h3>
      <ul>
        <li>This is an average for the whole area. A buyer's offer also depends on grade, moisture, distance and delivery month.</li>
        <li>Ask more than one buyer, and get the price, grade and payment date in writing.</li>
        <li>{country === "CA" ? <>Check that the buyer is on the Canadian Grain Commission's <a href="https://www.canada.ca/en/grain-commission/services/licensing-reporting/licensed-grain-companies.html" target="_blank" rel="noreferrer">list of licensed grain companies</a>.</> : <>Compare with local cash bids on USDA's <a href="https://mymarketnews.ams.usda.gov/" target="_blank" rel="noreferrer">My Market News</a>, and ask your state agriculture department whether the buyer is licensed.</>}</li>
      </ul>
    </section>
  );
}

/** What was really planted, harvested and sold on a saved farm. */
export function MyCrops({ farmId, country, areaHa, onPick }: { farmId: string; country: string; areaHa: number; onPick: (crop: string) => void }) {
  const base = `/farms/${farmId}`;
  const plans = useApi<any[]>(`${base}/crop-plans`), sales = useApi<any[]>(`${base}/sales`);
  const [error, setError] = useState("");
  const blank = (v: Record<string, string>) => Object.fromEntries(Object.entries(v).filter(([, x]) => x !== ""));
  const unit = country === "US" ? "ac" : "ha";
  const setDates = (r: any, change: object) => act(async () => { await api(`${base}/crop-plans/${r.id}`, "PATCH", { seeded_on: r.seeded_on, harvested_on: r.harvested_on, ...change }); plans.reload(); }, setError);
  const totals = Object.entries<number>((sales.data ?? []).reduce((t: Record<string, number>, s) => ({ ...t, [s.currency]: (t[s.currency] ?? 0) + s.quantity * s.price }), {}));
  const crops = <datalist id="crops">{ALL.map((c) => <option key={c} value={c} />)}</datalist>;
  return (
    <>
      {crops}
      <State error={plans.error || sales.error || error} />
      <section className="card"><h3>Crops on this farm</h3>
        {plans.data?.length ? <Table columns={["Year", "Crop", "Area", "Seeded", "Harvested", ""]} rows={plans.data.map((r) => [r.year,
          <button className="link" onClick={() => onPick(r.crop)}>{cap(r.crop)}</button>, r.area ? `${r.area} ${r.area_unit}` : null,
          <input type="date" aria-label={`${r.crop} ${r.year} seeded on`} value={r.seeded_on ?? ""} onChange={(e) => setDates(r, { seeded_on: e.target.value || null })} />,
          <input type="date" aria-label={`${r.crop} ${r.year} harvested on`} value={r.harvested_on ?? ""} onChange={(e) => setDates(r, { harvested_on: e.target.value || null })} />,
          <button className="link" onClick={() => confirm("Delete this crop?") && act(async () => { await api(`${base}/crop-plans/${r.id}`, "DELETE"); plans.reload(); }, setError)}>Delete</button>])} /> : plans.data && <p className="muted">None yet. Add what you plan to grow or already seeded.</p>}
        <details><summary>Add a crop</summary><Form button="Add crop" clear onSubmit={async (v) => { await api(`${base}/crop-plans`, "POST", { ...blank(v), year: Number(v.year), ...(v.area ? { area: Number(v.area), area_unit: unit } : {}) }); plans.reload(); }}>
          <div className="inline"><Field label="Year"><input name="year" type="number" min={2000} max={2100} required defaultValue={new Date().getFullYear() + (new Date().getMonth() >= 7 ? 1 : 0)} /></Field>
            <Field label="Crop"><input name="crop" list="crops" required /></Field>
            <Field label={`Area (${unit}), farm is ${area(areaHa, country)}`}><input name="area" type="number" min="0.01" step="any" /></Field>
            <Field label="Seeded on"><input name="seeded_on" type="date" /></Field></div></Form></details>
      </section>
      <section className="card"><h3>Sales</h3>
        <p className="note">Private to you. {totals.length > 0 && <>Total so far: <b>{totals.map(([c, n]) => `${n.toLocaleString(undefined, { maximumFractionDigits: 0 })} ${c}`).join(" and ")}</b>.</>}</p>
        {sales.data?.length ? <Table columns={["Date", "Crop", "Quantity", "Price", "Total", "Buyer", ""]} rows={sales.data.map((s) => [day(s.sold_on), cap(s.crop), `${s.quantity.toLocaleString()} ${s.unit}`, `${s.price.toLocaleString()} ${s.currency}/${s.unit}`,
          `${(s.quantity * s.price).toLocaleString(undefined, { maximumFractionDigits: 0 })} ${s.currency}`, s.buyer,
          <button className="link" onClick={() => confirm("Delete this sale?") && act(async () => { await api(`${base}/sales/${s.id}`, "DELETE"); sales.reload(); }, setError)}>Delete</button>])} /> : sales.data && <p className="muted">None yet.</p>}
        <details><summary>Add a sale</summary><Form button="Add sale" clear onSubmit={async (v) => { await api(`${base}/sales`, "POST", { ...blank(v), quantity: Number(v.quantity), price: Number(v.price) }); sales.reload(); }}>
          <div className="inline"><Field label="Crop"><input name="crop" list="crops" required /></Field>
            <Field label="Sold on"><input name="sold_on" type="date" required defaultValue={today()} /></Field>
            <Field label="Quantity"><input name="quantity" type="number" min="0.01" step="any" required /></Field>
            <Field label="Unit"><select name="unit" defaultValue={country === "US" ? "bu" : "t"}><option value="bu">Bushels</option><option value="t">Tonnes</option><option value="cwt">Hundredweight</option><option value="lb">Pounds</option><option value="bale">Bales</option></select></Field>
            <Field label="Price for one unit"><input name="price" type="number" min="0.0001" step="any" required /></Field>
            <Field label="Currency"><select name="currency" defaultValue={country === "US" ? "USD" : "CAD"}><option>USD</option><option>CAD</option></select></Field>
            <Field label="Buyer"><input name="buyer" /></Field></div></Form></details>
      </section>
    </>
  );
}
