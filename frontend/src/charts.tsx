import { useState } from "react";

type Bar = { label: string; value: number; faded?: boolean; tip: string };

/** One series of thin bars. The table under each chart holds the same numbers. */
export function Bars({ bars, unit, title }: { bars: Bar[]; unit: string; title: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 720, H = 180, left = 44, bottom = 24, top = 10;
  const raw = Math.max(...bars.map((b) => b.value), 0) || 1;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const max = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((m) => m >= raw)!;
  const slot = (W - left) / bars.length;
  const w = Math.min(24, Math.max(2, slot - 2));
  const y = (v: number) => top + (H - top - bottom) * (1 - v / max);
  const every = Math.ceil(bars.length / 10);
  const tip = hover === null ? null : bars[hover];
  return (
    <figure className="chart">
      <figcaption>{title} ({unit}) <span className="tip" aria-live="polite">{tip?.tip}</span></figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${title}. The table below has every value.`} onMouseLeave={() => setHover(null)}>
        {[0, max / 2, max].map((t) => (
          <g key={t}><line x1={left} x2={W} y1={y(t)} y2={y(t)} className="grid" />
            <text x={left - 6} y={y(t) + 4} textAnchor="end">{t.toLocaleString()}</text></g>
        ))}
        {bars.map((b, i) => {
          const x = left + slot * i + (slot - w) / 2, h = y(0) - y(b.value), r = Math.min(4, w / 2, h);
          return (
            <g key={i} onMouseEnter={() => setHover(i)}>
              <rect x={left + slot * i} y={0} width={slot} height={H} fill="transparent" />
              {h > 0 && <path className={"bar" + (b.faded ? " faded" : "") + (hover === i ? " on" : "")}
                d={`M${x},${y(0)} v${-(h - r)} q0,${-r} ${r},${-r} h${w - 2 * r} q${r},0 ${r},${r} v${h - r} z`} />}
              {i % every === 0 && <text x={left + slot * (i + .5)} y={H - 6} textAnchor="middle">{b.label}</text>}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}
