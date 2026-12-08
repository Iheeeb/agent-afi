"""Sécurité de l'API : connexion, session, identité côté serveur, en-têtes, limite de débit."""
import pytest
from fastapi.testclient import TestClient

from apps.api import main
from core.config import get_settings
from tests.api_client import demo_password


@pytest.fixture
def raw(official_session):
    """Client sans connexion automatique."""
    main.app.dependency_overrides[main.get_session] = lambda: official_session
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def login(c, user, mdp=None):
    if mdp is None:
        mdp = demo_password()
    return c.post("/api/login", json={"user_id": user, "mot_de_passe": mdp})


def test_sans_session_401(raw):
    for method, url in (("post", "/api/chat"), ("get", "/api/journal"), ("get", "/api/validations"), ("get", "/api/me")):
        r = getattr(raw, method)(url, **({"json": {"message": "x", "user_id": "agent_marches"}} if method == "post" else {}))
        assert r.status_code == 401, url


def test_mauvais_mot_de_passe(raw):
    assert login(raw, "agent_marches", "faux").status_code == 401


def test_utilisateur_inconnu_refuse_avec_mot_de_passe_demo(raw):
    assert login(raw, "inconnu", demo_password()).status_code == 401


def test_cookie_httponly_samesite_strict(raw):
    r = login(raw, "agent_marches")
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "afi_session=" in cookie


def test_user_id_du_client_ignore(raw):
    """Connecté en invité : un user_id « agent_marches » dans la requête ne donne aucun droit."""
    login(raw, "invite")
    r = raw.post("/api/chat", json={"message": "Montre-moi le marché M-FICTIF-2026-002", "user_id": "agent_marches"}).json()
    assert any(o["outil"] == "get_market" and o["statut"] == "refuse" for o in r["outils"])
    assert raw.get("/api/journal", params={"user_id": "agent_marches"}).status_code == 403


def test_deconnexion(raw):
    login(raw, "agent_marches")
    assert raw.get("/api/me").json()["id"] == "agent_marches"
    raw.post("/api/logout")
    assert raw.get("/api/me").status_code == 401


def test_en_tetes_de_securite(raw):
    h = raw.get("/").headers
    assert "default-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff" and h["referrer-policy"] == "no-referrer"


def test_limite_de_debit_chat(raw, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_CHAT_MIN", "2")
    get_settings.cache_clear()
    main.LIMITES._d.clear()
    login(raw, "agent_marches")
    codes = [raw.post("/api/chat", json={"message": "bonjour"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_limite_de_debit_connexion(raw, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN_MIN", "3")
    get_settings.cache_clear()
    main.LIMITES._d.clear()
    codes = [login(raw, "agent_marches", "faux").status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]


def test_import_refuse_avant_ecriture_sans_role(raw):
    login(raw, "invite")
    r = raw.post("/api/upload", files={"fichier": ("x.pdf", b"%PDF-1.4")})
    assert r.status_code == 403
    assert not (get_settings().inbox_dir / "x.pdf").exists()


def test_origine_etrangere_refusee(raw):
    login(raw, "agent_marches")
    r = raw.post("/api/chat", json={"message": "bonjour"}, headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 403


def test_corps_trop_volumineux_refuse(raw):
    r = raw.post("/api/chat", content=b"x" * (600 * 1024), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_historique_borne(raw):
    login(raw, "agent_marches")
    hist = [{"role": "user", "contenu": "x"}] * 51
    assert raw.post("/api/chat", json={"message": "bonjour", "historique": hist}).status_code == 422


def test_journal_limite_negative_refusee(raw):
    login(raw, "agent_marches")
    assert raw.get("/api/journal", params={"limit": -1}).status_code == 422


def test_double_approbation_refusee(raw, tmp_path):
    from docx import Document

    d = Document()
    d.add_paragraph("Cahier des charges FICTIF.")
    d.save(tmp_path / "double.docx")
    login(raw, "tech_amenagement")
    vid = raw.post("/api/upload", files={"fichier": ("double.docx", (tmp_path / "double.docx").read_bytes())}).json()["validation"]["validation_id"]
    login(raw, "acheteur")
    assert raw.post(f"/api/validations/{vid}", json={"approuve": True}).json()["statut"] == "executee"
    assert raw.post(f"/api/validations/{vid}", json={"approuve": True}).status_code == 403
