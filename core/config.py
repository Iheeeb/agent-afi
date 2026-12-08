"""Configuration lue depuis les variables d'environnement (ou le fichier .env).

Aucun secret n'est écrit dans le dépôt : la clé LLM vient de LLM_API_KEY.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "dev"

    # Base de données (PostgreSQL + pgvector via docker compose).
    # 127.0.0.1 et non localhost : la base n'écoute que sur IPv4 (S-00) ; sous Windows, localhost essaie ::1 (60 s).
    database_url: str = "postgresql+psycopg://afi:afi@127.0.0.1:5432/afi"

    # LLM interchangeable. "fake" = faux LLM déterministe, sans réseau.
    llm_provider: str = "fake"
    llm_model: str = ""
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_temperature: float = 0.0
    # redaction (défaut, CP2) : le code route et calcule, le LLM rédige seulement la réponse ; agents : le LLM appelle
    # les sous-agents et les outils (jusqu'à 300 s par question avec le modèle local : réservé aux essais).
    llm_mode: str = "redaction"
    # Corpus FICTIF de démonstration (décret « v2 », FAQ et notes DG fictives) : tests seulement. Les pièces d'un marché
    # FICTIF (CCAP, rapport) restent visibles pour ce marché.
    rag_corpus_fictif: bool = False
    llm_timeout_s: float = 25.0  # au-delà : réponse déterministe affichée (mode secours)
    llm_max_tokens: int = 300
    # Niveaux de confidentialité autorisés vers le moteur LLM configuré (règle 10).
    # Niveaux : public, interne, confidentiel. Une donnée FICTIVE est autorisée si llm_allow_fictif.
    llm_allowed_confidentiality: list[str] = Field(default_factory=lambda: ["public"])
    llm_allow_fictif: bool = True
    # Mode hackathon : tout contenu saisi (questions, documents) est réputé FICTIF.
    donnees_fictives: bool = True
    # Jeu de démonstration enrichi (data/fixtures/demo) : marchés, relevés, décomptes, demandes. Jamais dans les tests.
    donnees_demo: bool = False

    # RAG : "fake" pour les tests, "bge" pour BGE-M3 / bge-reranker-v2-m3.
    embedding_provider: str = "fake"
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    reranker_provider: str = "fake"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    # Stockage des fichiers importés et exportés.
    storage_dir: Path = ROOT_DIR / "var" / "files"
    # Boîte de dépôt : seul dossier depuis lequel import_file peut lire (pas de chemin arbitraire).
    inbox_dir: Path = ROOT_DIR / "var" / "inbox"
    max_import_mo: int = 20
    # Sécurité de l'API : limites par minute et par utilisateur connecté ; cookie Secure derrière HTTPS uniquement.
    rate_limit_chat_min: int = 30
    rate_limit_upload_min: int = 10
    rate_limit_login_min: int = 10
    session_cookie_secure: bool = False

    @field_validator("llm_api_key", "llm_base_url", mode="before")
    @classmethod
    def _empty_is_none(cls, v):
        """Une variable vide dans .env vaut « absente »."""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v

    def public_view(self) -> dict:
        """Configuration affichable : jamais la clé."""
        data = self.model_dump(exclude={"llm_api_key"})
        data["llm_api_key"] = "définie" if self.llm_api_key else "absente"
        data["storage_dir"] = str(self.storage_dir)
        data["inbox_dir"] = str(self.inbox_dir)
        return data


@lru_cache
def get_settings() -> Settings:
    return Settings()
