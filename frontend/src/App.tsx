import { lazy, Suspense, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { api, type Role, type Session, setViewAs, useApi, viewAs } from "./api";
import Tour, { TOUR_KEY } from "./Tour";
import { State } from "./ui";
import Crm from "./pages/Crm";
import Deals from "./pages/Deals";
import FarmPage, { FieldPage } from "./pages/FarmPage";
import Farms from "./pages/Farms";
import Home from "./pages/Home";
import ThemeSwitch from "./ThemeSwitch";
import Landing from "./pages/Landing";
import Trust from "./pages/Trust";
import Users from "./pages/Users";

const MapPage = lazy(() => import("./pages/MapPage"));

const PORTAL: Record<Role, { title: string; nav: [string, string][] }> = {
  admin: { title: "Admin", nav: [["/", "Overview"], ["/map", "Map"], ["/farms", "Farms"], ["/deals", "Deals"], ["/contacts", "Contacts"], ["/tasks", "Tasks"], ["/activity", "Notes and visits"], ["/users", "People"], ["/trust", "Data and trust"]] },
  sales: { title: "Sales", nav: [["/", "Today"], ["/map", "Map"], ["/farms", "Farms"], ["/deals", "Deals"], ["/contacts", "Contacts"], ["/tasks", "Tasks"], ["/activity", "Notes and visits"], ["/trust", "Data and trust"]] },
  farmer: { title: "Customer", nav: [["/", "My farm"], ["/map", "Map"], ["/tasks", "My tasks"], ["/activity", "My notes"], ["/contacts", "My contacts"], ["/trust", "Data and trust"]] },
};

export default function App() {
  const { data, error, reload } = useApi<Session>("/session");
  useEffect(() => {
    window.addEventListener("signed-out", reload);
    return () => window.removeEventListener("signed-out", reload);
  }, [reload]);
  // A stored view can outlive the account it points to, or the admin's session.
  useEffect(() => { if (data && !data.viewing && viewAs()) { setViewAs(""); reload(); } }, [data, reload]);
  const [tour, setTour] = useState(false);
  const me = data?.user, looking = !!data?.viewing;
  useEffect(() => { if (me?.role === "farmer" && !looking && !localStorage.getItem(TOUR_KEY)) setTour(true); }, [me?.id, me?.role, looking]);
  if (!data) return <main className="auth"><h1>Farm CRM</h1><State error={error} loading={!error} /></main>;
  if (!data.user) return <Landing session={data} done={reload} />;
  const user = data.user;
  const portal = PORTAL[user.role];
  const look = (v: string) => { setViewAs(v); location.hash = "#/"; reload(); };
  return (
    <div className="shell">
      {data.viewing && <p className="viewing" role="status">You are seeing the site as <strong>{user.name}</strong> ({user.role}). You can look but not change anything.
        {user.role === "farmer" && " A farmer's own notes, contacts and tasks stay hidden."} <button onClick={() => look("")}>Back to admin</button></p>}
      <header>
        <strong className="brand">Farm CRM <span>{portal.title}</span></strong>
        <nav>{portal.nav.map(([to, label]) => <NavLink key={to} to={to} end={to === "/"}><Icon name={to} />{label}</NavLink>)}</nav>
        {data.views && <label className="view-as">View as <select value={data.viewing ?? ""} onChange={(e) => look(e.target.value)}>
          <option value="">Admin (you)</option><option value="sales">Sales team</option><option value="farmer">New farmer</option>
          {data.views.length > 0 && <optgroup label="One person">{data.views.map((v) => <option key={v.id} value={v.id}>{v.name} ({v.role})</option>)}</optgroup>}
        </select></label>}
        <ThemeSwitch />
        <span className="who">{user.name} <button className="link" onClick={() => api("/logout", "POST").finally(() => { setViewAs(""); reload(); })}>Sign out</button></span>
      </header>
      <main>
        <Suspense key={data.viewing ?? ""} fallback={<State loading />}>
          <Routes>
            <Route path="/" element={<Home user={user} tour={() => setTour(true)} />} />
            <Route path="/map" element={<MapPage user={user} />} />
            <Route path="/trust" element={<Trust user={data.viewing ? undefined : user} />} />
            {user.role !== "farmer" && <Route path="/deals" element={<Deals />} />}
            <Route path="/farms" element={<Farms />} />
            <Route path="/farms/:id" element={<FarmPage user={user} />} />
            <Route path="/field/:layer/:fid" element={<FieldPage user={user} />} />
            {(["contacts", "tasks", "activity"] as const).map((k) => <Route key={k} path={"/" + k} element={<Crm kind={k} user={user} />} />)}
            {user.role === "admin" && <Route path="/users" element={<Users me={user} />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
      {tour && <Tour close={() => { localStorage.setItem(TOUR_KEY, "1"); setTour(false); }} />}
    </div>
  );
}

const ICONS: Record<string, string> = {
  "/": "M3 11l9-7 9 7v9h-6v-6H9v6H3z", "/map": "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2zM9 4v14M15 6v14", "/farms": "M12 21V9M12 13c-5 0-6-4-6-6 4 0 6 2 6 6zM12 10c5 0 6-4 6-6-4 0-6 2-6 6z",
  "/deals": "M4 5h4v14H4zM10 5h4v9h-4zM16 5h4v6h-4z", "/contacts": "M12 12a4 4 0 100-8 4 4 0 000 8zM4 20c1-5 15-5 16 0", "/tasks": "M4 6l2 2 3-4M4 14l2 2 3-4M12 6h8M12 15h8",
  "/activity": "M5 4h14v12l-4 4H5zM9 9h6M9 13h4", "/users": "M9 11a3 3 0 100-6 3 3 0 000 6zM3 19c1-4 11-4 12 0M16 11a3 3 0 000-6M17 14c3 0 4 2 4 5", "/trust": "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM8 12l3 3 5-6",
};
const Icon = ({ name }: { name: string }) => <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;
