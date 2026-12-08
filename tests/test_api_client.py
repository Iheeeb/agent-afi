import pytest
from fastapi import FastAPI

from tests import api_client


@pytest.mark.parametrize("password", [None, ""])
def test_missing_demo_password_is_reported_when_login_is_needed(monkeypatch, password):
    if password is None:
        monkeypatch.delenv("AFI_DEMO_MDP", raising=False)
    else:
        monkeypatch.setenv("AFI_DEMO_MDP", password)
    app = FastAPI()
    app.get("/public")(lambda: {"ok": True})
    client = api_client.LoginClient(app)

    assert client.get("/public").json() == {"ok": True}
    with pytest.raises(pytest.skip.Exception, match="AFI_DEMO_MDP"):
        client.get("/private", params={"user_id": "agent_marches"})


@pytest.mark.parametrize("password", [None, ""])
def test_missing_demo_password_helper_skips_clearly(monkeypatch, password):
    if password is None:
        monkeypatch.delenv("AFI_DEMO_MDP", raising=False)
    else:
        monkeypatch.setenv("AFI_DEMO_MDP", password)

    with pytest.raises(pytest.skip.Exception, match="AFI_DEMO_MDP"):
        api_client.demo_password()
