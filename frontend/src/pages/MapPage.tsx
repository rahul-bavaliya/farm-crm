import { useDark } from "../theme";
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as GlMap, MapGeoJSONFeature } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, area, type Farm, type Layer, place, type Section, type User, useApi } from "../api";
import { Field, Form, Provenance, State } from "../ui";

maplibregl.setWorkerUrl(workerUrl);

const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
const PROVINCES = "AB,BC,MB,NB,NL,NS,NT,NU,ON,PE,QC,SK,YT".split(",");
/** Alberta writes "QS-SE SEC-32 TWP-023 RGE-21 MER-4" for what everyone calls SE-32-23-21-W4. */
const landLabel = (v: unknown) => String(v ?? "").replace(/^QS-(\w+) SEC-0*(\d+) TWP-0*(\d+) RGE-0*(\d+) MER-(\d)$/, "$1-$2-$3-$4-W$5");

type Picked = { layer: Layer; id: string; label: string };

// Whole-country crop maps, drawn by the agencies' own servers in their own colours.
const RASTER = "bbox={bbox-epsg-3857}&bboxSR=3857&imageSR=3857&size=512,512&format=png32&transparent=true&interpolation=RSP_NearestNeighbor&f=image";
const CROP_MAPS = [
  { id: "crops-us", bounds: [-125, 24, -66.5, 49.4], minzoom: 0, credit: "USDA NASS Cropland Data Layer 2025",
    url: `https://pdi.scinet.usda.gov/image/rest/services/CDL_WM/ImageServer/exportImage?${RASTER}&time=1735689600000` },
  { id: "crops-ca", bounds: [-139, 42, -52.5, 60], minzoom: 4, credit: "AAFC Annual Crop Inventory 2025",
    url: `https://www.agr.gc.ca/imagery-images/rest/services/annual_crop_inventory/2025/ImageServer/exportImage?${RASTER}` },
];
// Read from each service's own legend.
const LEGEND = {
  "United States": [["Corn", "#ffd300"], ["Soybeans", "#267000"], ["Winter wheat", "#a57000"], ["Spring wheat", "#d8b56b"], ["Cotton", "#ff2626"], ["Sorghum", "#ff9e0b"], ["Alfalfa", "#ffa5e2"], ["Canola", "#d1ff00"], ["Grass or pasture", "#e8ffbf"]],
  Canada: [["Canola", "#d6ff70"], ["Spring wheat", "#92a55b"], ["Barley", "#dae31d"], ["Lentils", "#b85900"], ["Peas", "#8f6c3d"], ["Corn", "#ffff99"], ["Soybeans", "#cc9933"], ["Flax", "#8c8cff"], ["Pasture or forage", "#ffcc33"]],
};
const JUMPS: [string, number, number][] = [
  ["Iowa", -93.55, 42.03], ["Illinois", -88.9, 40.2], ["Kansas", -98.2, 38.1], ["Montana", -111.25, 47.65], ["Wisconsin", -89.28, 43.22],
  ["Saskatchewan", -104.45, 50.62], ["Alberta", -112.9, 51.0], ["Manitoba", -98.3, 49.6], ["British Columbia", -122.2, 49.08]];

const farmFeatures = (farms: Farm[]): GeoJSON.FeatureCollection => ({
  type: "FeatureCollection", features: farms.map((f) => ({ type: "Feature", properties: { id: f.id, name: f.name }, geometry: f.geometry })),
});
const farmPoints = (farms: Farm[]): GeoJSON.FeatureCollection => ({
  type: "FeatureCollection", features: farms.map((f) => ({ type: "Feature", properties: { id: f.id, name: f.name }, geometry: { type: "Point", coordinates: [f.lon, f.lat] } })),
});

