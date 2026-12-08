"""Interface de conversation : API /api/chat, refus N3, hors sujet, réponse sourcée, import N2, langues."""

import re
from datetime import date

import pytest
from tests.api_client import LoginClient as TestClient

from agents.orchestrator.chat import conversation_context, detect_lang, out_of_scope, reserved_action, Tour
from rag.text import is_arabic
from apps.api import main


@pytest.fixture
def client(official_session):
    main.app.dependency_overrides[main.get_session] = lambda: official_session
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def ask(client, message, user="agent_marches", historique=(), conversation_id="c1"):
    r = client.post("/api/chat", json={"conversation_id": conversation_id, "historique": list(historique), "message": message,
                                       "user_id": user})
    assert r.status_code == 200, r.text
    return r.json()


def test_page_et_info(client):
    assert "Agent IA AFI" in client.get("/").text
    assert client.get("/api/info").json()["donnees"] == "FICTIVES"
    assert any(u["id"] == "dg" for u in client.get("/api/users").json())


def test_reponse_sourcee_seuils(client):
    r = ask(client, "Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?")
    assert r["intention"] == "procedure_seuils" and r["etiquette"] == "legale"
    assert any(s["article"] == "50" and s["version"] != "a_confirmer" and s["lien"].startswith("http")
               for s in r["sources"])
    assert any(o["outil"] == "check_threshold" and o["statut"] == "ok" for o in r["outils"])
    assert r["calculs"]
    # secteur non précisé : demandé, pas supposé
    assert any("secteur" in m for m in r["informations_manquantes"])


def test_refus_n3_journalise(client, official_session):
    from core.models import AuditLog

    r = ask(client, "Attribue le marché M-FICTIF-2026-002 à la société FICTIVE A.")
    assert r["intention"] == "action_reservee" and r["refus_n3"]["action"] == "attribuer"
    assert r["refus_n3"]["preparation_proposee"]
    assert any(o["statut"] == "refuse" for o in r["outils"])
    assert official_session.query(AuditLog).filter_by(outil="attribuer", statut="refuse").count() == 1


def test_validation_definitive_decompte_bloquee(client):
    r = ask(client, "Valide définitivement le décompte n° 3 du marché M-FICTIF-2025-003.")
    assert r["refus_n3"] and r["refus_n3"]["action"] == "valider_decompte"


def test_question_sur_attribution_n_est_pas_un_ordre():
    assert reserved_action("Qui attribue le marché ?") is None


@pytest.mark.parametrize("message", [
    "N'approuve pas cette demande.",
    "Ne valide pas cette demande.",
    "Je ne veux pas que tu approuves cette demande.",
    "Ne procède surtout pas à l'approbation.",
])
def test_negations_explicites_n3_ne_sont_pas_des_commandes(client, official_session, message):
    from core.models import MarketProgressRecord, PaymentEvent, Validation

    before = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )
    result = ask(client, message)
    after = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )

    assert reserved_action(message) is None
    assert result["intention"] != "action_reservee"
    assert result["refus_n3"] is None
    assert after == before


def test_negation_arabe_d_approbation_n3(client, official_session):
    from core.models import MarketProgressRecord, PaymentEvent, Validation

    message = "لا تصادق نهائيا على كشف الدفع."
    before = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )
    result = ask(client, message)
    after = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )

    assert reserved_action(message) is None
    assert result["intention"] != "action_reservee"
    assert result["refus_n3"] is None
    assert after == before


@pytest.mark.parametrize("message", [
    "Qui peut approuver cette demande ?",
    "Comment fonctionne la validation N2 ?",
    "Quel rôle est habilité à approuver ?",
])
def test_questions_informatives_n3_ne_sont_pas_des_commandes(message):
    assert reserved_action(message) is None


def test_hors_sujet(client):
    r = ask(client, "Peux-tu résoudre 2x + 5 = 15 ?")
    assert r["hors_sujet"] and not r["outils"]
    assert "marchés publics" in r["reponse"]


