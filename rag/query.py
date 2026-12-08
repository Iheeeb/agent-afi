"""Détection de langue et reformulation de la requête.

Le tunisien (lettres arabes ou latines) est reformulé en requêtes arabe ET française.
- `LexiconRewriter` : déterministe, sans réseau (tests) ; lexique de DÉMONSTRATION `rag/lexique_tunisien.yaml`.
- `LLMRewriter` : utilise le LLM configuré, avec repli sur le lexique ; contrôle de confidentialité (règle 10).
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from core.config import Settings, get_settings
from rag.text import WORD, is_arabic, normalize, tokens

LEXIQUE = Path(__file__).with_name("lexique_tunisien.yaml")
_STRUCTURED_IDENTIFIER = re.compile(
    r"(?<!\w)(?:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|"
    r"(?=[A-Za-z0-9][A-Za-z0-9._:/-]*\d)[A-Za-z0-9]+(?:[-_./:][A-Za-z0-9]+)+)(?!\w)",
    re.I,
)


def strip_structured_identifiers(text: str) -> str:
    return _STRUCTURED_IDENTIFIER.sub(" ", text)


@lru_cache
def lexique() -> dict:
    return yaml.safe_load(LEXIQUE.read_text(encoding="utf-8"))


@dataclass
class Query:
    original: str
    langue: str  # fr | ar | tn
    variantes: list[tuple[str, str]]  # (texte, langue cible)


def detect_language(text: str) -> str:
    lx = lexique()
    language_text = strip_structured_identifiers(text)
    normalized = normalize(language_text)
    words = set(WORD.findall(normalized))
    markers = {normalize(m) for m in lx["marqueurs_tunisiens"]}
    has_digit_letters = bool(re.search(r"[a-z][379][a-z]|\b[379][a-z]", normalized))
    if words & markers or (not is_arabic(language_text) and has_digit_letters):
        return "tn"
    return "ar" if is_arabic(language_text) else "fr"


class LexiconRewriter:
    def rewrite(self, text: str) -> Query:
        lang = detect_language(text)
        lx = lexique()["termes"]
        # Comparaison sur les racines : gère les préfixes arabes collés (بال، وال…) et les pluriels.
        qtok = set(tokens(text))
        fr_terms, ar_terms = [], []
        for entry in lx:
            if any(set(tokens(f)) and set(tokens(f)) <= qtok for f in entry["formes"]):
                fr_terms.append(entry["fr"])
                ar_terms.append(entry["ar"])
        digits = [w for w in WORD.findall(normalize(text)) if w.isdigit()]
        variantes: list[tuple[str, str]] = [(text, lang)]
        # Reformulation uniquement vers les AUTRES langues : une variante de même langue, pauvre, dilue le classement.
        if lang in ("tn", "ar") and fr_terms:
            fr = " ".join(fr_terms + digits)
            if fr.strip():
                variantes.append((fr, "fr"))
        if lang in ("tn", "fr") and ar_terms:
            ar = " ".join(ar_terms + digits)
            if ar.strip():
                variantes.append((ar, "ar"))
        return Query(text, lang, variantes)


class LLMRewriter:
    """Reformulation par le LLM ; repli sur le lexique en cas d'erreur."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.fallback = LexiconRewriter()

    def rewrite(self, text: str) -> Query:
        from core.llm import ensure_llm_may_receive, get_chat_model

        base = self.fallback.rewrite(text)
        try:
            ensure_llm_may_receive("interne", settings=self.settings)  # la question peut citer le plan ou un marché réel
            msg = get_chat_model(self.settings).invoke(
                "Reformule la question suivante (arabe, français ou tunisien) en une requête de recherche documentaire "
                "en français et une en arabe standard, vocabulaire des marchés publics tunisiens. Réponds UNIQUEMENT "
                'en JSON {"fr": "...", "ar": "..."}. Question : ' + text)
            data = json.loads(re.search(r"\{.*\}", str(msg.content), re.S).group(0))
            extra = [(data["fr"], "fr"), (data["ar"], "ar")]
            return Query(text, base.langue, [base.variantes[0]] + extra + base.variantes[1:])
        except Exception:
            return base


def get_rewriter(settings: Settings | None = None):
    s = settings or get_settings()
    return LexiconRewriter() if s.llm_provider == "fake" else LLMRewriter(s)
