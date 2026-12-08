import * as F from "../lib/format";

/** Présentation lisible d'une demande d'action (validation humaine) : jamais de données brutes à l'écran. */

const COMPTES: Record<string, string> = {
  agent_marches: "Service des marchés", acheteur: "Service des marchés (chef de service)", tech_amenagement: "Direction technique",
  financier: "Direction financière", dg: "Direction générale", membre_commission: "Commission des marchés",
};
export const personne = (id?: string | null) => (id ? COMPTES[id] ?? id.replace(/_/g, " ") : "—");

type Ligne = [string, string];
type Apercu = Record<string, unknown>;

export function decrire(outil: string, apercu: unknown): { titre: string; effet: string; lignes: Ligne[]; marche?: string } {
  const a = (apercu && typeof apercu === "object" ? apercu : {}) as Apercu;
  const t = (k: string) => (a[k] === null || a[k] === undefined || a[k] === "" ? "" : String(a[k]));
  const L = (xs: Ligne[]) => xs.filter(([, v]) => v && v !== "—");
  const marche = t("marche_id") || t("market_id") || undefined;
  switch (outil) {
    case "record_physical_progress":
      return { marche, titre: `Nouveau relevé d'avancement : ${t("avancement_pct")} %`,
        effet: "Le relevé sera ajouté à l'historique du chantier et la courbe sera mise à jour.",
        lignes: L([["Date du relevé", F.date(t("date_releve"))], ["Source", t("source_information")], ["Auteur", t("author_information")],
          ["Justificatif", t("reference_document_nom") || "aucun (déclaré, non vérifié)"]]) };
    case "track_payments":
      return { marche, titre: `${t("decompte")} : ${(F.ETAPES_PAIEMENT[t("etape")] ?? t("etape")).toLowerCase()}`,
        effet: "L'étape sera enregistrée dans le suivi du paiement. L'agent ne paie rien.",
        lignes: L([["Date", F.date(t("date_etape"))], ["Montant", F.montant(a.montant)], ["Pièce", t("piece")]]) };
    case "apply_suspension":
      return { marche, titre: `${t("type") === "prorogation" ? "Prolongation" : "Suspension"} du délai ${t("code_delai")}`,
        effet: "L'échéance du délai sera recalculée.",
        lignes: L([["Jours", t("jours")], ["Du", F.date(t("date_debut"))], ["Au", F.date(t("date_fin"))], ["Pièce", t("piece")]]) };
    case "update_market":
      return { marche, titre: "Modification de la fiche du marché", effet: "Les champs indiqués seront modifiés.", lignes: L([["Pièce", t("piece")]]) };
    case "log_event":
      return { marche, titre: `Événement : ${t("type").replace(/_/g, " ")}`, effet: "L'événement sera ajouté à l'historique du marché.",
        lignes: L([["Date", F.date(t("date_evenement"))], ["Pièce", t("piece")]]) };
    case "record_decision":
      return { marche, titre: "Enregistrer une décision humaine", effet: "La décision prise par la personne habilitée sera enregistrée avec sa preuve.",
        lignes: L([["Décision", t("decision") || t("type")], ["Pièce", t("piece") || t("preuve")]]) };
    case "import_file":
      return { marche, titre: `Import d'un fichier${t("nom") || t("nom_fichier") ? ` : ${t("nom") || t("nom_fichier")}` : ""}`,
        effet: "Le fichier sera importé puis contrôlé.", lignes: [] };
    case "confirm_completeness":
      return { marche, titre: "Confirmer qu'un dossier est complet", effet: "Le constat de complétude sera enregistré.", lignes: [] };
    default:
      return { marche, titre: outil.replace(/_/g, " "), effet: "", lignes: [] };
  }
}

/** Détails lisibles d'une demande : lignes clés, effet de l'approbation, informations manquantes. */
export function ResumeDemande({ outil, apercu, effet = true }: { outil: string; apercu: unknown; effet?: boolean }) {
  const d = decrire(outil, apercu);
  const a = (apercu && typeof apercu === "object" ? apercu : {}) as Apercu;
  const manquantes = Array.isArray(a.informations_manquantes) ? (a.informations_manquantes as string[]) : [];
  return (
    <>
      {!!d.lignes.length && <dl className="mt-3 grid gap-x-6 gap-y-1.5 rounded-lg bg-surface-2 p-3 text-sm sm:grid-cols-2">
        {d.lignes.map(([k, v]) => <div key={k}><dt className="inline text-muted">{k} : </dt><dd className="inline font-medium">{v}</dd></div>)}
      </dl>}
      {effet && d.effet && <p className="mt-2 text-sm"><span className="font-medium">Si vous approuvez :</span> {d.effet}</p>}
      {effet && manquantes.map((m) => <p key={m} className="mt-1 text-sm text-warn">⚠ {m}</p>)}
    </>
  );
}
