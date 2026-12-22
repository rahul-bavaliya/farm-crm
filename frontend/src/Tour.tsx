import { useEffect, useLayoutEffect, useRef, useState } from "react";

const STEPS: [string | null, string, string][] = [
  [null, "Welcome to your farm portal", "This takes one minute. We will show where to find your land, what to grow, and who can see your records."],
  ["/map", "1. Find your field", "Open the map and click your field or quarter section. Save it as your farm. Nothing is shared when you do."],
  ["/", "2. See your farm at a glance", "Each saved farm shows its area, its crops and what comes next. Open it for soil, weather, water and drought."],
  ["/", "3. Decide what to grow", "In a farm, open “What to grow”. It compares ten years of your weather with what each crop needs, and tells you why a crop fits or not."],
  ["/", "4. Follow the crop to the sale", "“Crop life” shows the expected date of each stage. Add your real seeding date for better dates, then record what you sold and for how much."],
  ["/tasks", "5. Keep your work together", "Tasks, notes and contacts are private to you."],
  ["/trust", "6. Check us", "See where every number comes from, who can see your records, and download your data at any time."],
];
export const TOUR_KEY = "tour-done";

/** A short walk through the menu. It opens by itself once for a new farmer. */
export default function Tour({ close }: { close: () => void }) {
  const [i, setI] = useState(0);
  const [spot, setSpot] = useState<DOMRect | null>(null);
  const box = useRef<HTMLDialogElement>(null);
  const [target, title, text] = STEPS[i];
  useEffect(() => { box.current?.showModal(); }, []);
  useLayoutEffect(() => {
    const find = () => {
      const el = target && document.querySelector<HTMLElement>(`nav a[href="#${target}"]`);
      if (el) el.scrollIntoView({ block: "nearest", inline: "center" });
      setSpot(el ? el.getBoundingClientRect() : null);
    };
    find();
    addEventListener("resize", find);
    return () => removeEventListener("resize", find);
  }, [target]);
  const last = i === STEPS.length - 1;
  return (
    <dialog ref={box} className="tour" onClose={close} aria-labelledby="tour-title">
      {spot && <div className="spot" style={{ left: spot.left - 4, top: spot.top - 4, width: spot.width + 8, height: spot.height + 8 }} />}
      <div className="tourcard">
        <h2 id="tour-title">{title}</h2><p>{text}</p>
        <div className="dots" aria-label={`Step ${i + 1} of ${STEPS.length}`}>{STEPS.map((_, n) => <i key={n} className={n === i ? "on" : ""} />)}</div>
        <div className="row"><button className="link" onClick={() => box.current?.close()}>{last ? "" : "Skip"}</button><span style={{ flex: 1 }} />
          {i > 0 && <button onClick={() => setI(i - 1)}>Back</button>}<button className="primary" autoFocus onClick={() => (last ? box.current?.close() : setI(i + 1))}>{last ? "Start" : "Next"}</button></div>
      </div>
    </dialog>
  );
}
