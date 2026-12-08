"""CP2, lot 3 : comptes en base privée, historique par utilisateur, isolement entre comptes (pas d'IDOR)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from apps.api import main
from core.models import AuditLog, Identifiant
from tests.api_client import demo_password


@pytest.fixture
def api(official_session):
    main.app.dependency_overrides[main.get_session] = lambda: official_session
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def _login(c, user):
    c.post("/api/logout")
    assert c.post("/api/login", json={"user_id": user, "mot_de_passe": demo_password()}).status_code == 200


def _conv(c, msg="Un marché de travaux de 350 000 DT relève-t-il de la procédure simplifiée ?"):
    cid = str(uuid.uuid4())
    assert c.post("/api/chat", json={"conversation_id": cid, "message": msg}).status_code == 200
    return cid


def test_comptes_dans_une_table_privee(api, official_session):
    ident = official_session.get(Identifiant, "agent_marches")
    assert ident is not None and ident.empreinte.startswith("scrypt$")
    users = api.get("/api/users").json()
    assert {"agent_marches", "dg", "juriste_2"} <= {u["id"] for u in users}
    assert all("empreinte" not in u and "mot_de_passe" not in u for u in users)
    assert api.post("/api/login", json={"user_id": "agent_marches", "mot_de_passe": "faux"}).status_code == 401


def test_login_refuse_un_utilisateur_inconnu_meme_avec_le_mot_de_passe_demo(api):
    assert api.post(
        "/api/login",
        json={"user_id": "inconnu", "mot_de_passe": demo_password()},
    ).status_code == 401


def test_a_ne_peut_ni_lire_ni_renommer_ni_supprimer_la_conversation_de_b(api, official_session):
    _login(api, "agent_marches")
    cid = _conv(api)
    _login(api, "acheteur")
    assert api.get(f"/api/conversations/{cid}").status_code == 404
    assert api.patch(f"/api/conversations/{cid}", json={"titre": "piraté"}).status_code == 404
    assert api.delete(f"/api/conversations/{cid}").status_code == 404
    assert cid not in {c["conversation_id"] for c in api.get("/api/conversations").json()}
    r = api.post("/api/chat", json={"conversation_id": cid, "message": "et la suite ?"})  # écrire dedans : refusé
    assert r.status_code == 404
    assert official_session.scalars(select(AuditLog).where(AuditLog.type == "conversation_refusee")).first()
    _login(api, "agent_marches")  # la conversation de A est intacte
    assert api.get(f"/api/conversations/{cid}").json()["titre"].startswith("Un marché de travaux")


def test_visiteur_anonyme_refuse(api):
    api.post("/api/logout")
    assert api.get("/api/conversations").status_code == 401
    assert api.patch(f"/api/conversations/{uuid.uuid4()}", json={"titre": "x"}).status_code == 401
    assert api.delete(f"/api/conversations/{uuid.uuid4()}").status_code == 401


def test_renommer_rechercher_supprimer_et_audit(api, official_session):
    _login(api, "agent_marches")
    cid = _conv(api)
    assert api.patch(f"/api/conversations/{cid}", json={"titre": "Seuils travaux"}).status_code == 200
    assert [c["conversation_id"] for c in api.post("/api/conversations/recherche", json={"q": "seuils"}).json()] == [cid]
    assert cid in {c["conversation_id"] for c in api.post("/api/conversations/recherche", json={"q": "350 000"}).json()}  # contenu
    assert api.post("/api/conversations/recherche", json={"q": "introuvable-xyz"}).json() == []
    assert api.patch(f"/api/conversations/{cid}", json={"titre": ""}).status_code == 422
    assert api.delete(f"/api/conversations/{cid}").status_code == 200
    assert api.get(f"/api/conversations/{cid}").status_code == 404
    evts = set(official_session.scalars(select(AuditLog.type)))
    assert {"conversation_creee", "conversation_renommee", "conversation_supprimee"} <= evts


def test_conversation_rouverte_avec_contexte_apres_redemarrage(api, official_session):
    _login(api, "agent_marches")
    cid = _conv(api, "Un marché d'études informatiques de 150 000 DT relève-t-il de la procédure simplifiée ?")
    api.cookies.clear()  # « redémarrage » : sessions perdues, base conservée
    _login(api, "agent_marches")
    d = api.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in d["messages"]] == ["user", "assistant"]
    assert d["messages"][1]["donnees"]["affichage"]["reponse"]  # réponse complète pour l'affichage
    r = api.post("/api/chat", json={"conversation_id": cid, "message": "Et s'il fait exactement 200 000 DT ?"}).json()
    assert r["intention"] == "procedure_seuils"  # relance comprise grâce à l'historique du serveur


def test_s06_pas_de_depot_dans_la_conversation_d_un_autre_compte(api):
    _login(api, "agent_marches")
    cid = _conv(api)
    _login(api, "acheteur")
    r = api.post("/api/upload/discussion", files={"fichier": ("piege.csv", b"a,b\n1,2\n", "text/csv")}, data={"conversation_id": cid})
    assert r.status_code == 404
    _login(api, "agent_marches")
    assert api.get(f"/api/discussions/{cid}/fichiers").json() in ([], {"fichiers": []})