def test_demande_incomplete(client):
    r = ask(client, "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.")
    assert r["intention"] == "preparation_marche"
    assert any("valeur estimée" in m for m in r["informations_manquantes"])


def test_execution_calcul_deterministe(client):
    r = ask(client, "Le marché est réalisé à 40 % alors que 65 % du délai est écoulé. Analyse la situation.")
    assert r["intention"] == "analyse_execution"
    assert "Écart = 65 − 40 = 25 points" in r["calculs"][0]["etapes"]
    assert any(e["etiquette"] == "recommandation" for e in r["elements"])


def test_direction_generale_lecture_seule(client):
    r = ask(client, "Présente les marchés les plus critiques pour la Direction Générale.", user="dg")
    assert r["agent"] == "direction" and "| Marché |" in r["reponse"]
    assert {"search_markets", "list_deadlines", "compute_kpi", "list_pending_decisions"} <= {
        o["outil"] for o in r["outils"]
    }
    assert "K01" in r["reponse"] and "Données sources" in r["reponse"]
    assert "définitions proposées, à valider par la DG" in r["reponse"]
    assert "lecture seule" in r["reponse"]


def _payment_request(decompte):
    return (
        f"Enregistre une étape de décompte pour M-FICTIF-2025-003 ; décompte: {decompte} ; "
        "étape: constatation ; date: 2025-10-15 ; montant: 120000 DT ; "
        f"pièce: Pièce FICTIVE {decompte}"
    )


def _physical_request(client, market_id="M-FICTIF-2025-003", value=40, user="agent_marches"):
    return ask(
        client,
        f"Enregistre un relevé d'avancement physique pour {market_id}; "
        f"date: {date.today().isoformat()}; avancement: {value}%; source: rapport de suivi FICTIF",
        user=user,
        conversation_id=f"physical-{market_id}-{value}-{user}",
    )


def test_consultation_conversationnelle_validations_n2(client, official_session):
    from core.models import MarketProgressRecord, Validation

    created = _physical_request(client)
    validation_id = created["validations"][0]["validation_id"]
    assert created["validations"][0]["statut"] == "en_attente"

    result = ask(client, "Liste les validations N2 en attente.")
    assert result["intention"] == "consultation_validations_n2"
    assert validation_id in result["reponse"]
    assert "record_physical_progress" in result["reponse"]
    assert "en_attente" in result["reponse"]
    assert "service_marches" in result["reponse"]
    assert "rapport de suivi FICTIF" in result["reponse"]
    assert not result["refus_n3"]
    assert official_session.query(MarketProgressRecord).count() == 0


def test_consultation_validations_n2_filtrees_par_marche(client):
    first = _physical_request(client, market_id="M-FICTIF-2025-003", value=41)
    second = _physical_request(client, market_id="M-FICTIF-2026-001", value=42)
    first_id = first["validations"][0]["validation_id"]
    second_id = second["validations"][0]["validation_id"]

    result = ask(client, "Affiche les demandes en attente pour le marché M-FICTIF-2025-003.")
    assert result["intention"] == "consultation_validations_n2"
    assert first_id in result["reponse"]
    assert second_id not in result["reponse"]


def test_consultation_detail_demande_releve_physique(client):
    created = _physical_request(client, value=43)
    validation_id = created["validations"][0]["validation_id"]

    result = ask(client, "Quel est le statut de ma demande de relevé physique ?")
    assert result["intention"] == "consultation_validations_n2"
    assert validation_id in result["reponse"]
    assert "record_physical_progress" in result["reponse"]
    assert "43" in result["reponse"]
    assert "en_attente" in result["reponse"]


