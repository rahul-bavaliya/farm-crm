import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as GlMap, MapGeoJSONFeature } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api, area, type Farm, type Layer, place, type User, useApi } from "../api";
import { Field, Form, Provenance, State } from "../ui";

maplibregl.setWorkerUrl(workerUrl);

const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
const PROVINCES = "AB,BC,MB,NB,NL,NS,NT,NU,ON,PE,QC,SK,YT".split(",");
type Picked = { layer: Layer; props: Record<string, any> };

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
  const [layerId, setLayerId] = useState("");
  const [status, setStatus] = useState("");
  const [baseError, setBaseError] = useState("");
  const [picked, setPicked] = useState<Picked | null>(null);
  const [points, setPoints] = useState<[number, number][]>([]);
  const [drawing, setDrawing] = useState(false);
  const [shape, setShape] = useState<{ geometry: GeoJSON.Geometry; method: "drawn" | "uploaded" } | null>(null);
  const [fileError, setFileError] = useState("");
  const go = useNavigate();
  const layer = layers.data?.find((l) => l.id === layerId);
  const staff = user.role !== "farmer";
  // Map handlers are attached once, so they read the current mode from here.
  const live = useRef({ drawing, layer });
  live.current = { drawing, layer };

  useEffect(() => {
    const m = new maplibregl.Map({ container: box.current!, style: "https://tiles.openfreemap.org/styles/liberty", center: [-98, 47], zoom: 3.2 });
    map.current = m;
    m.addControl(new maplibregl.NavigationControl(), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }));
    const start = () => {
      if (m.getSource("farms")) return;
      for (const id of ["public", "farms", "points", "draft"]) m.addSource(id, { type: "geojson", data: EMPTY });
      m.addLayer({ id: "public-fill", type: "fill", source: "public", paint: { "fill-color": "#f2a600", "fill-opacity": 0.15 } });
      m.addLayer({ id: "public-line", type: "line", source: "public", paint: { "line-color": "#8a5a00", "line-width": 1.2 } });
      m.addLayer({ id: "farms-fill", type: "fill", source: "farms", paint: { "fill-color": "#285c3c", "fill-opacity": 0.3 } });
      m.addLayer({ id: "farms-line", type: "line", source: "farms", paint: { "line-color": "#17402a", "line-width": 2.5 } });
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
        m.setStyle({ version: 8, sources: {}, layers: [{ id: "bg", type: "background", paint: { "background-color": "#eef0ea" } }] });
        m.once("styledata", start);
      } else console.warn(e.error);
    });
    m.on("click", (e) => {
      if (live.current.drawing) return setPoints((p) => [...p, [e.lngLat.lng, e.lngLat.lat]]);
      const hit = m.queryRenderedFeatures(e.point, { layers: ["farms-fill", "farms-dot", "public-fill"].filter((l) => m.getLayer(l)) })[0] as MapGeoJSONFeature | undefined;
      if (hit?.layer.id.startsWith("farms")) go(`/farms/${hit.properties.id}`);
      else if (hit && live.current.layer) setPicked({ layer: live.current.layer, props: hit.properties });
      else setPicked(null);
    });
    return () => { map.current = null; m.remove(); };
  }, [go]);

  useEffect(() => {
    if (!ready || !farms.data || !map.current) return;
    (map.current.getSource("farms") as GeoJSONSource).setData(farmFeatures(farms.data));
    (map.current.getSource("points") as GeoJSONSource).setData(farmPoints(farms.data));
    if (!farms.data.length) return;
    const b = new maplibregl.LngLatBounds();
    farms.data.forEach((f) => b.extend([f.lon, f.lat]));
    map.current.fitBounds(b, { padding: 80, maxZoom: 12, animate: false });
  }, [ready, farms.data]);

  // Public boundaries come straight from the agency that publishes them, for the area on screen.
  const request = useRef(0);
  const loadLayer = useCallback(async () => {
    const m = map.current;
    if (!m || !ready) return;
    const mine = ++request.current;
    const src = m.getSource("public") as GeoJSONSource;
    if (!layer) { src.setData(EMPTY); return setStatus(""); }
    if (m.getZoom() < layer.min_zoom) { src.setData(EMPTY); return setStatus("Zoom in further to see these boundaries."); }
    setStatus("Loading boundaries…");
    const b = m.getBounds();
    const fields = [...new Set([layer.id_field, layer.label_field, ...(staff && layer.has_owner ? OWNER[layer.id] ?? [] : [])])];
    const q = new URLSearchParams({
      where: layer.where, geometry: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].join(","), geometryType: "esriGeometryEnvelope",
      inSR: "4326", outSR: "4326", spatialRel: "esriSpatialRelIntersects", outFields: fields.join(","), returnGeometry: "true",
      geometryPrecision: "6", f: "geojson",
    });
    try {
      const r = await fetch(`${layer.url}/query?${q}`);
      const data = await r.json();
      if (!r.ok || !Array.isArray(data.features)) throw new Error();
      if (mine !== request.current) return;
      src.setData(data);
      const cut = data.exceededTransferLimit || data.properties?.exceededTransferLimit;
      setStatus(data.features.length ? `${data.features.length.toLocaleString()} shown${cut ? ". There are more, so zoom in" : ""}. Click one to add it.` : "The source lists none here.");
    } catch {
      if (mine === request.current) { src.setData(EMPTY); setStatus(`${layer.source} could not be reached. Try again later.`); }
    }
  }, [layer, ready, staff]);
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
  const owner = picked && (OWNER[picked.layer.id] ?? []).map((k) => picked.props[k]).filter(Boolean).join(" & ");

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
        <h3>Add a farm</h3>
        <Field label="From a public boundary layer"><select value={layerId} onChange={(e) => {
          setLayerId(e.target.value); setPicked(null);
          const l = layers.data?.find((x) => x.id === e.target.value);
          const m = map.current;
          if (l && m) {
            const c = m.getCenter(), [w, s, ea, n] = l.bounds;
            if (c.lng < w || c.lng > ea || c.lat < s || c.lat > n) m.fitBounds([[w, s], [ea, n]], { animate: false });
          }
        }}><option value="">None</option>{layers.data?.map((l) => <option key={l.id} value={l.id}>{l.title}{l.has_owner && staff ? ", with owners" : ""}</option>)}</select></Field>
        {layer && <><p className="note">{layer.note}</p><p aria-live="polite">{status}</p><Provenance source={layer.source} url={layer.info} asOf="see the source" /></>}
        {picked && <section className="card"><h3>{picked.props[picked.layer.label_field] ?? "Selected boundary"}</h3>
          {staff && <p>Owner of record: {owner || <span className="na">Not available</span>}</p>}
          <Form key={picked.props[picked.layer.id_field]} button="Save as a farm" onSubmit={async (v) => open(await api("/farms/from-source", "POST", { layer: picked.layer.id, feature_id: String(picked.props[picked.layer.id_field]), name: v.name }))}>
            <Field label="Farm name"><input name="name" required /></Field></Form></section>}
        <h3>Or use your own boundary</h3>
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

const OWNER: Record<string, string[]> = { "mt-parcels": ["OwnerName"], "wi-parcels": ["OWNERNME1", "OWNERNME2"] };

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
