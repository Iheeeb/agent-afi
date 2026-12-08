"""Sous-agent Direction Générale : vue consolidée, indicateurs, retards, risques, décisions attendues (lecture seule).

Traitements déterministes déplacés depuis l'orchestrateur (même logique, mêmes outils) + boucle LLM propre
(agents/base.py) limitée aux outils ci-dessous.
"""

import json
import re
from decimal import Decimal

from agents.base import SousAgent
from agents.orchestrator import cadre
from agents.orchestrator.chat import ChatOut, _dt, _prefix, _src
from core.schemas import A_CONFIRMER, Element, Etiquette


class DirectionAgent(SousAgent):
    nom = "direction"
    mission = ("éclairer la Direction Générale : indicateurs définis et traçables, marchés critiques, retards et risques, "
               "décisions attendues, synthèses et exports. Lecture seule : séparer faits, alertes et recommandations.")
    delegation = ("Confier au sous-agent Direction Générale : tableau de bord, indicateurs, marchés critiques ou à risque, "
                  "décisions attendues, synthèse pour la DG.")
    outils = ("suivi_controle", "suivi_contractualisation", "compute_alerts", "report_error", "compute_kpi", "list_pending_decisions", "search_plan", "track_offers", "search_markets", "get_market", "list_deadlines", "rag_search",
              "draft_report", "generer_fichier", "lister_fichiers", "decrire_fichier", "calculer_tableau")

    def synthese(self, session, p, out: ChatOut, lang: str) -> None:
        out.intention, out.agent, out.etiquette = "pilotage", "direction", Etiquette.recommandation
        kl = cadre.k(lang)
        rm = self.call(session, p, out, "search_markets", {})
        rd = self.call(session, p, out, "list_deadlines", {"horizon_jours": 15})
        if rm.statut != "ok":
            out.reponse = rm.message
            return
        rk = self.call(session, p, out, "compute_kpi", {})
        rp = self.call(session, p, out, "list_pending_decisions", {})
        labels = {
            "fr": {
                "kpi_title": "### Indicateurs de pilotage (calculés par `compute_kpi`)",
                "date": "Date de calcul",
                "definitions": "Statut des définitions",
                "definition": "Définition",
                "period": "Périmètre / période",
                "sources": "Données sources",
                "calculation": "Calcul détaillé",
                "limits": "Limites",
                "general_limits": "Limites générales",
                "source_language": "Les libellés, définitions et formules sont repris du référentiel en français.",
                "pending_title": "### Décisions et validations en attente (lecture seule)",
                "to_process": "À traiter par moi",
                "for_information": "pour information",
                "decision_owner": "à traiter par une personne habilitée",
                "market": "marché",
                "decision_maker": "décideur",
                "since": "depuis",
                "empty_pending": "Aucune décision en attente dans le périmètre visible.",
                "read_only": "Cette synthèse est en lecture seule : elle ne valide ni n'exécute les décisions listées.",
            },
            "en": {
                "kpi_title": "### Dashboard indicators (calculated by `compute_kpi`)",
                "date": "Calculation date",
                "definitions": "Definition status",
                "definition": "Definition",
                "period": "Scope / period",
                "sources": "Source data",
                "calculation": "Calculation details",
                "limits": "Limitations",
                "general_limits": "General limitations",
                "source_language": "Labels, definitions and formulas are taken from the French reference.",
                "pending_title": "### Pending decisions and validations (read-only)",
                "to_process": "For me to process",
                "for_information": "for information",
                "decision_owner": "for an authorised person to process",
                "market": "contract",
                "decision_maker": "decision owner",
                "since": "since",
                "empty_pending": "No pending decisions in the visible scope.",
                "read_only": "This summary is read-only: it does not approve or execute the listed decisions.",
            },
            "ar": {
                "kpi_title": "### مؤشرات المتابعة (محسوبة بواسطة `compute_kpi`)",
                "date": "تاريخ الحساب",
                "definitions": "حالة التعاريف",
                "definition": "التعريف",
                "period": "النطاق / الفترة",
                "sources": "البيانات المصدرية",
                "calculation": "تفاصيل الحساب",
                "limits": "الحدود",
                "general_limits": "حدود عامة",
                "source_language": "التعاريف والصيغ والبيانات التفصيلية من المرجع باللغة الفرنسية.",
                "pending_title": "### القرارات والمصادقات المعلقة (للاطلاع فقط)",
                "to_process": "المعالجة من اختصاصي",
                "for_information": "للاطلاع",
                "decision_owner": "للمعالجة من شخص مؤهل",
                "market": "الصفقة",
                "decision_maker": "صاحب القرار",
                "since": "منذ",
                "empty_pending": "لا توجد قرارات معلقة ضمن النطاق المرئي.",
                "read_only": "هذا الملخص للاطلاع فقط: لا يصادق على القرارات المذكورة ولا ينفذها.",
            },
        }[kl]
        deadlines = rd.donnees if rd.statut == "ok" else {}
        rows = []
        for m in rm.donnees["marches"]:
            dep = sum(1 for x in deadlines.get("depassees", []) if x.get("marche_id") == m["id"])
            pro = sum(1 for x in deadlines.get("proches", []) if x.get("marche_id") == m["id"])
            pen = (m.get("contrat") or {}).get("penalites")
            score = dep * 3 + pro * 2 + (2 if m["phase"] == "execution" else 0) + (1 if pen and not pen.get("valide_par") else 0)
            rows.append((score, m, dep, pro))
        rows.sort(key=lambda r: -r[0])
        table = [cadre.tx("dg_table", lang), "|---|---|---|---|---|---|"]
        for score, m, dep, pro in rows[:5]:
            table.append(f"| {m['id']} | {m['phase']} | {m.get('montant_estime_ttc') or A_CONFIRMER} | {dep} | {pro} | {score} |")
        out.calculs.append({"titre": cadre.tx("dg_titre", lang), "etapes": [
            "indice = 3 × échéances dépassées + 2 × échéances proches + 2 si en exécution + 1 si clause de pénalités non validée"],
            "resultat": "classement décroissant"})
        tags = [Etiquette.interne, Etiquette.interne, Etiquette.recommandation]
        out.elements = [Element(texte=x.format(n=len(rows)), etiquette=tg) for x, tg in zip(cadre.TX["dg_elems"][kl], tags)]
        head = cadre.tx("dg", lang, id=rows[0][1]["id"], s=rows[0][0]) if rows else ""
        sections = [head + "\n\n" + "\n".join(table)]
        if rk.statut == "ok":
            data = rk.donnees or {}
            sections.append(labels["kpi_title"])
            sections.append(
                f"{labels['date']} : {data.get('date_calcul', A_CONFIRMER)}. "
                f"{labels['definitions']} : {data.get('statut_definitions', A_CONFIRMER)}."
            )
            if kl != "fr":
                sections.append(labels["source_language"])
            for indicator in data.get("indicateurs", []):
                value = json.dumps(indicator.get("valeur"), ensure_ascii=False, default=str)
                elements = json.dumps(indicator.get("elements", []), ensure_ascii=False, default=str)
                sections.append(
                    f"- **{indicator.get('code')} — {indicator.get('libelle')} : {value} {indicator.get('unite', '')}**\n"
                    f"  - {labels['definition']} : {indicator.get('formule', A_CONFIRMER)}\n"
                    f"  - {labels['period']} : {indicator.get('perimetre', A_CONFIRMER)} ; "
                    f"{labels['date'].lower()} {data.get('date_calcul', A_CONFIRMER)}\n"
                    f"  - {labels['sources']} : {elements}\n"
                    f"  - {labels['calculation']} : {'; '.join(indicator.get('calcul') or []) or A_CONFIRMER}"
                )
                if indicator.get("avertissements"):
                    sections.append(f"  - {labels['limits']} : {'; '.join(indicator['avertissements'])}")
            if data.get("avertissements"):
                sections.append(f"{labels['general_limits']} : {'; '.join(data['avertissements'])}")
                if kl == "fr":
                    out.avertissements.extend(data["avertissements"])
                elif kl == "ar":
                    out.avertissements.append(
                        "تعريفات المؤشرات مقترحة وتحتاج إلى المصادقة؛ والقيم محسوبة من البيانات المتاحة."
                    )
                else:
                    out.avertissements.append(
                        "Indicator definitions are proposed and require confirmation; values use available data."
                    )
        else:
            sections.append(f"Indicateurs indisponibles : {rk.message}")

        if rp.statut == "ok":
            pending_data = rp.donnees or {}
            sections.append(
                f"{labels['pending_title']}\n"
                f"{labels['to_process']} : {pending_data.get('a_traiter_par_moi', 0)} ; "
                f"{labels['for_information']} : {pending_data.get('pour_information', 0)}."
            )
            items = pending_data.get("elements") or []
            if items:
                sections.extend(
                    "- " + " ; ".join([
                        f"{item.get('type', A_CONFIRMER)} #{item.get('id', A_CONFIRMER)}",
                        item.get("objet", A_CONFIRMER),
                        f"{labels['market']} {item.get('marche_id') or A_CONFIRMER}",
                        f"{labels['decision_maker']} : {item.get('qui_decide') or A_CONFIRMER}",
                        f"{labels['since']} : {item.get('depuis') or A_CONFIRMER}",
                        f"{labels['decision_owner'] if item.get('pour') == 'action' else labels['for_information']}",
                    ])
                    for item in items
                )
            else:
                sections.append(labels["empty_pending"])
        else:
            sections.append(f"Décisions en attente indisponibles : {rp.message}")

        sections.append(labels["read_only"])
        if rd.statut != "ok":
            out.avertissements.append(f"Échéances non disponibles : {rd.message}")
        out.reponse = "\n\n".join(sections)
        out.avertissements += deadlines.get("avertissements", []) if deadlines else []