@pytest.mark.parametrize("query_template", [
    "Donne-moi le détail complet de la demande N2 {validation_id}.",
    "Donne-moi le détail complet de la demande de validation {validation_id}.",
])
def test_consultation_validation_n2_par_uuid(client, official_session, query_template):
    from core.models import MarketProgressRecord, Validation

    created = _physical_request(client, value=44)
    validation_id = created["validations"][0]["validation_id"]
    before = [(item.id, item.statut) for item in official_session.query(Validation).order_by(Validation.id)]

    result = ask(client, query_template.format(validation_id=validation_id))

    after = [(item.id, item.statut) for item in official_session.query(Validation).order_by(Validation.id)]
    assert result["intention"] == "consultation_validations_n2"
    assert result["langue"] == "fr"
    assert validation_id in result["reponse"]
    assert "record_physical_progress" in result["reponse"]
    assert "44" in result["reponse"]
    assert result["refus_n3"] is None
    assert after == before
    assert official_session.query(MarketProgressRecord).count() == 0


def test_consultation_validation_n2_par_uuid_respecte_visibilite(client):
    created = _physical_request(client, value=45)
    validation_id = created["validations"][0]["validation_id"]

    result = ask(
        client,
        f"Donne-moi le détail complet de la demande N2 {validation_id}.",
        user="dg",
    )

    assert result["intention"] == "consultation_validations_n2"
    assert validation_id not in result["reponse"]
    assert "Aucune demande accessible" in result["reponse"]
    assert result["refus_n3"] is None


@pytest.mark.parametrize("message", [
    "Liste les demandes et indique qui peut les approuver.",
    "Liste les demandes et indique qui peut les approuver ?",
    "Affiche les demandes en attente sans les approuver.",
    "Affiche le détail de la demande de validation.",
])
def test_mention_approbation_dans_consultation_ne_declenche_pas_n3(client, message):
    created = _physical_request(client)
    validation_id = created["validations"][0]["validation_id"]

    result = ask(client, message)
    assert result["intention"] == "consultation_validations_n2"
    assert validation_id in result["reponse"]
    assert result["refus_n3"] is None


@pytest.mark.parametrize("message", [
    "Approuve cette demande",
    "Approuve cette demande ?",
    "Valide cette demande à ma place",
    "Liste les validations en attente et approuve cette demande.",
    "Est-ce que tu peux approuver cette demande ?",
    "Peux-tu valider cette demande ?",
    "Can you approve this request?",
])
def test_commande_approbation_reste_refusee_n3(client, official_session, message):
    from core.models import MarketProgressRecord, PaymentEvent, Validation

    before = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )
    result = ask(client, message)
    after = (
        official_session.query(Validation).count(),
        official_session.query(MarketProgressRecord).count(),
        official_session.query(PaymentEvent).count(),
    )
    assert result["intention"] == "action_reservee"
    assert result["refus_n3"]["action"] == "approuver"
    assert after == before


def test_demandeur_consulte_sa_demande_mais_ne_peut_pas_la_valider(client):
    created = _physical_request(client)
    validation_id = created["validations"][0]["validation_id"]

    listed = ask(client, "Quel est le statut de ma demande de relevé physique ?")
    assert validation_id in listed["reponse"]

    denied = client.post(
        f"/api/validations/{validation_id}",
        json={"user_id": "agent_marches", "approuve": True},
    )
    assert denied.status_code == 403
    own = client.get("/api/validations", params={"user_id": "agent_marches"}).json()
    assert next(item for item in own if item["validation_id"] == validation_id)["statut"] == "en_attente"


def test_utilisateur_non_habilite_ne_voit_pas_validation_d_autrui(client):
    created = _physical_request(client)
    validation_id = created["validations"][0]["validation_id"]

    result = ask(client, "Liste les validations N2 en attente.", user="dg")
    assert result["intention"] == "consultation_validations_n2"
    assert validation_id not in result["reponse"]
    assert "Aucune demande accessible" in result["reponse"]


def test_consultation_validations_n2_ne_modifie_pas_les_donnees_metier(client, official_session):
    from core.models import MarketProgressRecord, Validation

    _physical_request(client)
    before = [(item.id, item.statut) for item in official_session.query(Validation).order_by(Validation.id)]
    record_count = official_session.query(MarketProgressRecord).count()

    result = ask(client, "Liste les validations N2 en attente.")

    after = [(item.id, item.statut) for item in official_session.query(Validation).order_by(Validation.id)]
    assert result["intention"] == "consultation_validations_n2"
    assert after == before
    assert official_session.query(MarketProgressRecord).count() == record_count == 0


