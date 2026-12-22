import { useMemo, useState } from "react";
import { Link } from "react-router";
import { api, useApi } from "../api";
import { convertPrice, COSTS, type Unit, work } from "../profit";
import { act, Field, NA, Provenance, State, Table } from "../ui";
import { ALL, cap, month, type Prices, priceOf } from "./Planner";

const UNIT: Record<Unit, [string, string]> = { bu: ["bushels", "bushel"], t: ["tonnes", "tonne"], cwt: ["hundredweight", "hundredweight"], lb: ["pounds", "pound"] };
const AREA = { ac: "acre", ha: "hectare" } as const;
const ACRES = 2.4710538;
type Input = { year: string; area: string; area_unit: "ac" | "ha"; yield_value: string; unit: Unit; price: string; costs: Record<string, string> };
const num = (s: string) => (s.trim() === "" ? NaN : Number(s));
const nextSeason = () => new Date().getFullYear() + (new Date().getMonth() >= 7 ? 1 : 0);

/** Costs, break-even and margin for one crop. It starts empty: every figure is the farmer's own. */
export default function Profit({ base, farmId, country, areaHa, crop, setCrop }: { base: string; farmId?: string; country: "US" | "CA"; areaHa: number; crop: string; setCrop: (c: string) => void }) {
  const currency = country === "US" ? "USD" : "CAD";
  const prices = useApi<Prices>(`${base}/prices`);
  const saved = useApi<any[]>(farmId ? `/farms/${farmId}/budgets` : null);
  const yields = useApi<any[]>(farmId ? `/farms/${farmId}/yields` : null);
  const [error, setError] = useState(""), [done, setDone] = useState("");
  const [v, setV] = useState<Input>(() => ({ year: String(nextSeason()), area: (areaHa * ACRES).toFixed(0), area_unit: "ac", yield_value: "", unit: "bu", price: "", costs: {} }));
  const set = (change: Partial<Input>) => { setDone(""); setV((o) => ({ ...o, ...change })); };
  const money = (n: number, digits = 2) => n.toLocaleString(undefined, { style: "currency", currency, currencyDisplay: "narrowSymbol", minimumFractionDigits: digits, maximumFractionDigits: digits });
  const signed = (n: number) => (n > 0 ? "+" : "") + money(n, 0);

  const costs = useMemo(() => Object.fromEntries(Object.entries(v.costs).map(([k, x]) => [k, num(x)]).filter(([, n]) => Number.isFinite(n))) as Record<string, number>, [v.costs]);
  const has = { costs: Object.keys(costs).length > 0, yield: num(v.yield_value) > 0, price: num(v.price) > 0, area: num(v.area) > 0 };
  const plan = { area: has.area ? num(v.area) : 0, yield_value: has.yield ? num(v.yield_value) : 0, price: has.price ? num(v.price) : 0, costs };
  const r = work(plan);
  const ready = has.costs && has.yield && has.price;
  const [many, one] = UNIT[v.unit], per = AREA[v.area_unit];

  const official = priceOf(prices.data, crop);
  const [ym, latest] = official?.points.at(-1) ?? [];
  const here = official && latest !== undefined ? convertPrice(latest, official.unit, crop, v.unit) : null;

  const own = (yields.data ?? []).filter((y) => y.crop.trim().toLowerCase() === crop && y.yield_unit.replace(/\s/g, "").toLowerCase() === `${v.unit}/${v.area_unit}`);
  const ownAverage = own.length ? own.reduce((t, y) => t + y.yield_value, 0) / own.length : null;

  const save = () => act(async () => {
    await api(`/farms/${farmId}/budgets`, "PUT", { crop, year: Number(v.year), area: plan.area, area_unit: v.area_unit, yield_value: plan.yield_value, unit: v.unit, price: plan.price, currency, costs });
    setDone("Saved."); saved.reload();
  }, setError);
  const load = (b: any) => { setCrop(b.crop); set({ year: String(b.year), area: String(b.area), area_unit: b.area_unit, yield_value: String(b.yield_value), unit: b.unit, price: String(b.price), costs: Object.fromEntries(Object.entries(b.costs).map(([k, x]) => [k, String(x)])) }); };
  const input = (key: "area" | "yield_value" | "price" | "year", extra = {}) => <input type="number" inputMode="decimal" min="0" step="any" value={v[key]} onChange={(e) => set({ [key]: e.target.value })} {...extra} />;
  const swing = [-0.2, -0.1, 0, 0.1, 0.2];

  return (
    <>
      <div className="profit">
        <section className="card">
          <div className="inline">
            <Field label="Crop"><select value={crop} onChange={(e) => { setCrop(e.target.value); set({ price: "", yield_value: "" }); }}>{[...new Set([...ALL, crop])].map((c) => <option key={c} value={c}>{cap(c)}</option>)}</select></Field>
            <Field label="Year">{input("year", { min: 2000, max: 2100, step: 1 })}</Field>
            <Field label="Area">{input("area")}</Field>
            <Field label="Counted in"><select value={v.area_unit} onChange={(e) => {
              const to = e.target.value as "ac" | "ha", k = to === "ac" ? ACRES : 1 / ACRES;
              set({ area_unit: to, area: has.area ? (num(v.area) * k).toFixed(1) : v.area, yield_value: "", costs: {} });
            }}><option value="ac">Acres</option><option value="ha">Hectares</option></select></Field>
          </div>
          <h3>What you expect</h3>
          <div className="inline">
            <Field label={`Yield per ${per}`}>{input("yield_value")}</Field>
            <Field label="Counted in"><select value={v.unit} onChange={(e) => set({ unit: e.target.value as Unit, price: "", yield_value: "" })}>{Object.entries(UNIT).map(([k, [n]]) => <option key={k} value={k}>{cap(n)}</option>)}</select></Field>
            <Field label={`Price per ${one} (${currency})`}>{input("price")}</Field>
          </div>
          {ownAverage !== null && <p className="note">Your {own.length} recorded {crop} {own.length === 1 ? "yield" : "yields"} here {own.length === 1 ? "is" : "average"} {ownAverage.toLocaleString(undefined, { maximumFractionDigits: 1 })} {many} per {per}. <button className="link" onClick={() => set({ yield_value: ownAverage.toFixed(1) })}>Use it</button></p>}
          <State error={prices.error} />
          {prices.data && (here !== null
            ? <p className="note">The latest official average is <b>{money(here)}</b> per {one} ({official!.place}, {month(ym!)}). <button className="link" onClick={() => set({ price: here.toFixed(2) })}>Use it</button></p>
            : <p className="note">{official ? `The official price is in ${official.unit}, and published bushel weights for ${crop} differ, so we do not convert it. Count in ${official.unit.includes("tonne") ? "tonnes" : official.unit.split(" per ")[1]} to compare.` : `No official price for ${crop} here.`}</p>)}
          <h3>What it costs per {per}</h3>
          <p className="note">Fill in what applies. Nothing is filled in for you, because costs differ on every farm.</p>
          <div className="inline costs">{COSTS.map(([k, label]) => <Field key={k} label={label}><input type="number" inputMode="decimal" min="0" step="any" value={v.costs[k] ?? ""} onChange={(e) => set({ costs: { ...v.costs, [k]: e.target.value } })} /></Field>)}</div>
        </section>

        <aside className="card result" aria-live="polite">
          <p className="muted">Margin per {per}</p>
          <p className={`big ${ready ? (r.margin < 0 ? "loss" : "gain") : ""}`}>{ready ? signed(r.margin) : "–"}</p>
          <p>{!ready ? `Add ${[!has.costs && "a cost", !has.yield && "your yield", !has.price && "a price"].filter(Boolean).join(", ")} to see it.`
            : <>{r.margin < 0 ? "A loss" : "A profit"} of <b>{money(Math.abs(r.total), 0)}</b> on {plan.area.toLocaleString()} {v.area_unit === "ac" ? "acres" : "hectares"}.</>}</p>
          <dl>
            <dt>Cost per {per}</dt><dd>{has.costs ? money(r.cost) : <NA />}</dd>
            <dt>Break-even price</dt><dd>{has.costs && r.breakEvenPrice !== null ? <><b>{money(r.breakEvenPrice)}</b> per {one}{here !== null && <span className="muted">. The official average is {money(here)}, {here >= r.breakEvenPrice ? "above" : "below"} it.</span>}</> : <NA />}</dd>
            <dt>Break-even yield</dt><dd>{has.costs && r.breakEvenYield !== null ? <><b>{r.breakEvenYield.toLocaleString(undefined, { maximumFractionDigits: 1 })}</b> {many} per {per}</> : <NA />}</dd>
          </dl>
          {farmId ? <><button className="primary" disabled={!ready || !has.area} onClick={save}>Save this plan</button> <span role="status">{done}</span><State error={error} /><p className="note">Private to you. Saving again for the same crop and year replaces it.</p></>
            : <p className="note">Save this field as a farm to keep your plan. <Link to="?tab=overview">Go to Overview</Link></p>}
        </aside>
      </div>

      {ready && <section className="card"><h3>If yield or price turns out different</h3>
        <p className="note">Margin per {per}. Your own figures are in the middle.</p>
        <div className="scroll"><table className="whatif"><thead><tr><th>Yield</th>{swing.map((p) => <th key={p}>{money(plan.price * (1 + p))}<br /><small>{p ? `price ${p > 0 ? "+" : ""}${p * 100}%` : "your price"}</small></th>)}</tr></thead>
          <tbody>{swing.map((y) => <tr key={y}><th scope="row">{(plan.yield_value * (1 + y)).toLocaleString(undefined, { maximumFractionDigits: 1 })} {v.unit} <small>{y ? `${y > 0 ? "+" : ""}${y * 100}%` : "yours"}</small></th>
            {swing.map((p) => { const m = work({ ...plan, yield_value: plan.yield_value * (1 + y), price: plan.price * (1 + p) }).margin; return <td key={p} className={(m < 0 ? "loss" : "gain") + (!y && !p ? " mid" : "")}>{signed(m)}</td>; })}</tr>)}</tbody></table></div></section>}

      {farmId && <section className="card"><h3>Your saved plans</h3><State error={saved.error} />
        {saved.data?.length ? <Table columns={["Year", "Crop", "Margin per unit of area", "Whole area", "Break-even price", ""]} rows={saved.data.map((b) => ({ b, w: work(b) })).sort((x, y) => y.b.year - x.b.year || y.w.margin - x.w.margin).map(({ b, w }) => [
          b.year, <button className="link" onClick={() => load(b)}>{cap(b.crop)}</button>, <span className={w.margin < 0 ? "loss" : "gain"}>{signed(w.margin)} per {AREA[b.area_unit as "ac"]}</span>, signed(w.total),
          `${money(w.breakEvenPrice!)} per ${UNIT[b.unit as Unit][1]}`,
          <button className="link" onClick={() => confirm("Delete this plan?") && act(async () => { await api(`/farms/${farmId}/budgets/${b.id}`, "DELETE"); saved.reload(); }, setError)}>Delete</button>])} />
          : saved.data && <p className="muted">None yet. Save one plan for each crop you are considering, and compare them here.</p>}</section>}

      <section className="card"><h3>How this is worked out</h3>
        <p>Margin is yield times price, minus your costs. Break-even price is your cost divided by your yield. It leaves out tax, support payments and insurance claims. It is a planning aid, not financial advice.</p>
        {prices.data && <Provenance source={prices.data.source} url={prices.data.url} asOf={ym ? month(ym) : undefined} retrieved={prices.data.retrieved_at} />}
        <p className="prov">Bushel weights: <a href="https://afsc.ca/wp-content/uploads/2022/10/Grain-Conversion-Table.pdf" target="_blank" rel="noreferrer">AFSC Grain Conversion Table</a>, <a href="https://ohioline.osu.edu/factsheet/agf-503" target="_blank" rel="noreferrer">Ohio State University AGF-503</a></p></section>
    </>
  );
}
