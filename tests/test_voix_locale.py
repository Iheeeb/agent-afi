"""Voix locale (section C5) : tests automatisés sans téléchargement ni réseau (STT_PROVIDER=fake)."""

import io
import wave

import pytest
from fastapi.testclient import TestClient

from apps.api import main
from apps.api.routes_voix import reset_stt_cache
from core.config import get_settings
from core.models import AuditLog
from tests.api_client import demo_password


def _wav_bytes(seconds: float = 1.0, rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


@pytest.fixture
def raw(official_session, monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "fake")
    monkeypatch.setenv("STT_MAX_SECONDES", "30")
    reset_stt_cache()
    main.LIMITES._d.clear()
    main.app.dependency_overrides[main.get_session] = lambda: official_session
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()
    reset_stt_cache()


def _login(client: TestClient, user_id: str = "agent_marches") -> None:
    r = client.post("/api/login", json={"user_id": user_id, "mot_de_passe": demo_password()})
    assert r.status_code == 200, r.text


def test_voix_config_endpoint(raw):
    r = raw.get("/api/voix/config")
    assert r.status_code == 200
    assert r.json() == {"stt_provider": "fake", "max_secondes": 30}


def test_transcribe_refus_sans_session(raw):
    wav = _wav_bytes(1.0)
    for path in ("/api/transcribe", "/api/upload/voix"):
        r = raw.post(path, files={"fichier": ("q.wav", wav, "audio/wav")})
        assert r.status_code == 401


def test_transcribe_refus_en_mode_navigateur(raw, monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "navigateur")
    reset_stt_cache()
    _login(raw)
    r = raw.post("/api/transcribe", files={"fichier": ("q.wav", _wav_bytes(1.0), "audio/wav")})
    assert r.status_code == 400


def test_transcribe_refus_mauvais_type(raw):
    _login(raw)
    r_exe = raw.post("/api/transcribe", files={"fichier": ("bad.wav", b"MZ" + b"\x00" * 100, "audio/wav")})
    assert r_exe.status_code == 400
    r_txt = raw.post("/api/transcribe", files={"fichier": ("note.txt", b"bonjour " * 20, "text/plain")})
    assert r_txt.status_code == 400


def test_transcribe_refus_audio_trop_long(raw, monkeypatch):
    monkeypatch.setenv("STT_MAX_SECONDES", "3")
    reset_stt_cache()
    _login(raw)
    r = raw.post("/api/transcribe", files={"fichier": ("long.wav", _wav_bytes(4.0), "audio/wav")})
    assert r.status_code == 400
    assert "trop long" in r.json()["detail"].lower()


def test_transcribe_refus_audio_trop_gros(raw, monkeypatch):
    monkeypatch.setenv("STT_MAX_SECONDES", "1")
    reset_stt_cache()
    _login(raw)
    trop_gros = b"RIFF" + b"\x00" * (70 * 1024)
    r = raw.post("/api/upload/voix", files={"fichier": ("big.wav", trop_gros, "audio/wav")})
    assert r.status_code == 413


@pytest.mark.parametrize("mode,expected_lang", [
    ("auto", "fr"),
    ("fr_en", "fr"),
    ("tn_ar", "ar"),
])
def test_transcribe_fake_et_aucune_ecriture_disque(raw, official_session, tmp_path, monkeypatch, mode, expected_lang):
    inbox = tmp_path / "inbox"
    storage = tmp_path / "files"
    inbox.mkdir()
    storage.mkdir()
    monkeypatch.setenv("INBOX_DIR", str(inbox))
    monkeypatch.setenv("STORAGE_DIR", str(storage))
    get_settings.cache_clear()
    _login(raw)

    wav = _wav_bytes(1.5)
    r = raw.post("/api/transcribe", files={"fichier": ("q.wav", wav, "audio/wav")}, data={"mode": mode})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["texte"] and body["modele"] == "fake"
    assert body["langue_detectee"] == expected_lang
    assert body["duree_audio_s"] == pytest.approx(1.5, abs=0.05)

    # Aucun fichier audio écrit sur le disque
    assert list(inbox.iterdir()) == []
    assert list(storage.iterdir()) == []

    # Journal d'audit enregistré sans contenu audio
    log = official_session.query(AuditLog).filter_by(type="voix", outil="transcribe").order_by(AuditLog.id.desc()).first()
    assert log is not None
    assert log.user_id == "agent_marches"
    assert log.contenu["mode"] == mode
    assert log.contenu["langue"] == expected_lang
    assert "RIFF" not in str(log.contenu)
    get_settings.cache_clear()


def test_transcribe_limite_de_debit(raw, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_UPLOAD_MIN", "2")
    get_settings.cache_clear()
    main.LIMITES._d.clear()
    _login(raw)
    wav = _wav_bytes(0.5)
    codes = [raw.post("/api/transcribe", files={"fichier": ("q.wav", wav, "audio/wav")}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    get_settings.cache_clear()


def test_ui_francaise_langue_automatique(raw):
    """Remarque du jury : interface en français, pas de choix de langue (ni interface, ni dictée)."""
    html = raw.get("/v1").text  # ancienne interface, gardée en secours sur /v1
    assert 'id="saisie"' in html and 'dir="auto"' in html
    assert 'data-lang=' not in html and 'id="voixlang"' not in html and 'data-vmode=' not in html


def test_transcribe_mode_invalide_refuse(raw):
    _login(raw)
    r = raw.post("/api/transcribe", files={"fichier": ("q.wav", _wav_bytes(0.5), "audio/wav")}, data={"mode": "inconnu"})
    assert r.status_code == 400


def test_resolve_model_local_manquant():
    from fastapi import HTTPException
    from apps.api.voix_engine import resolve_model

    with pytest.raises(HTTPException) as exc:
        resolve_model("modeles/inexistant_int8")
    assert exc.value.status_code == 503


class _Seg:
    def __init__(self, text, lp):
        self.text, self.avg_logprob = text, lp


class _FauxWhisper:
    """Modèle factice : langue détectée, probabilité et confiance réglables."""

    def __init__(self, nom, lang="fr", prob=0.99, lp=-0.3):
        self.nom, self.lang, self.prob, self.lp, self.appels = nom, lang, prob, lp, 0

    def detect_language(self, audio, vad_filter=False):
        return self.lang, self.prob, []

    def transcribe(self, audio, language=None, task="transcribe", beam_size=1, vad_filter=True, initial_prompt=None, hotwords=None):
        self.appels += 1
        return iter([_Seg(f"texte {self.nom}", self.lp)]), type("I", (), {"language": language or self.lang})()


@pytest.mark.parametrize("lang,prob,lp_tn,lp_fr,attendu,appels_tn", [
    ("fr", 0.95, -0.2, -0.3, "turbo", 0),     # français sûr : turbo seul
    ("ar", 0.95, -0.9, -0.1, "tn", 1),        # arabe sûr : modèle tunisien seul
    ("ar", 0.55, -0.2, -0.6, "tn", 1),        # arabe même incertain (mêlé de français) : le tunisien seul (voix réelle du 29/11)
    ("pl", 0.47, -0.2, -0.6, "tn", 1),        # incertain non arabe (dictée mixte lue « pl ») : les deux, le tunisien gagne
    ("fr", 0.55, -0.8, -0.3, "turbo", 1),     # mixte : les deux, turbo l'emporte
])
def test_routage_automatique_de_la_voix(monkeypatch, lang, prob, lp_tn, lp_fr, attendu, appels_tn):
    np = pytest.importorskip("numpy")  # extra « voix » ou « ml »

    from apps.api import voix_engine

    turbo, tn = _FauxWhisper("turbo", lang, prob, lp_fr), _FauxWhisper("tn", lang, prob, lp_tn)
    monkeypatch.setattr(voix_engine, "get_whisper_model", lambda nom: tn if ("tn" in nom or "tunisian" in nom) else turbo)
    stt = voix_engine.VoixSettings(stt_provider="local", stt_modele_tn="modeles/whisper-tn-int8", stt_modele_fr_en="large-v3-turbo")
    texte, _, modele = voix_engine.run_local_stt(np.zeros(16000, dtype=np.float32), "auto", stt)
    assert texte == f"texte {attendu}" and tn.appels == appels_tn
    assert ("mixte" in modele) == (prob < voix_engine.SEUIL_DETECTION and lang != "ar")


def test_modele_tunisien_converti_sinon_repli(tmp_path, monkeypatch):
    from apps.api import voix_engine

    stt = voix_engine.VoixSettings(stt_provider="local", stt_modele_tn="modeles/absent-int8")
    assert voix_engine.modele_tn(stt) == stt.stt_modele_tn_repli
    monkeypatch.setattr(voix_engine, "ROOT_DIR", tmp_path)
    (tmp_path / "modeles" / "tn").mkdir(parents=True)
    assert voix_engine.modele_tn(voix_engine.VoixSettings(stt_modele_tn="modeles/tn")) == "modeles/tn"


@pytest.mark.parametrize("texte,langue", [  # transcriptions réelles du 29/11 (voix de Sifu)
    ("نحب نعرف ال délai متاع ال réception définitive", "tn"),
    ("الmarché هذا فيه pénalité de retard ولا لا", "tn"),
    ("ما هي اللجنة المختصة بفتح العروض", "ar"),
    ("عندي marché متاع أشغال بثلاثمية وخمسين ألف دينار ينجم يمشي بالإجراءات المبسطة", "tn"),
    ("el marché hedha fih pénalités de retard walla le ?", "arabizi"),
    ("contrôle le cahier des charges then list the missing documents", "fr"),
    ("What is the quorum of the bid opening committee?", "en"),
    ("Un marché de travaux de 350 000 dinars relève-t-il de la procédure simplifiée ?", "fr"),
])
def test_detection_de_langue_sur_phrases_dictees(texte, langue):
    from agents.orchestrator.chat import detect_lang

    assert detect_lang(texte) == langue