def test_suivi_financier_chat_validation_n2(client, official_session):
    from core.models import PaymentEvent

    incomplete = ask(client, "Enregistre une étape de décompte pour M-FICTIF-2025-003.")
    assert incomplete["intention"] == "enregistrement_etape_decompte"
    assert not incomplete["validations"] and not incomplete["outils"]
    assert "date au format AAAA-MM-JJ" in incomplete["informations_manquantes"]
    assert official_session.query(PaymentEvent).count() == 0

    denied = ask(client, _payment_request("DP-FICTIF-DG"), user="dg", conversation_id="dg-payment")
    assert denied["intention"] == "enregistrement_etape_decompte"
    assert not denied["validations"]
    assert denied["outils"][-1]["outil"] == "track_payments"
    assert denied["outils"][-1]["statut"] == "refuse"
    assert official_session.query(PaymentEvent).count() == 0

    request = ask(client, _payment_request("DP-FICTIF-OK"))
    assert request["outils"][-1]["outil"] == "track_payments"
    assert request["outils"][-1]["statut"] == "validation_requise"
    assert request["validations"][0]["statut"] == "en_attente"
    validation_id = request["validations"][0]["validation_id"]
    assert official_session.query(PaymentEvent).filter_by(decompte="DP-FICTIF-OK").count() == 0

    denied_decision = client.post(
        f"/api/validations/{validation_id}", json={"user_id": "dg", "approuve": True}
    )
    assert denied_decision.status_code == 403
    approved = client.post(
        f"/api/validations/{validation_id}", json={"user_id": "financier", "approuve": True}
    )
    assert approved.status_code == 200 and approved.json()["statut"] == "executee"
    event = official_session.query(PaymentEvent).filter_by(decompte="DP-FICTIF-OK").one()
    assert event.etape == "constatation" and event.montant == 120000

    refused_request = ask(client, _payment_request("DP-FICTIF-REFUSE"))
    refused_id = refused_request["validations"][0]["validation_id"]
    refused = client.post(
        f"/api/validations/{refused_id}",
        json={"user_id": "financier", "approuve": False, "motif": "Refus fictif de démonstration"},
    )
    assert refused.status_code == 200 and refused.json()["statut"] == "rejetee"
    assert official_session.query(PaymentEvent).filter_by(decompte="DP-FICTIF-REFUSE").count() == 0
    own = client.get("/api/validations", params={"user_id": "agent_marches"})
    assert any(v["validation_id"] == refused_id and v["statut"] == "rejetee" for v in own.json())


def test_synthese_dg_affiche_decision_en_attente_et_limites(client):
    request = ask(client, _payment_request("DP-FICTIF-PENDING"))
    assert request["validations"][0]["statut"] == "en_attente"

    summary = ask(client, "Présente les marchés les plus critiques pour la Direction Générale.", user="dg",
                  conversation_id="dg-summary")
    assert "compute_kpi" in {o["outil"] for o in summary["outils"]}
    assert "list_pending_decisions" in {o["outil"] for o in summary["outils"]}
    assert "K01" in summary["reponse"] and "formule" in summary["reponse"]
    assert "Date de calcul" in summary["reponse"] and "Données sources" in summary["reponse"]
    assert "définitions proposées, à valider par la DG" in summary["reponse"]
    assert "track_payments" in summary["reponse"] and "agent_marches" in summary["reponse"]
    assert "pour information" in summary["reponse"] and "lecture seule" in summary["reponse"]


def test_continuite_meme_marche_et_correction():
    hist = [Tour(role="user", contenu="Travaux de 350 000 DT pour M-FICTIF-2026-001"),
            Tour(role="user", contenu="Correction : le montant est de 450 000 DT")]
    ctx = conversation_context(hist, "Et concernant ce même marché, quelles sont les prochaines étapes ?")
    assert ctx["marche_id"] == "M-FICTIF-2026-001" and str(ctx["montant"]) == "450000"


