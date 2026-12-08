// Petits graphiques SVG sans dépendance (CSP stricte, aucun script tiers).
import { nombre } from "../lib/format";

export function Donut({ data, total, libelle, size = 168 }: {
  data: { label: string; value: number; color: string }[]; total?: number; libelle: string; size?: number;
}) {
  const somme = data.reduce((s, d) => s + d.value, 0) || 1;
  const r = 15.915, c = 2 * Math.PI * r; // circonférence 100
  let offset = 25;
  return (
    <svg viewBox="0 0 42 42" width={size} height={size} className="shrink-0" style={{ minWidth: size }} role="img" aria-label={`${libelle} : ${data.map((d) => `${d.label} ${d.value}`).join(", ")}`}>
      <circle cx="21" cy="21" r={r} fill="none" stroke="var(--surface-3)" strokeWidth="5" />
      {data.filter((d) => d.value > 0).map((d) => {
        const part = (d.value / somme) * c;
        const el = <circle key={d.label} cx="21" cy="21" r={r} fill="none" stroke={d.color} strokeWidth="5"
          strokeDasharray={`${Math.max(part - 0.6, 0.1)} ${c - Math.max(part - 0.6, 0.1)}`} strokeDashoffset={offset} />;
        offset -= part;
        return el;
      })}
      <text x="21" y="20.5" textAnchor="middle" className="fill-ink" style={{ fontSize: 7, fontWeight: 700 }}>{total ?? somme}</text>
      <text x="21" y="26.5" textAnchor="middle" className="fill-muted" style={{ fontSize: 2.8 }}>{libelle}</text>
    </svg>
  );
}

// Couleur d'un écart avancement − délai écoulé (points) : descriptif, sans qualification juridique.
export const couleurEcart = (ecart: number | null) =>
  ecart === null ? "var(--line-strong)" : ecart >= -5 ? "#008D36" : ecart >= -20 ? "#CE651B" : "#E94E1B";

export function BarreAvancement({ avancement, temps, ecart }: { avancement: number | null; temps: number | null; ecart: number | null }) {
  const a = Math.max(0, Math.min(100, avancement ?? 0));
  const t = temps === null ? null : Math.max(0, Math.min(100, temps));
  return (
    <div className="relative h-2.5 w-full rounded-full bg-surface-3" aria-hidden>
      <div className="h-full rounded-full transition-[width] duration-700" style={{ width: `${a}%`, background: couleurEcart(ecart) }} />
      {t !== null && <div className="absolute -top-1 h-4.5 w-0.5 rounded bg-ink/70" style={{ left: `calc(${t}% - 1px)` }} title="Délai écoulé" />}
    </div>
  );
}

// Courbe d'avancement déclaré + trajectoire linéaire de référence (ordre de service → échéance D07).
export function CourbeAvancement({ serie, debut, echeance }: { serie: { date: string; pct: string }[]; debut?: string | null; echeance?: string | null }) {
  if (!serie.length) return <p className="text-sm text-muted">Aucun relevé d'avancement enregistré.</p>;
  const W = 560, H = 220, P = { l: 36, r: 12, t: 12, b: 28 };
  const t = (s: string) => new Date(`${s}T00:00:00`).getTime();
  const x0 = debut ? t(debut) : t(serie[0].date);
  const xs = serie.map((p) => t(p.date));
  const x1 = Math.max(echeance ? t(echeance) : 0, ...xs, Date.now());
  const X = (v: number) => P.l + ((v - x0) / Math.max(x1 - x0, 1)) * (W - P.l - P.r);
  const Y = (v: number) => H - P.b - (v / 100) * (H - P.t - P.b);
  const pts = serie.map((p) => `${X(t(p.date)).toFixed(1)},${Y(Number(p.pct)).toFixed(1)}`).join(" ");
  const aujourdhui = X(Date.now());
  const mois = (v: number) => new Date(v).toLocaleDateString("fr-FR", { month: "short", year: "2-digit" });
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
      aria-label={`Avancement déclaré : ${serie.map((p) => `${p.date} ${nombre(p.pct)} %`).join(", ")}`}>
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line x1={P.l} x2={W - P.r} y1={Y(v)} y2={Y(v)} stroke="var(--line)" strokeDasharray={v ? "3 4" : undefined} />
          <text x={P.l - 6} y={Y(v) + 3.5} textAnchor="end" className="fill-muted" style={{ fontSize: 10 }}>{v} %</text>
        </g>
      ))}
      {debut && echeance && <line x1={X(t(debut))} y1={Y(0)} x2={X(t(echeance))} y2={Y(100)} stroke="var(--line-strong)" strokeDasharray="5 5" />}
      {echeance && <g>
        <line x1={X(t(echeance))} x2={X(t(echeance))} y1={P.t} y2={H - P.b} stroke="#E94E1B" strokeOpacity=".5" />
        <text x={X(t(echeance)) - 4} y={P.t + 10} textAnchor="end" style={{ fontSize: 10, fill: "#E94E1B" }}>Échéance</text>
      </g>}
      <line x1={aujourdhui} x2={aujourdhui} y1={P.t} y2={H - P.b} stroke="var(--accent)" strokeOpacity=".35" />
      <polyline points={`${X(xs[0])},${Y(0)} ${pts} ${X(xs[xs.length - 1])},${Y(0)}`} fill="var(--accent-soft)" stroke="none" />
      <polyline points={pts} fill="none" stroke="var(--accent)" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      {serie.map((p) => <circle key={p.date} cx={X(t(p.date))} cy={Y(Number(p.pct))} r="4" fill="var(--surface)" stroke="var(--accent)" strokeWidth="2" />)}
      <text x={P.l} y={H - 8} className="fill-muted" style={{ fontSize: 10 }}>{mois(x0)}</text>
      <text x={W - P.r} y={H - 8} textAnchor="end" className="fill-muted" style={{ fontSize: 10 }}>{mois(x1)}</text>
    </svg>
  );
}
