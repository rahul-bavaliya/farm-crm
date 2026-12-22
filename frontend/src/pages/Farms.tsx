import { useState } from "react";
import { Link } from "react-router";
import { area, type Farm, place, useApi } from "../api";
import { NA, State, Table } from "../ui";

export default function Farms() {
  const { data, error } = useApi<Farm[]>("/farms");
  const [q, setQ] = useState("");
  const shown = (data ?? []).filter((f) => [f.name, f.owner_name, place(f)].join(" ").toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <h1>Farms</h1>
      <p><input aria-label="Search farms" placeholder="Search name, owner or place" value={q} onChange={(e) => setQ(e.target.value)} /> <Link className="button" to="/map">Add from the map</Link></p>
      <State error={error} loading={!data && !error} />
      {data && (shown.length ? <Table limit={50} columns={["Farm", "Place", "Area", "Owner of record", "Boundary from"]}
        rows={shown.map((f) => [<Link to={`/farms/${f.id}`}>{f.name}</Link>, place(f), area(f.area_ha, f.country), f.owner_name ?? <NA />, f.boundary_source])} />
        : <p className="muted">{data.length ? "No farm matches." : "No farms yet."}</p>)}
    </>
  );
}
