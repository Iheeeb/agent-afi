"""CP3, bug prioritaire : relances sans mot du métier selon la conversation ; export du brouillon avec lien."""

import pytest
from fastapi.testclient import TestClient

from agents.orchestrator.chat import ChatEngine, ChatIn, Tour
from apps.api import main
from core.context import load_principal
from tests.api_client import demo_password
from tools.registry import build_registry


def _chaine(session, *qs):
    e, p, hist, outs = ChatEngine(build_registry()), load_principal(session, "agent_marches"), [], []
    for q in qs:
        o = e.answer(session, p, ChatIn(message=q, historique=hist))
        outs.append(o)
        hist += [Tour(role="user", contenu=q), Tour(role="assistant", contenu=o.reponse)]
    return outs


def test_relances_selon_la_conversation(session):
    o = _chaine(session, "Prépare le PV d'ouverture du marché M-FICTIF-2026-001.", "Exporte ce brouillon en Word (.docx)",
                "Quelles sont les échéances du règlement définitif du marché M-FICTIF-2024-004 ?", "Et en arabe ?",
                "Fais-en un tableau", "Et la météo demain ?", "Quelle est la météo à Tunis ?")
    assert [x.intention for x in o] == ["brouillon_pv", "export", "echeances", "echeances", "echeances", "hors_sujet", "hors_sujet"]
    assert "/api/fichiers/generes/" in o[1].reponse and "DOCX" in o[1].reponse
    assert "الختم النهائي" in o[3].reponse
    assert "| " in o[4].reponse


def test_export_telechargeable_par_son_seul_demandeur(official_session):
    main.app.dependency_overrides[main.get_session] = lambda: official_session
    try:
        c = TestClient(main.app)
        c.post("/api/login", json={"user_id": "agent_marches", "mot_de_passe": demo_password()})
        cid = "0f0e0d0c-0b0a-4909-8807-060504030201"
        c.post("/api/chat", json={"conversation_id": cid, "message": "Prépare le PV d'ouverture du marché M-FICTIF-2026-001."})
        r = c.post("/api/chat", json={"conversation_id": cid, "message": "Exporte ce brouillon en Word (.docx)"}).json()
        lien = r["reponse"].split("](")[1].rstrip(")")
        f = c.get(lien)
        assert f.status_code == 200 and f.content[:2] == b"PK"  # fichier .docx (zip)
        c.post("/api/logout")
        c.post("/api/login", json={"user_id": "acheteur", "mot_de_passe": demo_password()})
        assert c.get(lien).status_code == 404  # lien réservé au demandeur
    finally:
        main.app.dependency_overrides.clear()
