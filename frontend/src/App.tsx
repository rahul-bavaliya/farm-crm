import { lazy, Suspense, useEffect } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { api, type Role, type Session, setViewAs, useApi, viewAs } from "./api";
import { Field, Form, State } from "./ui";
import Crm from "./pages/Crm";
import FarmPage, { FieldPage } from "./pages/FarmPage";
import Farms from "./pages/Farms";
import Home from "./pages/Home";
import Users from "./pages/Users";

const MapPage = lazy(() => import("./pages/MapPage"));

const PORTAL: Record<Role, { title: string; nav: [string, string][] }> = {
  admin: { title: "Admin", nav: [["/", "Overview"], ["/map", "Map"], ["/farms", "Farms"], ["/contacts", "Contacts"], ["/tasks", "Tasks"], ["/activity", "Notes and visits"], ["/users", "People"]] },
  sales: { title: "Sales", nav: [["/", "Today"], ["/map", "Map"], ["/farms", "Farms"], ["/contacts", "Contacts"], ["/tasks", "Tasks"], ["/activity", "Notes and visits"]] },
  farmer: { title: "Farmer", nav: [["/", "My farm"], ["/map", "Map"], ["/tasks", "My tasks"], ["/activity", "My notes"], ["/contacts", "My contacts"]] },
};

export default function App() {
  const { data, error, reload } = useApi<Session>("/session");
  useEffect(() => {
    window.addEventListener("signed-out", reload);
    return () => window.removeEventListener("signed-out", reload);
  }, [reload]);
  // A stored view can outlive the account it points to, or the admin's session.
  useEffect(() => { if (data && !data.viewing && viewAs()) { setViewAs(""); reload(); } }, [data, reload]);
  if (!data) return <main className="auth"><h1>Farm CRM</h1><State error={error} loading={!error} /></main>;
  if (!data.user) return <SignIn session={data} done={reload} />;
  const user = data.user;
  const portal = PORTAL[user.role];
  const look = (v: string) => { setViewAs(v); location.hash = "#/"; reload(); };
  return (
    <>
      {data.viewing && <p className="viewing" role="status">You are seeing the site as <strong>{user.name}</strong> ({user.role}). You can look but not change anything.
        {user.role === "farmer" && " A farmer's own notes, contacts and tasks stay hidden."} <button onClick={() => look("")}>Back to admin</button></p>}
      <header>
        <strong className="brand">Farm CRM <span>{portal.title}</span></strong>
        <nav>{portal.nav.map(([to, label]) => <NavLink key={to} to={to} end={to === "/"}>{label}</NavLink>)}</nav>
        {data.views && <label className="view-as">View as <select value={data.viewing ?? ""} onChange={(e) => look(e.target.value)}>
          <option value="">Admin (you)</option><option value="sales">Sales team</option><option value="farmer">New farmer</option>
          {data.views.length > 0 && <optgroup label="One person">{data.views.map((v) => <option key={v.id} value={v.id}>{v.name} ({v.role})</option>)}</optgroup>}
        </select></label>}
        <span className="who">{user.name} <button className="link" onClick={() => api("/logout", "POST").finally(() => { setViewAs(""); reload(); })}>Sign out</button></span>
      </header>
      <main>
        <Suspense key={data.viewing ?? ""} fallback={<State loading />}>
          <Routes>
            <Route path="/" element={<Home user={user} />} />
            <Route path="/map" element={<MapPage user={user} />} />
            <Route path="/farms" element={<Farms />} />
            <Route path="/farms/:id" element={<FarmPage user={user} />} />
            <Route path="/field/:layer/:fid" element={<FieldPage user={user} />} />
            {(["contacts", "tasks", "activity"] as const).map((k) => <Route key={k} path={"/" + k} element={<Crm kind={k} user={user} />} />)}
            {user.role === "admin" && <Route path="/users" element={<Users me={user} />} />}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
    </>
  );
}

function SignIn({ session, done }: { session: Session; done: () => void }) {
  const send = (path: string) => async (v: Record<string, string>) => { await api(path, "POST", v); location.hash = "#/"; done(); };
  const account = (
    <>
      <Field label="Your name"><input name="name" required autoComplete="name" /></Field>
      <Field label="Email"><input name="email" type="email" required autoComplete="username" /></Field>
      <Field label="Password (10 characters or more)"><input name="password" type="password" minLength={10} required autoComplete="new-password" /></Field>
    </>
  );
  if (session.needs_setup) return (
    <main className="auth"><h1>Set up Farm CRM</h1><p>Create the first admin. The setup key is the SETUP_KEY you set on the server.</p>
      <Form button="Create admin" onSubmit={send("/setup")}><Field label="Setup key"><input name="setup_key" type="password" required /></Field>{account}</Form></main>
  );
  return (
    <main className="auth">
      <h1>Farm CRM</h1>
      <Form button="Sign in" onSubmit={send("/login")}>
        <Field label="Email"><input name="email" type="email" required autoComplete="username" /></Field>
        <Field label="Password"><input name="password" type="password" required autoComplete="current-password" /></Field>
      </Form>
      {session.signup_open && <details><summary>I'm a farmer and need an account</summary>
        <p className="muted">Your yields, soil tests and notes stay private unless you choose to share them with the sales team. The site admin can always see your farms and records.</p>
        <Form button="Create farmer account" onSubmit={send("/register")}>{account}</Form></details>}
    </main>
  );
}
