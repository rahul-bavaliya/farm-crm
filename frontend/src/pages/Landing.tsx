import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Link, Route, Routes } from "react-router";
import { api, type Session } from "../api";
import type { Moment, Phase } from "../Field3D";
import { useDark } from "../theme";
import ThemeSwitch from "../ThemeSwitch";
import { Field, Form } from "../ui";
import Credits from "./Credits";
import Trust from "./Trust";

const Field3D = lazy(() => import("../Field3D"));

export default function Landing({ session, done }: { session: Session; done: () => void }) {
  return (
    <div className="landing">
      <div className="top"><Link className="logo" to="/">Farm CRM</Link><Link to="/trust">Data and trust</Link><ThemeSwitch /></div>
      <Routes>
        <Route path="/trust" element={<main><Trust /></main>} />
        <Route path="/credits" element={<main><Credits /></main>} />
        <Route path="*" element={<><Hero session={session} done={done} /><Story /></>} />
      </Routes>
      <footer className="foot"><span>Farm CRM for the US and Canada</span><Link to="/trust">Data and trust</Link><Link to="/credits">Photo, video and sound credits</Link></footer>
    </div>
  );
}

const PATHS = { pause: "M8 5v14M16 5v14", play: "M7 5l12 7-12 7z", sound: "M4 9v6h4l5 4V5L8 9zM16.5 9a4 4 0 010 6M19 6.5a8 8 0 010 11", quiet: "M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5" };
const Glyph = ({ name }: { name: keyof typeof PATHS }) => <svg viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name]} /></svg>;

/** The harvest film is silent and stands still for people who ask for less motion. Birdsong plays only when asked for. */
function Film() {
  const film = useRef<HTMLVideoElement>(null), birds = useRef<HTMLAudioElement>(null);
  const [moving, setMoving] = useState(false), [singing, setSinging] = useState(false);
  useEffect(() => { if (!matchMedia("(prefers-reduced-motion: reduce)").matches) film.current?.play().catch(() => {}); }, []);
  const flip = (el: HTMLMediaElement | null) => void (el?.paused ? el.play().catch(() => {}) : el?.pause());
  return (
    <>
      <video ref={film} className="film" poster="/media/film.jpg" muted loop playsInline preload="none" aria-hidden="true" tabIndex={-1} onPlay={() => setMoving(true)} onPause={() => setMoving(false)}>
        <source src="/media/film-small.mp4" type="video/mp4" media="(max-width: 700px)" /><source src="/media/film.mp4" type="video/mp4" /></video>
      <audio ref={birds} src="/media/birds.mp3" loop preload="none" onPlay={() => setSinging(true)} onPause={() => setSinging(false)} />
      <div className="playing">
        <button className="round on-photo quiet" onClick={() => flip(film.current)}><Glyph name={moving ? "pause" : "play"} />{moving ? "Pause video" : "Play video"}</button>
        <button className="round on-photo quiet" onClick={() => flip(birds.current)}><Glyph name={singing ? "quiet" : "sound"} />{singing ? "Stop birdsong" : "Hear birdsong"}</button>
      </div>
    </>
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
      <section className="hero">
        <Film />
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
              <p className="note">Your yields, soil tests and crop dates stay private unless you share them with the sales team. The site admin can see your farms and those records, but not your sales, profit plans, notes, contacts or tasks. <Link to="/trust">Read more</Link></p>
              <Form button="Create account" onSubmit={send("/register")}>{account}</Form><button className="link" onClick={() => setFresh(false)}>I already have an account</button></>
              : <><Form button="Sign in" onSubmit={send("/login")}>
                <Field label="Email"><input name="email" type="email" required autoComplete="username" /></Field>
                <Field label="Password"><input name="password" type="password" required autoComplete="current-password" /></Field></Form>
                {who === "customer" && (session.signup_open ? <button className="link" onClick={() => setFresh(true)}>New here? Create a customer account</button> : <p className="note">Ask us for an account.</p>)}
                {who === "team" && <p className="note">Admins create team accounts under People.</p>}</>}
          </>}
        </div>
      </section>
  );
}

const SEASON: [Phase, number, string, string][] = [
  ["seed", 0.02, "Seed", "See when your soil is usually warm enough, and the last date that still beats frost."],
  ["grow", 0.6, "Grow", "Expected dates for each stage, so you can plan scouting and custom work."],
  ["harvest", 1, "Harvest", "Know when the combine and storage are likely to be needed."],
  ["sell", 1, "Sell", "Compare an offer with the official average and your own break-even price."],
];

function Story() {
  const dark = useDark();
  const [at, setAt] = useState<number | null>(null);
  const moment: Moment | undefined = at === null ? undefined : { phase: SEASON[at][0], growth: SEASON[at][1] };
  return (
    <>
      <section className="band">
        <h2>Click a field and see what is known about it</h2>
        <p className="lead">Which crops had enough season there, when to plant, what grew before, and the latest price. Every suggestion shows its reasons.</p>
        <img className="shot" src={`/media/grow-${dark ? "dark" : "light"}.webp`} width={1692} height={1290} loading="lazy" alt="The What to grow page for a Saskatchewan quarter section, listing crops with dates, prices and reasons" />
      </section>

      <section className="band">
        <h2>One season, start to finish</h2>
        <p className="lead">Pick a stage, or watch the whole year go by.</p>
        <div className="season">
          <div className="scene"><Suspense fallback={null}><Field3D moment={moment} /></Suspense></div>
          <ol className="phases">{SEASON.map(([, , t, d], i) => <li key={t}><button aria-pressed={i === at} onClick={() => setAt(i === at ? null : i)}><b>{t}</b><span>{d}</span></button></li>)}</ol>
        </div>
      </section>

      <section className="band">
        <h2>Useful at the moments that cost money</h2>
        <div className="photos">
          {PHOTOS.map(([src, alt, t, d]) => <figure key={src}><img src={`/media/${src}.webp`} alt={alt} loading="lazy" width={960} height={720} /><figcaption><h3>{t}</h3><p>{d}</p></figcaption></figure>)}
        </div>
      </section>

      <section className="band">
        <h2>You can check every number</h2>
        <p className="lead">The data comes from USDA, NASA, Agriculture and Agri-Food Canada, Statistics Canada and state and provincial agencies. Each value shows its source and date, and anything missing says “Not available”. Your records stay private unless you share them.</p>
        <p><Link className="button" to="/trust">See the sources and who sees what</Link></p>
      </section>
    </>
  );
}

const PHOTOS = [
  ["planter", "A tractor pulling a planter through a cover crop in Iowa", "Before you order seed", "See which crops fit your season, and what each one has to earn to cover your costs."],
  ["soil", "Hands holding a clump of soil with an earthworm in it", "Before you fertilize", "Start from the mapped soil, then keep your own soil tests beside it."],
  ["elevator", "Red and white grain elevators beside a railway in Conquest, Saskatchewan", "Before you sell", "Know your break-even price before the buyer calls."],
];
