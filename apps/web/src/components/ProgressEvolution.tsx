import { type ProgressEvolution as ProgressEvolutionData, type ProgressEvolutionPoint } from "../api";

const number = (value: number | string | null | undefined, digits = 1) => {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat("fr-FR", { maximumFractionDigits: digits }).format(Number(value));
};

const dateLabel = (value: string) => new Date(`${value}T00:00:00Z`).toLocaleDateString("fr-FR", {
  timeZone: "UTC", day: "2-digit", month: "short", year: "numeric",
});

const isVerified = (point: ProgressEvolutionPoint) =>
  (point.verification_status === "verifie" || point.verification_status === "verified")
  && point.verification_label === "Vérifié";

const markerColor = (point: ProgressEvolutionPoint) => {
  if (point.verification_status === "declare_non_verifie"
    && point.verification_label === "Déclaré / non vérifié") return "#c27a12";
  if (isVerified(point)) return "#16845b";
  return "#64748b";
};

export function ProgressEvolution({ data }: { data: ProgressEvolutionData }) {
  const points = data.points || [];
  const chart = { width: 640, height: 260, left: 52, right: 620, top: 18, bottom: 214 };
  const dates = points.map((point) => Date.parse(`${point.date_releve}T00:00:00Z`));
  const minDate = Math.min(...dates);
  const maxDate = Math.max(...dates);
  const x = (index: number) => {
    if (points.length === 1 || minDate === maxDate) return (chart.left + chart.right) / 2;
    return chart.left + ((dates[index] - minDate) / (maxDate - minDate)) * (chart.right - chart.left);
  };
  const y = (value: number | string) => chart.bottom - (Number(value) / 100) * (chart.bottom - chart.top);
  const line = points.map((point, index) => `${x(index)},${y(point.avancement_pct)}`).join(" ");
  const verified = points.some(isVerified);
  const declared = points.some((point) => point.verification_status === "declare_non_verifie"
    && point.verification_label === "Déclaré / non vérifié");
  const unknown = points.some((point) => !isVerified(point)
    && !(point.verification_status === "declare_non_verifie"
      && point.verification_label === "Déclaré / non vérifié"));

  return (
    <section aria-labelledby="physical-evolution-title" className="mt-4 rounded-xl border border-line bg-surface-2 p-3 sm:p-4">
      <h3 id="physical-evolution-title" className="font-semibold">Évolution des relevés physiques</h3>
      {points.length ? (
        <>
          <p className="mt-1 text-sm text-muted">
            {data.variation_globale_pct_points == null
              ? "Une seule observation courante : la variation globale nécessite au moins deux dates."
              : `Variation globale : ${number(data.variation_globale_pct_points, 2)} points de pourcentage.`}
            {" "}Les relevés corrigés restent visibles dans l’historique, mais sont exclus de cette série.
          </p>
          <div dir="ltr" className="mt-3 overflow-x-auto">
            <svg viewBox={`0 0 ${chart.width} ${chart.height}`} role="img"
              aria-label="Graphique chronologique de l'avancement physique déclaré"
              className="h-auto min-w-[420px] w-full">
              {[0, 25, 50, 75, 100].map((value) => (
                <g key={value}>
                  <line x1={chart.left} x2={chart.right} y1={y(value)} y2={y(value)} stroke="currentColor"
                    className="text-line" strokeDasharray={value === 0 ? undefined : "3 4"} />
                  <text x={chart.left - 8} y={y(value) + 4} textAnchor="end" fontSize="11" fill="currentColor"
                    className="text-muted">{value} %</text>
                </g>
              ))}
              {points.length > 1 && <polyline points={line} fill="none" stroke="#286b82" strokeWidth="2.5" />}
              {points.map((point, index) => (
                <circle key={point.record_id} cx={x(index)} cy={y(point.avancement_pct)} r="5"
                  fill={markerColor(point)} stroke="white" strokeWidth="2">
                  <title>{`Relevé #${point.record_id} — ${dateLabel(point.date_releve)} — ${number(point.avancement_pct)} % — ${point.verification_label} — ${point.source_information} — ${point.author_information || "Auteur non renseigné"}`}</title>
                </circle>
              ))}
              {points.length > 0 && [0, Math.floor((points.length - 1) / 2), points.length - 1]
                .filter((index, position, all) => all.indexOf(index) === position)
                .map((index) => (
                  <text key={`${points[index].record_id}-date`} x={x(index)} y={chart.bottom + 24}
                    textAnchor={index === 0 ? "start" : index === points.length - 1 ? "end" : "middle"}
                    fontSize="11" fill="currentColor" className="text-muted">
                    {dateLabel(points[index].date_releve)}
                  </text>
                ))}
            </svg>
          </div>
          <ul aria-label="Légende des statuts" className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
            {declared && <li className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#c27a12]" />Déclaré / non vérifié</li>}
            {verified && <li className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-[#16845b]" />Vérifié</li>}
            {unknown && <li className="flex items-center gap-1.5"><span className="size-2.5 rounded-full bg-slate-500" />Statut à confirmer</li>}
          </ul>
          {!verified && <p className="mt-1 text-xs text-muted">Aucun relevé vérifié n’est actuellement disponible dans cette série.</p>}

          {!!data.changements.length && (
            <div className="mt-4">
              <h4 className="text-sm font-semibold">Variations entre relevés successifs</h4>
              <div className="mt-2 overflow-x-auto rounded-lg border border-line">
                <table dir="auto" className="w-full text-start text-sm">
                  <thead className="bg-surface"><tr>
                    <th scope="col" className="px-3 py-2">Période</th>
                    <th scope="col" className="px-3 py-2">Variation</th>
                    <th scope="col" className="px-3 py-2">Intervalle sans relevé intermédiaire</th>
                  </tr></thead>
                  <tbody>{data.changements.map((change) => (
                    <tr key={`${change.record_precedent_id}-${change.record_suivant_id}`} className="border-t border-line">
                      <td dir="auto" className="px-3 py-2"><bdi dir="ltr">{dateLabel(change.date_precedente)} → {dateLabel(change.date_suivante)}</bdi></td>
                      <td dir="auto" className="px-3 py-2"><bdi dir="ltr">{number(change.variation_pct_points, 2)}</bdi> points</td>
                      <td dir="auto" className="px-3 py-2"><bdi dir="ltr">{change.jours_sans_nouveau_releve}</bdi> jour(s) calendaire(s)</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
              <p className="mt-1 text-xs text-muted">Les intervalles sont descriptifs ; aucune cadence de relevé attendue ni aucun seuil ne sont supposés.</p>
            </div>
          )}

          <div className="mt-4">
            <h4 className="text-sm font-semibold">Comparaison descriptive au délai D07</h4>
            <div className="mt-2 space-y-2">
              {points.map((point) => (
                <div key={`${point.record_id}-d07`} className="rounded-lg border border-line bg-surface px-3 py-2 text-sm">
                  <p className="font-medium">Relevé #{point.record_id} du {dateLabel(point.date_releve)}</p>
                  {point.temps_ecoule_pct == null ? (
                    <p className="text-muted">
                      {point.calcul_technique_possible
                        ? "Calcul techniquement possible, mais comparaison non restituée"
                        : "Comparaison non calculée"}
                      {point.fiabilite_source === "non_verifiee" && " ; fiabilité contractuelle non vérifiée"}
                      {point.fiabilite_source === "fictive" && " ; source explicitement fictive"}
                      : {point.motif_comparaison_indisponible || "données insuffisantes"}.
                    </p>
                  ) : (
                    <>
                      <p className="text-muted">
                        Avancement {number(point.avancement_pct)} % ({point.verification_label}) ; temps écoulé {number(point.temps_ecoule_pct)} % ;
                        écart descriptif avancement − temps {number(point.ecart_avancement_temps_pct_points, 2)} points.
                      </p>
                      <p className="text-xs text-muted">Calcul technique descriptif ; source contractuelle non authentifiée par le système.</p>
                      <p className="text-xs text-muted" dir="auto">Échéance D07 : <bdi dir="ltr">{point.d07_echeance || "non disponible"}</bdi> · Source : <bdi dir="auto">{point.d07_source || "non renseignée"}</bdi></p>
                      {!!point.hypotheses_d07.length && <p className="text-xs text-muted">{point.hypotheses_d07.join(" ")}</p>}
                      {!!point.ajustements_d07.length && <p className="text-xs text-muted">{point.ajustements_d07.join(" ")}</p>}
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>
          <p className="mt-3 text-xs text-muted">{data.convention}</p>
          <ul className="mt-1 list-disc ps-5 text-xs text-muted">{data.limites.map((limit) => <li key={limit}>{limit}</li>)}</ul>
        </>
      ) : (
        <p className="mt-2 text-sm text-muted">Aucun relevé courant à représenter pour ce marché.</p>
      )}
    </section>
  );
}
