import { useCallback, useEffect, useState } from "react";

export type Role = "admin" | "sales" | "farmer";
export type User = { id: string; email: string; name: string; role: Role };
export type Session = { user: User | null; views: Pick<User, "id" | "name" | "role">[] | null; viewing: string | null; needs_setup: boolean; signup_open: boolean };
export type Farm = {
  id: string; name: string; country: "US" | "CA"; region: string; county_name: string | null; area_ha: number;
  owner_name: string | null; boundary_source: string; geometry: GeoJSON.Polygon | GeoJSON.MultiPolygon;
  lat: number; lon: number; created_at: string;
};
export type FarmDetail = Farm & {
  boundary_url: string | null; boundary_as_of: string | null; boundary_retrieved_at: string;
  owner_address: string | null; owner_source: string | null; owner_url: string | null; owner_as_of: string | null;
  owner_retrieved_at: string | null; share_records: boolean; private_records: number; can_edit: boolean;
  can_share: boolean; farmer: { id: string; name: string; email: string } | null;
};
/** A public field or parcel nobody has saved. */
export type PublicField = Pick<FarmDetail, "name" | "country" | "region" | "county_name" | "area_ha" | "geometry" | "lat" | "lon" |
  "boundary_source" | "boundary_url" | "boundary_as_of" | "boundary_retrieved_at" | "owner_name" | "owner_address"> &
  { boundary_note: string; saved_id: string | null };
export type Section = {
  id: string; title: string; status: "ok" | "not_available" | "setup" | "error"; reason?: string;
  source: string | null; source_url: string | null; as_of: string | null; retrieved_at: string; note: string | null;
  columns: string[]; rows: (string | number | null)[][]; data: any;
};
export type Layer = {
  id: string; title: string; country: string; region: string | null; url: string; id_field: string; where: string;
  label_field: string; min_zoom: number; auto: boolean;
  crop_field: string | null; crop_names: Record<string, string> | null; source: string; info: string; note: string; has_owner: boolean;
  bounds: [number, number, number, number];
};

/** The view an admin is trying out, kept for this browser tab. */
const VIEW = "view-as";
export const viewAs = () => sessionStorage.getItem(VIEW) ?? "";
export const setViewAs = (v: string) => (v ? sessionStorage.setItem(VIEW, v) : sessionStorage.removeItem(VIEW));

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch("/api" + path, {
      method, headers: { ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...(viewAs() ? { "X-View-As": viewAs() } : {}) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The server could not be reached. Check your connection.");
  }
  const data = await r.json().catch(() => null);
  if (r.ok) return data as T;
  if (r.status === 401 && path !== "/login") window.dispatchEvent(new Event("signed-out"));
  const detail = data?.detail;
  // FastAPI reports form problems as a list, one per field.
  const text = Array.isArray(detail)
    ? detail.map((d: any) => `${d.loc?.at(-1)}: ${d.msg}`).join(". ")
    : detail || `Something went wrong (${r.status}).`;
  throw new Error(text);
}

export function useApi<T>(path: string | null) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    api<T>(path).then((data) => live && setState({ path, data }), (e) => live && setState({ path, error: e.message }));
    return () => { live = false; };
  }, [path, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  const current = state.path === path ? state : { path };
  return { data: current.data as T | undefined, error: current.error as string | undefined, reload };
}

export const day = (iso: string | null | undefined) =>
  iso ? new Date(iso.length === 10 ? iso + "T12:00" : iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "";
export const today = () => new Date().toLocaleDateString("en-CA");
export const area = (ha: number, country: string) =>
  country === "US" ? `${(ha / 0.40468564224).toLocaleString(undefined, { maximumFractionDigits: 0 })} acres`
    : `${ha.toLocaleString(undefined, { maximumFractionDigits: 1 })} ha`;
export const place = (f: { region: string; county_name: string | null; country: string }) =>
  [f.county_name, f.region, f.country === "US" ? "US" : "Canada"].filter(Boolean).join(", ");