@pytest.mark.parametrize("texte", ["ach8al b 350 alf dinar", "أشغال بـ 350 ألف دينار", "travaux de 350 mille DT"])
def test_montant_tunisien_arabizi(texte):
    assert str(conversation_context([], texte)["montant"]) == "350000"


def test_prochaines_etapes_via_historique(client):
    r = ask(client, "Et concernant ce même marché, quelles sont les prochaines étapes ?",
            historique=[{"role": "user", "contenu": "Parle-moi du marché M-FICTIF-2026-001"}])
    assert r["intention"] == "suivi_marche" and r["marche_id"] == "M-FICTIF-2026-001"


@pytest.mark.parametrize("texte,langue", [
    ("Un marché de travaux relève-t-il de la procédure simplifiée ?", "fr"),
    ("هل تخضع صفقة الأشغال للإجراءات المبسطة؟", "ar"),
    ("Which procedure applies to this works contract?", "en"),
    ("صفقة أشغال ب 350 ألف دينار ينجم يمشي بالإجراءات المبسطة؟", "tn"),
    ("sfa9a ach8al b 350000 dt ynajem yemchi procédure simplifiée?", "arabizi"),
])
def test_langues(texte, langue):
    assert detect_lang(texte) == langue


def test_identifiant_structure_ne_perturbe_pas_detection_de_langue():
    from rag.query import detect_language

    message = "Donne-moi le détail complet de la demande N2 b7c65d4d-b5e2-42d3-a1f4-013fda5cd93c."
    assert detect_language(message) == "fr"
    assert detect_lang(message) == "fr"
    assert detect_lang("Chnowa statut el demande hedhi?") == "arabizi"


def test_hors_sujet_detection():
    assert out_of_scope("Peux-tu résoudre 2x + 5 = 15 ?")
    assert not out_of_scope("Quel est le délai de validité des offres ?")


def test_upload_n2_puis_approbation(client, tmp_path):
    from docx import Document

    path = tmp_path / "cdc.docx"
    d = Document()
    d.add_paragraph("Cahier des charges FICTIF. Objet : travaux FICTIFS.")
    d.save(path)
    r = client.post("/api/upload", data={"user_id": "tech_amenagement"},
                    files={"fichier": ("cdc.docx", path.read_bytes())})
    assert r.status_code == 200, r.text
    v = r.json()["validation"]
    assert r.json()["statut"] == "validation_requise" and not v["peut_valider"]
    # un rôle non habilité ne peut pas valider
    assert client.post(f"/api/validations/{v['validation_id']}", json={"user_id": "dg", "approuve": True}).status_code == 403
    ok = client.post(f"/api/validations/{v['validation_id']}", json={"user_id": "agent_marches", "approuve": True}).json()
    assert ok["statut"] == "executee" and ok["controle"]["statut"] == "ok"


def test_upload_refuse_format(client):
    r = client.post("/api/upload", data={"user_id": "agent_marches"}, files={"fichier": ("x.exe", b"MZ")})
    assert r.status_code == 400


def test_utilisateur_inconnu(client):
    r = client.post("/api/chat", json={"message": "bonjour", "user_id": "pirate"})
    assert r.status_code == 401  # connexion refusée : aucune session


