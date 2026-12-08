"""Client de test de l'API : se connecte par /api/login (comptes FICTIFS) avant une requête qui porte un user_id.

Le serveur ignore ce user_id (l'identité vient du cookie de session) : il sert seulement à dire au test
« agir en tant que ». La connexion passe par le vrai point d'entrée, mot de passe compris.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def demo_password() -> str:
    password = os.environ.get("AFI_DEMO_MDP")
    if not password:
        pytest.skip("AFI_DEMO_MDP absent ou vide; authentification des comptes fictifs non configurée.")
    return password


class LoginClient(TestClient):
    utilisateur: str | None = None

    def request(self, method, url, **kw):
        uid = next((src.get("user_id") for src in (kw.get("json"), kw.get("data"), kw.get("params"))
                    if isinstance(src, dict) and src.get("user_id")), None)
        if uid and uid != self.utilisateur and not str(url).endswith("/api/login"):
            self.cookies.clear()
            ok = super().request("POST", "/api/login", json={"user_id": uid, "mot_de_passe": demo_password()})
            self.utilisateur = uid if ok.status_code == 200 else None
        return super().request(method, url, **kw)