export default function MapPage({ user }: { user: User }) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<GlMap | null>(null);
  const [ready, setReady] = useState(false);
  const farms = useApi<Farm[]>("/farms");
  const layers = useApi<Layer[]>("/layers");
  const [layerId, setLayerId] = useState("auto");
  const [cropMap, setCropMap] = useState(true);
  const [tilted, setTilted] = useState(false);
  const [search] = useSearchParams();
  const at = search.get("at");
  const [status, setStatus] = useState("");
  const [baseError, setBaseError] = useState("");
  const [picked, setPicked] = useState<Picked | null>(null);
  const [points, setPoints] = useState<[number, number][]>([]);
  const [drawing, setDrawing] = useState(false);
  const [shape, setShape] = useState<{ geometry: GeoJSON.Geometry; method: "drawn" | "uploaded" } | null>(null);
  const [fileError, setFileError] = useState("");
  const go = useNavigate();
  const shown = useMemo(() => (layers.data ?? []).filter((l) => (layerId === "auto" ? l.auto : l.id === layerId)), [layers.data, layerId]);
  const staff = user.role !== "farmer";
  // Map handlers are attached once, so they read the current mode from here.
  const live = useRef({ drawing, shown });
  live.current = { drawing, shown };

  const dark = useDark();
  // Changing the theme builds a new map, which opens where the last one was.
  const view = useRef<{ center: [number, number]; zoom: number; pitch: number; bearing: number } | null>(null);
  useEffect(() => {
    const m = new maplibregl.Map({ container: box.current!, style: `https://tiles.openfreemap.org/styles/${dark ? "dark" : "liberty"}`, center: [-98, 47], zoom: 3.2, ...view.current });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl(), "top-right");
    m.addControl(new maplibregl.GeolocateControl({}), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    let started = false;
    const start = () => {
      if (m.getSource("farms")) return;
      started = true;
      for (const id of ["public", "farms", "points", "draft"]) m.addSource(id, { type: "geojson", data: EMPTY });
      // Place names stay readable on top of the crop colours.
      const symbols = m.getStyle().layers.filter((l) => l.type === "symbol");
      const names = symbols[0]?.id;
      if (dark) for (const l of symbols) for (const [k, v] of [["text-color", "#f4f7f4"], ["text-halo-color", "#10160f"], ["text-halo-width", 1.6], ["text-halo-blur", 0]] as const) m.setPaintProperty(l.id, k, v);
      for (const c of CROP_MAPS) {
        m.addSource(c.id, { type: "raster", tiles: [c.url], tileSize: 512, bounds: c.bounds as [number, number, number, number], minzoom: c.minzoom, maxzoom: 15, attribution: c.credit });
        // Strong from far away, faint once field lines show on top.
        m.addLayer({ id: c.id, type: "raster", source: c.id, paint: { "raster-opacity": ["interpolate", ["linear"], ["zoom"], 11, 0.75, 13, 0.4], "raster-resampling": "nearest" } }, names);
      }
      m.addLayer({ id: "public-fill", type: "fill", source: "public", paint: { "fill-color": "#ffffff", "fill-opacity": 0.05 } });
      m.addLayer({ id: "public-line", type: "line", source: "public", paint: { "line-color": dark ? "#f3e3b0" : "#3b2a00", "line-width": 1.4 } });
      if (m.getStyle().glyphs) m.addLayer({ id: "public-label", type: "symbol", source: "public", minzoom: 13,
        layout: { "text-field": ["get", "_text"], "text-font": ["Noto Sans Regular"], "text-size": 12, "text-max-width": 8 },
        paint: { "text-color": "#1c221d", "text-halo-color": "#ffffff", "text-halo-width": 1.6 } });
      m.addLayer({ id: "farms-fill", type: "fill", source: "farms", paint: { "fill-color": "#285c3c", "fill-opacity": 0.3 } });
      m.addLayer({ id: "farms-line", type: "line", source: "farms", paint: { "line-color": dark ? "#86d3a5" : "#17402a", "line-width": 2.5 } });
      m.addLayer({ id: "farms-dot", type: "circle", source: "points", maxzoom: 11, paint: { "circle-color": "#285c3c", "circle-radius": 7, "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
      m.addLayer({ id: "draft-fill", type: "fill", source: "draft", filter: ["==", "$type", "Polygon"], paint: { "fill-color": "#257de0", "fill-opacity": 0.2 } });
      m.addLayer({ id: "draft-line", type: "line", source: "draft", paint: { "line-color": "#1757ac", "line-width": 2 } });
      m.addLayer({ id: "draft-dot", type: "circle", source: "draft", filter: ["==", "$type", "Point"], paint: { "circle-color": "#1757ac", "circle-radius": 4 } });
      setReady(true);
    };
    m.on("load", start);
    m.on("error", (e) => {
      if (!m.isStyleLoaded() && !m.getSource("farms")) {
        // The street map is only a background. Farms must still show without it.
        setBaseError("The background map could not be loaded. Boundaries still work.");
        m.setStyle({ version: 8, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": dark ? "#10160f" : "#eef0ea" } }] });
        m.once("styledata", start);
      } else console.warn(e.error);
    });
    m.on("click", (e) => {
      if (live.current.drawing) return setPoints((p) => [...p, [e.lngLat.lng, e.lngLat.lat]]);
      const hit = m.queryRenderedFeatures(e.point, { layers: ["farms-fill", "farms-dot", "public-fill"].filter((l) => m.getLayer(l)) })[0] as MapGeoJSONFeature | undefined;
      if (hit?.layer.id.startsWith("farms")) go(`/farms/${hit.properties.id}`);
      else {
        const layer = hit && live.current.shown.find((l) => l.id === hit.properties._layer);
        const { lng, lat } = e.lngLat;
        const near = live.current.shown.filter(({ bounds: [w, so, ea, n] }) => lng > w && lng < ea && lat > so && lat < n).map((l) => l.min_zoom);
        if (!layer && near.length && m.getZoom() < Math.min(...near)) m.easeTo({ center: e.lngLat, zoom: Math.min(...near) + 1 });
        setPicked(layer ? { layer, id: String(hit.properties[layer.id_field]), label: landLabel(hit.properties[layer.label_field]) } : null);
      }
    });
    return () => {
      const c = m.getCenter();
      if (started) view.current = { center: [c.lng, c.lat], zoom: m.getZoom(), pitch: m.getPitch(), bearing: m.getBearing() };
      map.current = null; setReady(false); m.remove();
    };
  }, [go, dark]);

  useEffect(() => {
    if (!ready || !farms.data || !map.current) return;
    (map.current.getSource("farms") as GeoJSONSource).setData(farmFeatures(farms.data));
    (map.current.getSource("points") as GeoJSONSource).setData(farmPoints(farms.data));
    if (at && !view.current) {
      const [lon, lat] = at.split(",").map(Number);
      if (Number.isFinite(lon) && Number.isFinite(lat)) return void map.current.jumpTo({ center: [lon, lat], zoom: 14 });
    }
    if (!farms.data.length || view.current) return;
    const b = new maplibregl.LngLatBounds();
    farms.data.forEach((f) => b.extend([f.lon, f.lat]));
    map.current.fitBounds(b, { padding: 80, maxZoom: 12, animate: false });
  }, [ready, farms.data, at]);

  useEffect(() => {
    if (ready) CROP_MAPS.forEach((c) => map.current?.setLayoutProperty(c.id, "visibility", cropMap ? "visible" : "none"));
  }, [ready, cropMap]);

  // Public boundaries come straight from the agency that publishes them, for the area on screen.
  const request = useRef(0);
  const loadLayer = useCallback(async () => {
    const m = map.current;
    if (!m || !ready) return;
    const mine = ++request.current;
    const src = m.getSource("public") as GeoJSONSource;
    if (!shown.length) { src.setData(EMPTY); return setStatus(""); }
    const b = m.getBounds();
    const here = shown.filter(({ bounds: [w, so, e, n] }) => b.getWest() < e && b.getEast() > w && b.getSouth() < n && b.getNorth() > so);
    const close = here.filter((l) => m.getZoom() >= l.min_zoom);
    if (!close.length) { src.setData(EMPTY); return setStatus(here.length ? "Click anywhere on the map to zoom in to its field boundaries." : "No boundary layer covers this area. You can draw one."); }
    setStatus("Loading boundaries…");
    let cut = false;
    const answers = await Promise.allSettled(close.map(async (l) => {
      const q = new URLSearchParams({
        where: l.where, geometry: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].join(","), geometryType: "esriGeometryEnvelope",
        inSR: "4326", outSR: "4326", spatialRel: "esriSpatialRelIntersects", outFields: [...new Set([l.id_field, l.label_field, l.crop_field ?? l.id_field])].join(","),
        returnGeometry: "true", geometryPrecision: "6", f: "geojson",
      });
      const r = await fetch(`${l.url}/query?${q}`);
      const data = await r.json();
      if (!r.ok || !Array.isArray(data.features)) throw new Error();
      cut ||= !!(data.exceededTransferLimit || data.properties?.exceededTransferLimit);
      return data.features.map((f: GeoJSON.Feature) => {
        const p = f.properties ?? {};
        return { ...f, properties: { ...p, _layer: l.id, _text: l.crop_field ? l.crop_names?.[p[l.crop_field]] ?? "" : landLabel(p[l.label_field]) } };
      }) as GeoJSON.Feature[];
    }));
    if (mine !== request.current) return;
    const features = answers.flatMap((a) => (a.status === "fulfilled" ? a.value : []));
    const down = close.filter((_, i) => answers[i].status === "rejected").map((l) => l.source);
    src.setData({ type: "FeatureCollection", features });
    setStatus([features.length ? `${features.length.toLocaleString()} boundaries shown${cut ? ", with more if you zoom in" : ""}. Click one for its information.` : down.length ? "" : "The source lists none here.",
      features.length ? `Source: ${close.filter((_, i) => answers[i].status === "fulfilled" && (answers[i] as PromiseFulfilledResult<unknown[]>).value.length).map((l) => l.source).join("; ")}.` : "",
      down.length ? `${down.join(", ")} could not be reached. Try again later.` : ""].filter(Boolean).join(" "));
  }, [shown, ready]);
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    void loadLayer();
    m.on("moveend", loadLayer);
    return () => { m.off("moveend", loadLayer); };
  }, [loadLayer, ready]);

  useEffect(() => {
    if (!ready || !map.current) return;
    const features: GeoJSON.Feature[] = points.map((p) => ({ type: "Feature", properties: {}, geometry: { type: "Point", coordinates: p } }));
    if (points.length > 1) features.push({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: points } });
    if (shape) features.push({ type: "Feature", properties: {}, geometry: shape.geometry });
    (map.current.getSource("draft") as GeoJSONSource).setData({ type: "FeatureCollection", features });
    map.current.getCanvas().style.cursor = drawing ? "crosshair" : "";
  }, [points, shape, drawing, ready]);

  const finish = () => {
    setShape({ geometry: { type: "Polygon", coordinates: [[...points, points[0]]] }, method: "drawn" });
    setPoints([]); setDrawing(false);
  };
  async function upload(file: File) {
    setFileError("");
    try {
      const j = JSON.parse(await file.text());
      const found = (j.type === "FeatureCollection" ? j.features : [j]).map((f: any) => f.geometry ?? f);
      if (found.length !== 1) throw new Error("The file must hold exactly one boundary.");
      const g = found[0];
      if (!["Polygon", "MultiPolygon"].includes(g?.type)) throw new Error("The boundary must be a polygon.");
      setShape({ geometry: g, method: "uploaded" });
      const b = new maplibregl.LngLatBounds();
      (g.type === "Polygon" ? [g.coordinates] : g.coordinates).forEach((p: any) => p[0].forEach((c: any) => b.extend([c[0], c[1]])));
      map.current?.fitBounds(b, { padding: 80 });
    } catch (e) {
      setFileError(e instanceof SyntaxError ? "That is not a GeoJSON file." : (e as Error).message);
    }
  }
  const open = ({ id }: { id: string }) => go(`/farms/${id}`);

  return (
    <div className="mapwrap">
      <aside>
        <h1>Map</h1>
        <State error={farms.error || layers.error} />
        {baseError && <p className="bad">{baseError}</p>}
        <p className="muted">{farms.data ? `${farms.data.length} saved ${farms.data.length === 1 ? "farm" : "farms"}, in green.` : "Loading farms…"}</p>
        {farms.data && farms.data.length > 0 && <Field label="Go to a farm"><select value="" onChange={(e) => {
          const f = farms.data!.find((x) => x.id === e.target.value);
          if (f) map.current?.jumpTo({ center: [f.lon, f.lat], zoom: 14 });
        }}><option value="">Choose…</option>{farms.data.map((f) => <option key={f.id} value={f.id}>{f.name}, {place(f)}, {area(f.area_ha, f.country)}</option>)}</select></Field>}
        {picked && <Peek key={picked.layer.id + picked.id} picked={picked} staff={staff} />}
        <Field label="Jump to farmland in"><select value="" disabled={!ready} onChange={(e) => {
          const j = JUMPS.find((x) => x[0] === e.target.value);
          if (j) map.current?.jumpTo({ center: [j[1], j[2]], zoom: j[0] === "British Columbia" ? 14.2 : 13 });
        }}><option value="">Choose…</option>{JUMPS.map(([n]) => <option key={n}>{n}</option>)}</select></Field>
        <p><button aria-pressed={tilted} onClick={() => { map.current?.easeTo({ pitch: tilted ? 0 : 58, bearing: tilted ? 0 : -18 }); setTilted(!tilted); }}>{tilted ? "Flat view" : "3D view"}</button></p>
        <Field label="Boundaries"><select value={layerId} onChange={(e) => { setLayerId(e.target.value); setPicked(null); }}>
          <option value="auto">Fields and quarter sections</option>{layers.data?.filter((l) => !l.auto).map((l) => <option key={l.id} value={l.id}>{l.title}{l.has_owner && staff ? ", with owners" : ""}</option>)}<option value="">None</option></select></Field>
        <p aria-live="polite">{status}</p>
        <label className="check"><input type="checkbox" checked={cropMap} onChange={(e) => setCropMap(e.target.checked)} /> Show the 2025 crop map</label>
        {cropMap && <details><summary>Crop colours</summary>{Object.entries(LEGEND).map(([c, items]) => <div key={c}><p className="muted">{c}</p><ul className="legend">{items.map(([n, hex]) => <li key={n}><i style={{ background: hex }} />{n}</li>)}</ul></div>)}
          <p className="note">Main crops only. Satellite crop maps from USDA and Agriculture and Agri-Food Canada.</p></details>}
        <h3>Add your own boundary</h3>
        {!drawing && !shape && <p><button onClick={() => { setDrawing(true); setPicked(null); }}>Draw on the map</button></p>}
        {drawing && <p>Click each corner. {points.length} so far.<br />
          <button className="primary" disabled={points.length < 3} onClick={finish}>Finish</button> <button disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>Undo</button> <button onClick={() => { setDrawing(false); setPoints([]); }}>Cancel</button></p>}
        {!drawing && !shape && <Field label="Or upload GeoJSON"><input type="file" accept=".geojson,.json" onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = ""; }} /></Field>}
        {fileError && <p className="bad" role="alert">{fileError}</p>}
        {shape && <SaveShape shape={shape} cancel={() => setShape(null)} done={open} />}
      </aside>
      <div ref={box} className="map" />
    </div>
  );
}

