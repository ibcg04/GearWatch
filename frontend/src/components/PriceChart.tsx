import type { ProductHistory } from "../api";

// D7: gráfico escalonado en SVG propio, una serie por oferta de la moneda base.
const W = 640;
const H = 240;
const PAD = { top: 16, right: 16, bottom: 28, left: 64 };
// v1.1: conchevino primero; el resto contrasta con él y entre sí.
const COLORS = ["#6b1e3a", "#b5832f", "#2f6f8f", "#4f7a3a", "#7a5aa0"];

export interface Scale {
  x: (t: number) => number;
  y: (p: number) => number;
  minT: number;
  maxT: number;
  minP: number;
  maxP: number;
}

/** Escalas lineales; un rango degenerado se ensancha para no dividir por cero. */
export function makeScale(times: number[], prices: number[], now: number): Scale {
  const minT = Math.min(...times);
  const maxT = Math.max(now, ...times);
  let minP = Math.min(...prices);
  let maxP = Math.max(...prices);
  if (minP === maxP) {
    minP -= 1;
    maxP += 1;
  }
  const spanT = maxT - minT || 1;
  return {
    minT,
    maxT,
    minP,
    maxP,
    x: (t) => PAD.left + ((t - minT) / spanT) * (W - PAD.left - PAD.right),
    y: (p) => PAD.top + (1 - (p - minP) / (maxP - minP)) * (H - PAD.top - PAD.bottom),
  };
}

/** Camino escalonado: el precio se mantiene hasta el siguiente punto y hasta `endT`. */
export function stepPath(points: { t: number; p: number }[], s: Scale, endT: number): string {
  if (points.length === 0) return "";
  let d = `M${s.x(points[0].t).toFixed(1)},${s.y(points[0].p).toFixed(1)}`;
  for (let i = 1; i < points.length; i++) {
    d += ` H${s.x(points[i].t).toFixed(1)} V${s.y(points[i].p).toFixed(1)}`;
  }
  return d + ` H${s.x(endT).toFixed(1)}`;
}

const fmtDate = (t: number) =>
  new Date(t).toLocaleDateString("es-EC", { day: "2-digit", month: "short" });

export default function PriceChart({ history, now = Date.now() }: { history: ProductHistory; now?: number }) {
  const series = history.series
    .map((s) => ({
      ...s,
      pts: s.points.map((p) => ({ t: Date.parse(p.observed_at), p: Number(p.price) })),
    }))
    .filter((s) => s.pts.length > 0);
  if (series.length === 0 || !history.currency) {
    return <p className="notice">Aún no hay historial de precios.</p>;
  }
  const all = series.flatMap((s) => s.pts);
  const scale = makeScale(
    all.map((p) => p.t),
    all.map((p) => p.p),
    now,
  );
  const summary = series
    .map((s) => {
      const prices = s.pts.map((p) => p.p);
      return `${s.store.name}: ${s.pts.length} puntos, mínimo ${Math.min(...prices).toFixed(2)}, máximo ${Math.max(...prices).toFixed(2)}`;
    })
    .join("; ");

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Historial de precios en ${history.currency}. ${summary}`}>
        {[scale.minP, (scale.minP + scale.maxP) / 2, scale.maxP].map((p) => (
          <g key={p}>
            <line x1={PAD.left} x2={W - PAD.right} y1={scale.y(p)} y2={scale.y(p)} className="grid-line" />
            <text x={PAD.left - 8} y={scale.y(p) + 4} textAnchor="end" className="axis">
              {p.toFixed(2)}
            </text>
          </g>
        ))}
        <text x={PAD.left} y={H - 8} className="axis">
          {fmtDate(scale.minT)}
        </text>
        <text x={W - PAD.right} y={H - 8} textAnchor="end" className="axis">
          {fmtDate(scale.maxT)}
        </text>
        {series.map((s, i) => (
          <path
            key={s.offer_id}
            d={stepPath(s.pts, scale, scale.maxT)}
            fill="none"
            stroke={COLORS[i % COLORS.length]}
            strokeWidth={2}
            data-testid="series"
          />
        ))}
      </svg>
      <figcaption>
        {series.map((s, i) => (
          <span key={s.offer_id} className="legend">
            <span className="swatch" style={{ background: COLORS[i % COLORS.length] }} />
            {s.store.name}
          </span>
        ))}
        <span className="muted small">Precios en {history.currency}</span>
      </figcaption>
    </figure>
  );
}
