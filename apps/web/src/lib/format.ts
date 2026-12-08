// Libellés et formats d'affichage (aucun calcul métier : les valeurs viennent du serveur).
export const PHASES: Record<string, { label: string; couleur: string }> = {
  programmation: { label: "Programmation", couleur: "#A4B3B9" },
  preparation: { label: "Préparation", couleur: "#04B4E3" },
  publication: { label: "Publication", couleur: "#2C89AA" },
  ouverture: { label: "Ouverture des plis", couleur: "#17598B" },
  evaluation: { label: "Évaluation des offres", couleur: "#CE651B" },
  execution: { label: "Exécution", couleur: "#0A6FA9" },
  reglement_definitif: { label: "Règlement définitif", couleur: "#008D36" },
};
export const phase = (p?: string | null) => PHASES[p ?? ""] ?? { label: p ? p.replace(/_/g, " ") : "—", couleur: "#A4B3B9" };

export const ROLES: Record<string, string> = {
  service_marches: "Service des marchés", acheteur_public: "Service des marchés", direction_technique: "Direction technique",
  direction_financiere: "Direction financière", direction_generale: "Direction générale", membre_commission: "Commission des marchés",
  secretariat_permanent: "Commission des marchés", admin_juridique: "Service des marchés",
};
export const role = (r?: string | null) => (r && ROLES[r.trim()]) || (r ?? "");

const NATURES: Record<string, string> = { travaux: "Travaux", etudes: "Études", fournitures_biens: "Fournitures", services: "Services" };
export const nature = (n?: string | null) => (n && NATURES[n]) || n || "—";
const PROCEDURES: Record<string, string> = { appel_offres_ouvert: "Appel d'offres ouvert", simplifiee: "Procédure simplifiée" };
export const procedure = (p?: string | null) => (p ? PROCEDURES[p] || p.replace(/_/g, " ") : "À décider");
export const direction = (d?: string | null) => {
  if (!d) return "—";
  const s = d.replace(/^DIR-/, "").replace(/-FICTIF$/, "").replace(/-/g, " ").toLowerCase();
  const map: Record<string, string> = { amenagement: "Aménagement", informatique: "Informatique", finances: "Finances" };
  return map[s] ?? s.charAt(0).toUpperCase() + s.slice(1);
};
// Objet lisible : le préfixe technique « FICTIF - » des marchés de test n'est pas affiché.
export const objet = (o?: string | null) => (o ?? "").replace(/^FICTIF\s*-\s*/i, "");

const nf0 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
export const nombre = (v: unknown, dec = 1) => {
  const n = Number(v);
  return v === null || v === undefined || v === "" || !Number.isFinite(n) ? "—" : (dec === 0 ? nf0 : nf1).format(n);
};
export const montant = (v: unknown) => (Number.isFinite(Number(v)) && v !== null && v !== "" ? `${nf0.format(Number(v))} DT` : "—");
export const montantCourt = (v: unknown) => {
  const n = Number(v);
  if (!Number.isFinite(n)) return "—";
  if (Math.abs(n) >= 1e6) return `${nf1.format(n / 1e6)} M DT`;
  if (Math.abs(n) >= 1e3) return `${nf0.format(n / 1e3)} k DT`;
  return `${nf0.format(n)} DT`;
};
export const date = (iso?: string | null) => {
  if (!iso) return "—";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" });
};
export const ETAPES_PAIEMENT: Record<string, string> = {
  terme_ou_demande: "Demande", livraison: "Livraison", constatation: "Constaté", motifs_notifies: "Motifs notifiés",
  regularisation: "Régularisé", mandatement: "Mandaté", ordre_paiement_recu: "Ordre de paiement reçu", paiement: "Payé",
};
