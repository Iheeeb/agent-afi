// Appels à l'API FastAPI (même origine, cookie de session HttpOnly). Délai maximal : 90 s.
export class ApiError extends Error { constructor(msg: string, public status = 0) { super(msg); } }
let onUnauthorized: () => void = () => {};
export const setOnUnauthorized = (f: () => void) => { onUnauthorized = f; };

export async function api<T = any>(url: string, body?: unknown, method = "POST"): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 90000);
  const isForm = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(url, body === undefined ? { signal: ctl.signal } : {
      method, signal: ctl.signal,
      headers: isForm || body === null ? {} : { "Content-Type": "application/json" },
      body: body === null ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch (e) {
    throw new ApiError((e as Error).name === "AbortError" ? "Délai dépassé : le serveur n'a pas répondu en 90 s." : "Serveur injoignable.");
  } finally { clearTimeout(timer); }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && url !== "/api/login") onUnauthorized();
  if (!res.ok) throw new ApiError(typeof data.detail === "string" ? data.detail : `Erreur HTTP ${res.status}`, res.status);
  return data as T;
}

export type Me = { id: string; roles: string[] };
export type User = { id: string; libelle: string; roles: string[] };
export type Conv = { id: string; titre: string; maj: string; messages: Msg[] | null };
export type Source = { texte: string; article: string; version: string; lien: string; page?: string | number | null };
export type Validation = { validation_id: string; outil: string; message?: string; apercu: unknown; demande_par?: string;
  roles_validateurs?: string[]; statut?: string; peut_valider?: boolean; created_at?: string; decide_par?: string;
  decided_at?: string; motif?: string };
export type ValidationResult = {
  validation_id: string; outil: string; statut: string; message?: string; resultat?: unknown;
  controle?: { statut?: string; message?: string; donnees?: unknown };
};
export type ValidationInboxItem = Omit<Validation, "message"> & { demande_par: string; statut: string; peut_valider: boolean };
export type ProgressEvolutionPoint = {
  record_id: number; date_releve: string; avancement_pct: number | string; source_information: string;
  author_information?: string | null; created_at: string; verification_status: string; verification_label: string;
  calcul_technique_possible?: boolean; fiabilite_source?: "fictive" | "non_verifiee" | null;
  temps_ecoule_pct?: number | string | null; ecart_avancement_temps_pct_points?: number | string | null;
  d07_echeance?: string | null; d07_source?: string | null; hypotheses_d07: string[]; ajustements_d07: string[];
  motif_comparaison_indisponible?: string | null;
};
export type ProgressChange = {
  record_precedent_id: number; record_suivant_id: number; date_precedente: string; date_suivante: string;
  variation_pct_points: number | string; jours_sans_nouveau_releve: number;
};
export type ProgressEvolution = {
  points: ProgressEvolutionPoint[]; changements: ProgressChange[]; variation_globale_pct_points?: number | string | null;
  convention: string; limites: string[];
};
export type Reponse = {
  reponse?: string; etiquette?: string; agent?: string; langue?: string; duree_ms?: number; chemin?: string; modele?: string;
  suivi_physique?: ProgressEvolution | null;
  hors_sujet?: boolean; sources?: Source[]; calculs?: any[]; elements?: { texte: string; etiquette: string; sources?: Source[] }[];
  informations_manquantes?: string[]; avertissements?: string[]; validations?: Validation[];
  refus_n3?: { libelle: string; preparation_proposee: string } | null; outils?: { outil: string; agent: string; statut: string; audit_id?: number }[];
  erreur?: string; question?: string;
};
export type Msg = { role: "user"; contenu: string } | { role: "assistant"; data: Reponse };

// ---------------------------------------------------------------- tableaux de bord (GET /api/tableau, /api/marches/:id)
export type Carte = { code: string; libelle: string; valeur: any; unite: string; formule?: string; question: string };
export type MarcheResume = {
  id: string; objet: string; nature?: string | null; phase?: string | null; direction?: string | null; procedure?: string | null;
  montant_ttc: string; montant_contractuel: boolean; titulaire?: string | null; date_limite_offres?: string | null; date_ordre_service?: string | null;
};
export type Avancement = MarcheResume & {
  avancement_pct: string | null; date_releve: string | null; temps_ecoule_pct: string | null; ecart_pct_points: string | null;
  echeance: string | null; comparaison_indisponible: string | null; serie: { date: string; pct: string }[];
};
export type Alerte = { niveau: string; marche_id: string; code: string; intitule: string; echeance: string; jours_restants: number;
  responsable_role?: string; information_dg?: boolean };
export type Decision = { type: string; id: string | number; objet: string; marche_id?: string | null; qui_decide?: string; depuis?: string | null;
  pour: "action" | "information" };
export type Paiement = { marche_id: string; decompte: string; etape: string; date: string; montant: string | null;
  jours_constatation_mandatement: number | null; en_attente_depuis: number | null };
export type Tableau = {
  role: string | null; profil: { titre: string; sous_titre: string; blocs: string[] }; date_calcul?: string; cartes: Carte[];
  donnees: { marches?: MarcheResume[]; indicateurs?: any[]; alertes?: Alerte[]; alertes_compte?: Record<string, number>;
    decisions?: Decision[]; avancement?: Avancement[]; paiements?: Paiement[] };
};
export type FicheMarche = {
  marche: MarcheResume & { contrat: Record<string, any> }; avancement: Avancement | null; alertes: Alerte[];
  contractualisation: { etapes?: { etape: string; libelle: string; faite: boolean; date?: string | null; piece?: string | null }[] } | null;
  controle: { etat?: string; reserves_ouvertes?: number } | null; paiements: Paiement[];
};
