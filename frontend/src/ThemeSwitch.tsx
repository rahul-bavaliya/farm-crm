import { type Mode, setMode, useMode } from "./theme";

const OPTIONS: [Mode, string, string][] = [
  ["light", "Light", "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M19 5l-1.4 1.4M6.4 17.6L5 19"],
  ["dark", "Dark", "M20 14.5A8.5 8.5 0 119.5 4a7 7 0 0010.5 10.5z"],
  ["system", "Same as this device", "M3 5h18v11H3zM9 20h6M12 16v4"],
];

export default function ThemeSwitch() {
  const mode = useMode();
  return (
    <div className="theme" role="group" aria-label="Colour theme">
      {OPTIONS.map(([m, label, d]) => <button key={m} aria-pressed={m === mode} aria-label={label} title={label} onClick={() => setMode(m)}><svg viewBox="0 0 24 24" aria-hidden="true"><path d={d} /></svg></button>)}
    </div>
  );
}
