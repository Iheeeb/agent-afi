"""Sous-agent Exécution : ordres de service, délais, avancement, décomptes, paiements (suivi), pénalités, avenants, réceptions, garanties.

Traitements déterministes déplacés depuis l'orchestrateur (même logique, mêmes outils) + boucle LLM propre
(agents/base.py) limitée aux outils ci-dessous.
"""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from agents.base import SousAgent
from agents.orchestrator import cadre
from agents.orchestrator import cadre_routes as cr
from agents.orchestrator.chat import _PHASES, ChatOut, _dt, _prefix, _src
from core.schemas import A_CONFIRMER, MENTION_PROJET, Element, Etiquette, Source
from tools.execution.tools import ETAPES


class ExecutionAgent(SousAgent):
    nom = "execution"
    mission = ("suivre l'exécution : relevés physiques déclarés, délais contractuels, prorogations et suspensions, avancement, pénalités selon la "
               "formule du marché, décomptes et délais de paiement (art. 101-103), avenants (art. 83-87), garanties "
               "(art. 105-111), règlement définitif (art. 104). Suivi seulement : jamais payer, restituer ni résilier.")
    delegation = ("Confier au sous-agent Exécution : relevés d'avancement physique, avancement et retards, pénalités, décomptes et paiements, avenants, "
                  "garanties, réceptions, règlement définitif, délais d'exécution.")
    outils = ("suivi_contractualisation", "compute_alerts", "escalate_alert", "report_error", "compute_deadline", "list_deadlines", "apply_suspension", "compute_penalties", "track_payments",
              "record_physical_progress", "list_physical_progress",
              "suivi_delais_decomptes", "check_amendment", "check_guarantee", "identify_commission", "get_market",
              "search_markets", "rag_search", "get_article", "draft_report", "generer_fichier", "request_validation",
              "lister_fichiers", "decrire_fichier", "chercher_dans_fichier", "calculer_tableau")

    def saisir_releve_physique(self, session, p, out: ChatOut, msg: str, ctx: dict) -> None:
        out.intention, out.agent, out.etiquette = "enregistrement_avancement_physique", "execution", Etiquette.interne
        fields = {
            key.lower(): value.strip()
            for key, value in re.findall(r"(?:^|[;\n])\s*(date|avancement|source|auteur|document|corrige|motif)\s*:\s*([^;\n]+)", msg, re.I)
        }
        params: dict = {}
        if ctx.get("marche_id"):
            params["marche_id"] = ctx["marche_id"]
        if "date" in fields and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["date"]):
            params["date_releve"] = fields["date"]
        if "avancement" in fields and re.fullmatch(r"\d+(?:[.,]\d+)?\s*%", fields["avancement"]):
            params["avancement_pct"] = fields["avancement"].replace("%", "").strip().replace(",", ".")
        if fields.get("source"):
            params["source_information"] = fields["source"]
        if fields.get("auteur"):
            params["author_information"] = fields["auteur"]
        if fields.get("document") and fields["document"].isdigit():
            params["reference_document_id"] = int(fields["document"])
        if fields.get("corrige") and fields["corrige"].isdigit():
            params["corrects_id"] = int(fields["corrige"])
        if fields.get("motif"):
            params["correction_reason"] = fields["motif"]

        missing = [key for key in ("marche_id", "date_releve", "avancement_pct", "source_information") if key not in params]
        if missing:
            out.informations_manquantes.extend(missing)
            out.reponse = (
                "Aucun relevé n'a été enregistré. Pour demander l'enregistrement, précisez le marché, "
                "la date ISO, l'avancement et la source (ex. date: AAAA-MM-JJ ; avancement: 40% ; source: …). "
                "L'enregistrement reste soumis à validation humaine."
            )
            return

        result = self.call(session, p, out, "record_physical_progress", params)
        if result.statut == "validation_requise":
            out.reponse = "Demande de relevé soumise à validation humaine ; aucun relevé n'a encore été enregistré."
        else:
            out.reponse = result.message

    def saisir_etape_decompte(self, session, p, out: ChatOut, msg: str, ctx: dict) -> None:
        out.intention, out.agent, out.etiquette = "enregistrement_etape_decompte", "execution", Etiquette.interne
        fields = {}
        for key, value in re.findall(
            r"(?:^|[;\n])\s*(d[ée]compte|[ée]tape|date(?:_etape)?|montant|pi[eè]ce)\s*:\s*([^;\n]+)",
            msg,
            re.I,
        ):
            normalized_key = unicodedata.normalize("NFKD", key.lower())
            normalized_key = "".join(c for c in normalized_key if not unicodedata.combining(c))
            normalized_key = normalized_key.replace("_", "")
            normalized_key = {
                "decompte": "decompte",
                "etape": "etape",
                "date": "date",
                "dateetape": "date",
                "montant": "montant",
                "piece": "piece",
            }[normalized_key]
            fields[normalized_key] = value.strip()

        match = re.search(r"(?:M-FICTIF|AFI)-\d{4}-\d{3}", msg, re.I)
        market_id = (match.group(0) if match else None) or ctx.get("marche_id")
        params: dict[str, str] = {}
        if market_id:
            params["marche_id"] = market_id
        if fields.get("decompte"):
            params["decompte"] = fields["decompte"]
        if fields.get("etape"):
            normalized_step = unicodedata.normalize("NFKD", fields["etape"].lower())
            normalized_step = "".join(c for c in normalized_step if not unicodedata.combining(c))
            normalized_step = re.sub(r"[^a-z0-9]+", "_", normalized_step).strip("_")
            normalized_step = normalized_step.replace("ordre_de_paiement_", "ordre_paiement_")
            if normalized_step in ETAPES:
                params["etape"] = normalized_step
        if fields.get("date") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["date"]):
            params["date_etape"] = fields["date"]
        if fields.get("piece") and len(fields["piece"]) >= 3:
            params["piece"] = fields["piece"]
        if fields.get("montant"):
            amount = re.sub(r"\s*(?:DT|TND|dinars?)\s*$", "", fields["montant"], flags=re.I)
            amount = amount.replace(" ", "").replace(",", ".")
            try:
                parsed_amount = Decimal(amount)
                if parsed_amount.is_finite():
                    params["montant"] = format(parsed_amount, "f")
            except InvalidOperation:
                pass

        missing = [key for key in ("marche_id", "decompte", "etape", "date_etape", "piece") if key not in params]
        if missing or ("montant" in fields and "montant" not in params):
            labels = {
                "marche_id": "référence du marché",
                "decompte": "référence du décompte",
                "etape": "étape valide",
                "date_etape": "date au format AAAA-MM-JJ",
                "piece": "référence de la pièce justificative (au moins 3 caractères)",
            }
            out.informations_manquantes.extend(labels[key] for key in missing)
            if "etape" in fields and "etape" not in params:
                out.informations_manquantes.append("étape parmi : " + ", ".join(ETAPES))
            if "montant" in fields and "montant" not in params:
                out.informations_manquantes.append("montant numérique facultatif (ex. 120000 DT)")
            out.reponse = (
                "Aucune étape de décompte n'a été enregistrée. Complétez les informations manquantes puis renvoyez "
                "la demande sous la forme : marché M-FICTIF-AAAA-NNN ; décompte: DP-FICTIF-01 ; "
                "étape: constatation ; date: AAAA-MM-JJ ; montant: 120000 DT (facultatif) ; pièce: référence. "
                "Étapes admises : " + ", ".join(ETAPES) + ". Toute étape reste soumise à validation N2."
            )
            return

        result = self.call(session, p, out, "track_payments", params)
        if result.statut == "validation_requise":
            out.reponse = (
                "Demande d'enregistrement de l'étape soumise à validation N2. Aucun événement financier n'est "
                "enregistré avant l'approbation d'une personne habilitée."
            )
        elif result.statut == "ok":
            out.reponse = result.message
        else:
            out.reponse = f"Étape non enregistrée : {result.message}"

    def call(self, session, p, out: ChatOut, name: str, params: dict):
        result = super().call(session, p, out, name, params)
        if name == "list_physical_progress" and result.statut == "ok" and isinstance(result.donnees, dict):
            out.suivi_physique = result.donnees.get("evolution")
        return result

    def historique_releves_physiques(self, session, p, out: ChatOut, ctx: dict) -> None:
        out.intention, out.agent, out.etiquette = "historique_avancement_physique", "execution", Etiquette.interne
        if not ctx.get("marche_id"):
            out.informations_manquantes.append("Référence du marché")
            out.reponse = "Précisez le marché pour consulter son historique de relevés."
            return
        result = self.call(session, p, out, "list_physical_progress", {"marche_id": ctx["marche_id"]})
        if result.statut != "ok":
            out.reponse = result.message
            return
        data = result.donnees
        entries = data.get("releves", [])

        def cell(value):
            return str(value if value not in (None, "") else "—").replace("|", "&#124;").replace("\r", " ").replace("\n", " ")

        out.suivi_physique = data.get("evolution")
        lignes = ["| ID | Date du relevé | Avancement déclaré | Source | Auteur de l'information | "
                  "Saisi par / enregistré le | Justificatif | Vérification | Correction | Informations manquantes |",
                  "|---:|---|---:|---|---|---|---|---|---|---|"]
        for entry in entries:
            author = entry.get("author_information") or "Auteur non renseigné"
            document = (entry.get("reference_document") or {}).get("nom") or "Justificatif absent/inaccessible"
            missing = "; ".join(entry.get("informations_manquantes") or [])
            correction = "—"
            if entry.get("remplace_par_id"):
                correction = f"Remplacé par #{entry['remplace_par_id']} (conservé)"
            elif entry.get("corrects_id"):
                correction = f"Corrige #{entry['corrects_id']} : {entry.get('correction_reason') or 'motif absent'}"
            created = f"{entry.get('saisi_par') or 'Saisissant inconnu'} / {entry.get('created_at') or 'date inconnue'}"
            lignes.append("| " + " | ".join(cell(value) for value in (
                entry.get("record_id"), entry.get("date_releve"), f"{entry.get('avancement_pct')} %",
                entry.get("source_information"), author, created, document, entry.get("verification_label"), correction,
                missing or "—",
            )) + " |")
        out.reponse = data.get("message", "")
        if entries:
            out.reponse += "\n\n" + "\n".join(lignes)
            evolution = data.get("evolution") or {}
            points = evolution.get("points", [])
            global_change = evolution.get("variation_globale_pct_points")
            out.reponse += "\n\n**Évolution physique**\n"
            if global_change is None:
                out.reponse += "\nAu moins deux relevés courants sont nécessaires pour calculer une variation globale."
            else:
                out.reponse += f"\nVariation globale entre les relevés courants : {global_change} points de pourcentage."
            if evolution.get("convention"):
                out.reponse += f"\n\n{evolution['convention']}"
            for change in evolution.get("changements", []):
                gap = change["jours_sans_nouveau_releve"]
                gap_text = (f" Aucun relevé intermédiaire recensé sur {gap} jour(s) calendaire(s)."
                            if gap > 0 else " Les deux relevés sont datés du même jour.")
                out.reponse += (
                    f"\n- Du {change['date_precedente']} au {change['date_suivante']} : "
                    f"{change['variation_pct_points']} points.{gap_text}"
                )
            out.reponse += "\n\n**Comparaison descriptive au délai D07**\n"
            for point in points:
                if point.get("temps_ecoule_pct") is None:
                    comparison_status = (
                        "calcul techniquement possible, mais comparaison non restituée"
                        if point.get("calcul_technique_possible") else "comparaison non calculée"
                    )
                    out.reponse += (
                        f"\n- Relevé #{point['record_id']} du {point['date_releve']} : "
                        f"{comparison_status} — {point.get('motif_comparaison_indisponible') or 'données insuffisantes'}."
                    )
                    continue
                out.reponse += (
                    f"\n- Relevé #{point['record_id']} du {point['date_releve']} : "
                    f"avancement {point['avancement_pct']} % ({point['verification_label']}) ; "
                    f"temps D07 écoulé {point['temps_ecoule_pct']} % ; "
                    f"écart descriptif avancement − temps : "
                    f"{point['ecart_avancement_temps_pct_points']} points ; "
                    f"échéance D07 calculée : {point.get('d07_echeance') or 'indisponible'} "
                    f"(source : {point.get('d07_source') or 'non renseignée'}, non authentifiée par le système)."
                )
                if point.get("hypotheses_d07"):
                    out.reponse += " " + " ".join(point["hypotheses_d07"])
                if point.get("ajustements_d07"):
                    out.reponse += " Ajustements : " + " ".join(point["ajustements_d07"])
            for limit in evolution.get("limites", []):
                out.reponse += f"\n\n{limit}"
        else:
            out.reponse += "\n\nAucun relevé enregistré pour ce marché."

    def analyse_avancement(self, session, p, out: ChatOut, ctx: dict, lang: str, realise: Decimal, ecoule: Decimal) -> None:
        out.intention, out.agent, out.etiquette = "analyse_execution", "execution", Etiquette.interne
        kl = cadre.k(lang)
        ecart = ecoule - realise
        indice = (realise / ecoule).quantize(Decimal("0.01")) if ecoule else None
        projete = (Decimal(100) * ecoule / realise).quantize(Decimal("0.1")) if realise else None
        out.calculs.append({"titre": cadre.tx("exec_titre", lang), "etapes": [
            f"Avancement physique réalisé : {realise} %",
            f"Délai contractuel écoulé : {ecoule} %",
            f"Écart = {ecoule} − {realise} = {ecart} points",
            f"Indice de performance = {realise} / {ecoule} = {indice}",
            f"Durée projetée à rythme constant = 100 × {ecoule} / {realise} = {projete} % du délai contractuel",
        ], "resultat": f"{ecart} points ; {projete} %"})
        tags = [Etiquette.interne, Etiquette.interne, Etiquette.recommandation, Etiquette.recommandation]
        out.elements = [Element(texte=x.format(e=ecart, p=projete), etiquette=tg)
                        for x, tg in zip(cadre.TX["exec_elems"][kl], tags)]
        if ctx["marche_id"]:
            self.call(session, p, out, "get_market", {"marche_id": ctx["marche_id"]})
        else:
            out.informations_manquantes += ["référence du marché concerné",
                                            "date de l'ordre de service de commencement et délai contractuel",
                                            "taux de pénalité par jour fixé au marché et plafond"]
        out.reponse = cadre.tx("exec" if ecart > 0 else "exec_ok", lang, e=ecart, r=realise, d=ecoule, p=projete)
        if ctx["detail"]:
            out.reponse += "\n\n" + cadre.tx("exec_table", lang, e=ecart, r=realise, d=ecoule, p=projete, i=indice)
        out.avertissements.append("Projection linéaire indicative : elle ne tient pas compte des suspensions de délai.")

    # ---------------- ajoutées par l'équipe (lots 0 à 6), déplacées depuis l'orchestrateur
    def penalites(self, session, p, out: ChatOut, msg: str, ctx: dict, lang: str = "fr") -> None:
        """Pénalités provisoires par l'outil (formule du CCAP et clause AFI) ; N jours donnés -> achèvement simulé."""
        from datetime import date, timedelta

        mid = ctx["marche_id"]
        r = self.call(session, p, out, "compute_penalties", {"marche_id": mid})
        jours = re.search(r"(\d+)\s*(?:jours?|days?|يوم|أيام)", msg, re.I)
        d = r.donnees if isinstance(r.donnees, dict) else {}
        ech = (d.get("donnees") or {}).get("echeance_contractuelle")
        if r.statut == "ok" and jours and ech:  # hypothèse de l'utilisateur : achèvement N jours après l'échéance
            fin = date.fromisoformat(ech) + timedelta(days=int(jours.group(1)))
            out.outils.pop()
            r = self.call(session, p, out, "compute_penalties", {"marche_id": mid, "date_achevement": fin.isoformat()})
            d = r.donnees if isinstance(r.donnees, dict) else {}
        out.intention, out.agent, out.etiquette = "penalites", "execution", Etiquette.contractuelle
        if r.statut != "ok":
            out.reponse = f"{A_CONFIRMER} : {r.message}"
            return
        v = d.get("donnees") or {}
        out.reponse = cr.t("pen", lang, fictif=cr.t("pen_fictif", lang) if "FICTIF" in mid.upper() else "",
                           pen=v.get("penalites", A_CONFIRMER), j=v.get("jours_retard", A_CONFIRMER), brut=v.get("brut", A_CONFIRMER),
                           plaf=v.get("plafond", A_CONFIRMER), atteint=cr.t("pen_atteint", lang) if v.get("plafond_atteint") else "")
        out.calculs += [{"etape": c} for c in d.get("calculs") or []]
        out.avertissements += d.get("avertissements") or []
        out.informations_manquantes += d.get("informations_manquantes") or []


    def echeances(self, session, p, out: ChatOut, low: str, ctx: dict, lang: str) -> None:
        """Délais d'une phase, lus dans le référentiel (rules/delais.yaml) : chaque délai séparé, rien d'inventé."""
        from tools.rules.tools import repo

        phase = next((ph for ph, rx in _PHASES if re.search(rx, low)), None)
        if phase is None and ctx["marche_id"]:
            r = self.call(session, p, out, "get_market", {"marche_id": ctx["marche_id"]})
            phase = ((r.donnees or {}).get("marche") or r.donnees or {}).get("phase") if r.statut == "ok" else None
        regle = repo().get("DELAIS")
        delais = [d for d in regle["delais"] if d.get("phase") == phase and d.get("actif", True) is not False]
        out.intention, out.agent, out.etiquette = "echeances", "execution", Etiquette.legale
        if not delais:
            out.reponse = cr.t("ech_aucun", lang)
            return
        tete = cr.t("ech_marche", lang, m=ctx["marche_id"]) if ctx["marche_id"] else ""
        lignes = [cr.t("ech_tete", lang, tete=tete, n=len(delais), phase=cr.lib(phase.replace("_", " "), lang))]
        tableau = [cr.t("ech_entete", lang), "|---|---|---|---|"]
        for d in delais:
            duree = cr.t("jours", lang, d=d["duree"]) if isinstance(d.get("duree"), int) else A_CONFIRMER
            depart = cr.lib(d.get("declencheur", A_CONFIRMER), lang) + (cr.t("completude", lang) if d.get("exige_completude") else "")
            art = d.get("article") or cr.t("regle_interne", lang)
            intitule = cr.lib(d["intitule"], lang)
            lignes.append(cr.t("ech_ligne", lang, intitule=intitule, duree=duree, depart=depart, art=art))
            tableau.append(f"| {intitule} | {duree} | {depart} | {art} |")
            if d.get("article"):
                src = Source(texte=regle["texte_reference"], article=str(d["article"]), version=str(regle["version_reference"]),
                             lien=regle["lien_reference"])
                if src not in out.sources:
                    out.sources.append(src)
        out.reponse = "\n".join(lignes[:1] + tableau) if ctx["detail"] else "\n".join(lignes)
        out.avertissements.append("Type de jours et règles de computation : a_confirmer (référentiel en attente de validation).")