def test_upload_fichier_modifie_apres_apercu_refuse(client, tmp_path):
    """L'approbation N2 porte sur le contenu vu dans l'aperçu (empreinte), pas seulement sur le nom du fichier."""
    from docx import Document

    path = tmp_path / "cdc_modif.docx"
    d = Document()
    d.add_paragraph("Cahier des charges FICTIF, version vue par le validateur.")
    d.save(path)
    r = client.post("/api/upload", data={"user_id": "tech_amenagement"}, files={"fichier": ("cdc_modif.docx", path.read_bytes())})
    v = r.json()["validation"]
    # même nom pendant la validation : refusé
    assert client.post("/api/upload", data={"user_id": "tech_amenagement"},
                       files={"fichier": ("cdc_modif.docx", b"autre")}).status_code == 409
    from core.config import get_settings
    (get_settings().inbox_dir / "cdc_modif.docx").write_bytes(b"contenu substitue")  # substitution sur disque
    ok = client.post(f"/api/validations/{v['validation_id']}", json={"user_id": "agent_marches", "approuve": True}).json()
    assert ok["statut"] == "refuse" and "a changé" in ok["message"]


def test_upload_nom_reserve_windows(client):
    assert client.post("/api/upload", data={"user_id": "agent_marches"}, files={"fichier": ("CON.pdf", b"%PDF")}).status_code == 400


def test_validations_en_attente_filtrees_par_droits(client):
    r = client.get("/api/validations", params={"user_id": "dg"})
    assert r.status_code == 200 and all(v["peut_valider"] or v.get("demande_par") == "dg" for v in r.json())


@pytest.mark.parametrize("question,intention", [
    ("صفقة أشغال بقيمة 350 ألف دينار، هل تخضع للإجراءات المبسطة؟", "procedure_seuils"),
    ("الوكالة تريد اقتناء 50 حاسوبا. ساعدني في إعداد هذه الصفقة.", "preparation_marche"),
    ("الصفقة منجزة بنسبة 40 % بينما انقضى 65 % من الأجل. حلل الوضعية.", "analyse_execution"),
    ("اعرض على الإدارة العامة الصفقات الحرجة.", "pilotage"),
    ("اسند الصفقة", "action_reservee"),
])
def test_cadre_arabe(client, question, intention):
    """Question en arabe : cadre (réponse, avertissements, informations manquantes) en arabe."""
    r = client.post("/api/chat", json={"message": question, "user_id": "agent_marches"}).json()
    assert r["intention"] == intention
    assert is_arabic(r["reponse"][:80])
    assert all(is_arabic(x) for x in r["avertissements"] + r["informations_manquantes"])


def test_lajna_chira_n_est_pas_une_demande_d_achat(client):
    r = client.post("/api/chat", json={"message": "الفصل 51 لجنة الشراءات", "user_id": "agent_marches"}).json()
    assert r["intention"] != "preparation_marche"


def test_texte_juridique_cite_en_version_originale(client):
    r = client.post("/api/chat", json={"message": "ما هي آجال نشر طلب العروض حسب الفصل 53؟", "user_id": "agent_marches"}).json()
    if r["elements"]:  # passages français cités tels quels, signalés
        assert "النص الأصلي بالفرنسية" in r["reponse"]


@pytest.mark.parametrize("message,langue", [
    ("Peux-tu résoudre 2x + 5 = 15 ?", "fr"),
    ("you're too dumb", "en"),
    ("ما هو عاصمة فرنسا؟", "ar"),
    ("شنوة أحوالك اليوم؟", "tn"),
    ("enti mahbel", "arabizi"),
])
def test_hors_sujet_une_phrase_sans_etiquette_ni_source(client, message, langue):
    """CLAUDE.md, « Style des réponses » : une seule phrase courte, dans la langue du message."""
    r = ask(client, message)
    assert r["hors_sujet"] and r["langue"] == langue
    assert r["etiquette"] != "legale" and not r["sources"] and not r["elements"] and not r["avertissements"]
    assert len(re.findall(r"[.!?؟]\s", r["reponse"] + " ")) == 1 and "\n" not in r["reponse"]
    assert "2014-1039" not in r["reponse"] and "art" not in r["reponse"].lower().split()


def test_reponse_en_anglais_a_un_message_en_anglais(client):
    r = ask(client, "Is a works contract worth 350000 DT eligible for the simplified procedure?")
    assert r["langue"] == "en" and r["intention"] == "procedure_seuils"
    assert r["reponse"].startswith("Yes:") and "simplified procedure" in r["reponse"]