/** A first look at the clicked field, with a way into everything else. */
function Peek({ picked, staff }: { picked: Picked; staff: boolean }) {
  const base = `/public/${picked.layer.id}/${encodeURIComponent(picked.id)}`;
  const field = useApi<any>(base);
  const crops = useApi<Section[]>(`${base}/facts/crops`);
  const s = crops.data?.[0];
  const main = new Map<number, string>();
  for (const h of s?.data?.history ?? []) if (h.is_crop && !main.has(h.year)) main.set(h.year, h.crop);
  return (
    <section className="card"><h3>{field.data?.name ?? picked.label}</h3>
      <State error={field.error} loading={!field.data && !field.error} />
      {field.data && <p className="muted">{place(field.data)}, {area(field.data.area_ha, field.data.country)}</p>}
      {staff && field.data && <p>Owner of record: {field.data.owner_name ?? <span className="na">Not available</span>}</p>}
      <p><strong>Main crop each year</strong></p>
      {!s ? (crops.error ? <State error={crops.error} /> : <p className="muted">Asking the official source…</p>)
        : main.size ? <ul className="years">{[...main].slice(0, 6).map(([y, c]) => <li key={y}><b>{y}</b> {c}</li>)}</ul> : <p>{s.reason ?? "The crop map shows no crop here."}</p>}
      {s && <Provenance source={s.source} url={s.source_url} asOf={s.as_of} />}
      <p><Link className="button primary" to={`/field/${picked.layer.id}/${encodeURIComponent(picked.id)}`}>Soil, weather, water and analysis</Link></p>
    </section>
  );
}

function SaveShape({ shape, cancel, done }: { shape: { geometry: GeoJSON.Geometry; method: string }; cancel: () => void; done: (f: { id: string }) => void }) {
  const [country, setCountry] = useState("US");
  return (
    <section className="card"><h3>Save this boundary</h3>
      <Form button="Save farm" onSubmit={async (v) => done(await api("/farms/drawn", "POST", { ...shape, ...v }))}>
        <Field label="Farm name"><input name="name" required /></Field>
        <Field label="Country"><select name="country" value={country} onChange={(e) => setCountry(e.target.value)}><option value="US">United States</option><option value="CA">Canada</option></select></Field>
        {country === "CA" && <Field label="Province or territory"><select name="region" required defaultValue=""><option value="" disabled>Choose…</option>{PROVINCES.map((p) => <option key={p}>{p}</option>)}</select></Field>}
      </Form><button className="link" onClick={cancel}>Discard</button></section>
  );
}
