import { lazy, Suspense, useState } from "react";
import { Link, Route, Routes } from "react-router";
import { api, type Session } from "../api";
import { Field, Form } from "../ui";
import Trust from "./Trust";

const Field3D = lazy(() => import("../Field3D"));

export default function Landing({ session, done }: { session: Session; done: () => void }) {
  return (
    <div className="landing">
      <div className="top"><Link className="logo" to="/">Farm CRM</Link><Link to="/trust">Data and trust</Link></div>
      <Routes><Route path="/trust" element={<main><Trust /></main>} /><Route path="*" element={<Hero session={session} done={done} />} /></Routes>
    </div>
  );
}

function Hero({ session, done }: { session: Session; done: () => void }) {
  const [who, setWho] = useState<"customer" | "team">("customer");
  const [fresh, setFresh] = useState(false);
  const send = (path: string) => async (v: Record<string, string>) => { await api(path, "POST", v); location.hash = "#/"; done(); };
  const account = (
    <>
      <Field label="Your name"><input name="name" required autoComplete="name" /></Field>
      <Field label="Email"><input name="email" type="email" required autoComplete="username" /></Field>
      <Field label="Password (10 characters or more)"><input name="password" type="password" minLength={10} required autoComplete="new-password" /></Field>
    </>
  );
  return (
    <>
      <section className="hero">
        <Suspense fallback={null}><Field3D className="backdrop" /></Suspense>
        <div className="pitch"><h1>Know your field from seed to sale</h1>
          <p>Crops, soil, weather, water and prices for farmland across the US and Canada, from official sources you can check.</p></div>
        <div className="signin">
          {session.needs_setup ? <><h2>Set up Farm CRM</h2><p>Create the first admin. The setup key is the SETUP_KEY you set on the server.</p>
            <Form button="Create admin" onSubmit={send("/setup")}><Field label="Setup key"><input name="setup_key" type="password" required /></Field>{account}</Form></> : <>
            <div className="switch" role="group" aria-label="Who is signing in">
              <button aria-pressed={who === "customer"} onClick={() => setWho("customer")}>Customer</button>
              <button aria-pressed={who === "team"} onClick={() => { setWho("team"); setFresh(false); }}>Our team</button></div>
            <h2>{fresh ? "Create your customer account" : who === "customer" ? "See your farm's analysis" : "Team sign in"}</h2>
            {fresh ? <>
              <p className="note">Your yields, soil tests and crop dates stay private unless you share them with the sales team. The site admin can see your farms and those records, but not your sales, notes, contacts or tasks. <Link to="/trust">Read more</Link></p>
              <Form button="Create account" onSubmit={send("/register")}>{account}</Form><button className="link" onClick={() => setFresh(false)}>I already have an account</button></>
              : <><Form button="Sign in" onSubmit={send("/login")}>
                <Field label="Email"><input name="email" type="email" required autoComplete="username" /></Field>
                <Field label="Password"><input name="password" type="password" required autoComplete="current-password" /></Field></Form>
                {who === "customer" && (session.signup_open ? <button className="link" onClick={() => setFresh(true)}>New here? Create a customer account</button> : <p className="note">Ask us for an account.</p>)}
                {who === "team" && <p className="note">Admins create team accounts under People.</p>}</>}
          </>}
        </div>
      </section>
      <section className="reasons-row">
        {[["What to grow, and when", "Compares ten years of weather at your field with what each crop needs, and shows every reason."],
          ["From seeding to selling", "Expected dates for each growth stage, updated once you add your real seeding date, then official prices to judge an offer."],
          ["Know your land", "Past crops, soil, wells and drought for the field you click on the map."],
          ["Checkable, and private", "Each value shows its source and date. You decide whether the sales team sees your records."]].map(([t, d]) => <article key={t} className="card tilt"><h3>{t}</h3><p>{d}</p></article>)}
      </section>
    </>
  );
}
