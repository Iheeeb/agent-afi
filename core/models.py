"""Tables du core. Toutes les données de marché de ce dépôt sont FICTIVES."""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, Index, JSON, Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    libelle: Mapped[str] = mapped_column(String(200))
    roles: Mapped[list[str]] = mapped_column(JSON, default=list)
    # Directions dont l'utilisateur voit les marchés ; "*" = toutes.
    directions: Mapped[list[str]] = mapped_column(JSON, default=list)
    niveau_confidentialite: Mapped[str] = mapped_column(String(20), default="public")
    actif: Mapped[bool] = mapped_column(Boolean, default=True)


class Identifiant(Base):
    """Empreinte du mot de passe d'un compte (scrypt, security/auth.py) : table privée, jamais exposée par l'API.

    Comptes créés par l'administrateur seulement (fixtures FICTIVES ou `afi creer-compte`) : pas d'inscription publique.
    """

    __tablename__ = "identifiants"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    empreinte: Mapped[str] = mapped_column(String(200))
    cree_par: Mapped[str] = mapped_column(String(64), default="fixtures")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Market(Base):
    __tablename__ = "markets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    objet: Mapped[str] = mapped_column(Text)
    nature: Mapped[str | None] = mapped_column(String(40))  # travaux | etudes | fournitures_biens | services
    secteur: Mapped[str | None] = mapped_column(String(40))  # tic | autre
    montant_estime_ttc: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    procedure: Mapped[str | None] = mapped_column(String(40))  # décidée par l'humain, jamais par l'agent
    phase: Mapped[str] = mapped_column(String(40))
    direction: Mapped[str] = mapped_column(String(64))
    confidentialite: Mapped[str] = mapped_column(String(20), default="interne")
    date_limite_offres: Mapped[date | None] = mapped_column(Date)
    # Données contractuelles FICTIVES (délai, formule de pénalités, méthodologie publiée, dates...).
    contrat: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    fictif: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


class MarketEvent(Base):
    """Journal des événements d'un marché (avec pièce justificative)."""

    __tablename__ = "market_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"))
    type: Mapped[str] = mapped_column(String(60))
    date_evenement: Mapped[date] = mapped_column(Date)
    piece: Mapped[str] = mapped_column(String(300))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    saisi_par: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MarketProgressRecord(Base):
    """Relevé physique déclaré, conservé sans écraser les observations précédentes."""

    __tablename__ = "market_progress_records"
    __table_args__ = (
        CheckConstraint("avancement_pct >= 0 AND avancement_pct <= 100", name="ck_market_progress_pct"),
        CheckConstraint(
            "(corrects_id IS NULL AND correction_reason IS NULL) OR "
            "(corrects_id IS NOT NULL AND correction_reason IS NOT NULL)",
            name="ck_market_progress_correction_pair",
        ),
        Index("uq_market_progress_corrects_id", "corrects_id", unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    date_releve: Mapped[date] = mapped_column(Date)
    avancement_pct: Mapped[Decimal] = mapped_column(Numeric)
    reference_document_id: Mapped[int | None] = mapped_column(ForeignKey("imported_files.id"), nullable=True)
    source_information: Mapped[str] = mapped_column(Text)
    author_information: Mapped[str | None] = mapped_column(String(200), nullable=True)
    saisi_par: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verification_status: Mapped[str] = mapped_column(String(32), default="declare_non_verifie")
    corrects_id: Mapped[int | None] = mapped_column(ForeignKey("market_progress_records.id"), nullable=True)
    correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditLog(Base):
    """Journal d'audit en ajout seul, chaîné par empreintes (voir security/audit.py)."""

    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    user_id: Mapped[str | None] = mapped_column(String(64))
    agent: Mapped[str | None] = mapped_column(String(40))
    type: Mapped[str] = mapped_column(String(40))  # appel_outil, validation, question, reponse, refus...
    outil: Mapped[str | None] = mapped_column(String(80))
    statut: Mapped[str | None] = mapped_column(String(40))
    contenu: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    hash_precedent: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class Validation(Base):
    """Demande de validation humaine d'un appel N2, liée aux paramètres exacts."""

    __tablename__ = "validations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    outil: Mapped[str] = mapped_column(String(80))
    agent: Mapped[str] = mapped_column(String(40))
    parametres: Mapped[dict[str, Any]] = mapped_column(JSON)
    empreinte_parametres: Mapped[str] = mapped_column(String(64))
    apercu: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    roles_validateurs: Mapped[list[str]] = mapped_column(JSON, default=list)
    demande_par: Mapped[str] = mapped_column(String(64))
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")  # en_attente|approuvee|rejetee|executee
    decide_par: Mapped[str | None] = mapped_column(String(64))
    motif: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Decision(Base):
    """Décision HUMAINE enregistrée (l'agent ne décide jamais) avec auteur et preuve."""

    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"))
    type_decision: Mapped[str] = mapped_column(String(40))
    auteur_id: Mapped[str] = mapped_column(String(64))
    date_decision: Mapped[date] = mapped_column(Date)
    preuve_reference: Mapped[str] = mapped_column(String(300))
    preuve_empreinte: Mapped[str | None] = mapped_column(String(64))
    enregistre_par: Mapped[str] = mapped_column(String(64))
    validation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class HumanRequest(Base):
    """Demande adressée à une personne habilitée (request_validation)."""

    __tablename__ = "human_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str | None] = mapped_column(String(64))
    destinataire_role: Mapped[str] = mapped_column(String(40))
    objet: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")
    cree_par: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Completeness(Base):
    """Constat HUMAIN, daté, de la complétude d'un dossier, avec la liste des pièces."""

    __tablename__ = "completeness"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"))
    objet: Mapped[str] = mapped_column(String(60))
    date_constat: Mapped[date] = mapped_column(Date)
    pieces: Mapped[list[str]] = mapped_column(JSON)
    constate_par: Mapped[str] = mapped_column(String(64))
    validation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Suspension(Base):
    """Suspension ou prorogation d'un délai, sur pièce datée et validée (apply_suspension, N2)."""

    __tablename__ = "suspensions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"))
    code_delai: Mapped[str] = mapped_column(String(10))
    type: Mapped[str] = mapped_column(String(20))  # suspension | prorogation
    date_debut: Mapped[date | None] = mapped_column(Date)
    date_fin: Mapped[date | None] = mapped_column(Date)
    jours: Mapped[int | None] = mapped_column(Integer)
    piece: Mapped[str] = mapped_column(String(300))
    date_piece: Mapped[date] = mapped_column(Date)
    saisi_par: Mapped[str] = mapped_column(String(64))
    validation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RuleActivation(Base):
    """Activation d'une règle interne (ex. D15) sur la base d'une note DG validée."""

    __tablename__ = "rule_activations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code_regle: Mapped[str] = mapped_column(String(20))
    note_reference: Mapped[str] = mapped_column(String(200))
    note_date: Mapped[date] = mapped_column(Date)
    point_depart: Mapped[str] = mapped_column(Text)
    service_responsable: Mapped[str] = mapped_column(String(200))
    suspensions: Mapped[str] = mapped_column(Text)
    active_par: Mapped[str] = mapped_column(String(64))
    validation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DeadlineComputation(Base):
    """Historique des échéances calculées : jamais supprimé ; un recalcul remplace sans effacer."""

    __tablename__ = "deadline_computations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"))
    code_delai: Mapped[str] = mapped_column(String(10))
    statut: Mapped[str] = mapped_column(String(30))
    echeance: Mapped[date | None] = mapped_column(Date)
    date_calcul: Mapped[date] = mapped_column(Date)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON)
    calcule_par: Mapped[str] = mapped_column(String(64))
    remplace_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ============================================================================ RAG
from sqlalchemy.types import TypeDecorator  # noqa: E402


class EmbeddingType(TypeDecorator):
    """Vecteur : pgvector sur PostgreSQL, JSON ailleurs (tests SQLite)."""

    impl = JSON
    cache_ok = True

    class comparator_factory(TypeDecorator.Comparator):  # le TypeDecorator masque le comparateur de pgvector
        def cosine_distance(self, other):
            from sqlalchemy import Float

            return self.op("<=>", return_type=Float)(other)

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import Vector

            from core.config import get_settings

            return dialect.type_descriptor(Vector(get_settings().embedding_dim))
        return dialect.type_descriptor(JSON())


class Document(Base):
    """Document du référentiel, avec son empreinte et ses métadonnées (manifeste)."""

    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(200), primary_key=True)
    fichier: Mapped[str] = mapped_column(String(300))
    empreinte: Mapped[str] = mapped_column(String(64))
    meta: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Chunk(Base):
    """Passage indexé (article, paire question-réponse, section, tableau avec en-têtes)."""

    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(240), primary_key=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    # Même texte en plusieurs versions (JORT, consolidée…) : même « œuvre ». Sert à dédoublonner les résultats.
    oeuvre: Mapped[str] = mapped_column(String(200))
    type_source: Mapped[str] = mapped_column(String(40))
    rang: Mapped[int] = mapped_column(Integer)
    intitule: Mapped[str] = mapped_column(Text)
    reference: Mapped[str] = mapped_column(String(200))
    organisme: Mapped[str | None] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # article | qa | section | table
    article: Mapped[str | None] = mapped_column(String(40))
    page: Mapped[int | None] = mapped_column(Integer)
    langue: Mapped[str] = mapped_column(String(5))
    ts_config: Mapped[str] = mapped_column(String(20))
    version: Mapped[str] = mapped_column(String(80))
    date_effet: Mapped[date | None] = mapped_column(Date)
    date_effet_certaine: Mapped[bool] = mapped_column(Boolean, default=True)
    date_fin: Mapped[date | None] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(30))
    lien: Mapped[str] = mapped_column(Text)  # liens du portail : arabe encodé en URL, souvent > 300 caractères
    confidentialite: Mapped[str] = mapped_column(String(20))
    marche_id: Mapped[str | None] = mapped_column(String(64))
    fictif: Mapped[bool] = mapped_column(Boolean, default=True)
    qa_statut: Mapped[str | None] = mapped_column(String(20))  # repondue | sans_reponse
    assertions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # Liens de modification : « modifié par … » (texte de base) ou « modifie … » (texte modificatif).
    modifications: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    texte: Mapped[str] = mapped_column(Text)
    texte_norm: Mapped[str] = mapped_column(Text)


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"
    chunk_id: Mapped[str] = mapped_column(ForeignKey("chunks.id"), primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(EmbeddingType)


class RagSearch(Base):
    """Trace d'une recherche : sert de vérité côté serveur pour verify_citations."""

    __tablename__ = "rag_searches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text)
    filtres: Mapped[dict[str, Any]] = mapped_column(JSON)
    chunk_ids: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ============================================================================ Fichiers
class ImportedFile(Base):
    """Fichier importé : original conservé intact, empreinte, texte extrait (DONNÉE, jamais instruction)."""

    __tablename__ = "imported_files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str | None] = mapped_column(ForeignKey("markets.id"))
    nom: Mapped[str] = mapped_column(String(300))
    format: Mapped[str] = mapped_column(String(10))
    type_document: Mapped[str] = mapped_column(String(60))
    empreinte: Mapped[str] = mapped_column(String(64))
    chemin_original: Mapped[str] = mapped_column(String(500))
    taille: Mapped[int] = mapped_column(Integer)
    confidentialite: Mapped[str] = mapped_column(String(20))
    texte: Mapped[str] = mapped_column(Text)
    pages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    ocr_requis: Mapped[bool] = mapped_column(Boolean, default=False)
    instructions_suspectes: Mapped[list[str]] = mapped_column(JSON, default=list)
    importe_par: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GeneratedDocument(Base):
    """Projet de document généré (toujours « Projet à valider »)."""

    __tablename__ = "generated_documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str | None] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(40))
    contenu: Mapped[dict[str, Any]] = mapped_column(JSON)
    cree_par: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ============================================================================ Programmation (plan prévisionnel)
class PlanItem(Base):
    """Ligne du plan prévisionnel annuel des achats de l'AFI (données RÉELLES, confidentialité interne).

    Les valeurs sont conservées telles que saisies (`brut`) ; les champs normalisés valent None si la saisie est
    ambiguë, et chaque anomalie de saisie est listée dans `anomalies` (jamais corrigée en silence).
    """

    __tablename__ = "plan_items"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    annee: Mapped[int] = mapped_column(Integer)
    version_plan: Mapped[str] = mapped_column(String(80))
    categorie: Mapped[str] = mapped_column(String(30))  # appel_offres | consultation
    numero: Mapped[int] = mapped_column(Integer)
    objet: Mapped[str] = mapped_column(Text)
    cout_estime_kdt: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    delai_execution_jours: Mapped[int | None] = mapped_column(Integer)
    mode_passation: Mapped[str | None] = mapped_column(String(80))
    procedure: Mapped[str | None] = mapped_column(String(80))
    financement: Mapped[str | None] = mapped_column(String(120))
    jalons: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # {jalon: {"brut": ..., "mois": "2026-03"}}
    brut: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    anomalies: Mapped[list[str]] = mapped_column(JSON, default=list)
    confidentialite: Mapped[str] = mapped_column(String(20), default="interne")
    source_fichier: Mapped[str] = mapped_column(String(300))
    source_empreinte: Mapped[str] = mapped_column(String(64))


# ============================================================================ Fichiers de discussion et fichiers générés
class ConversationFile(Base):
    """Fichier joint à UNE discussion (jamais versé au référentiel) ; lisible par son seul propriétaire."""

    __tablename__ = "conversation_files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(String(80), index=True)
    user_id: Mapped[str] = mapped_column(String(64))
    nom: Mapped[str] = mapped_column(String(300))
    format: Mapped[str] = mapped_column(String(10))
    empreinte: Mapped[str] = mapped_column(String(64))
    taille: Mapped[int] = mapped_column(Integer)
    texte: Mapped[str] = mapped_column(Text)
    pages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    tableaux: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    ocr_requis: Mapped[bool] = mapped_column(Boolean, default=False)
    avertissements: Mapped[list[str]] = mapped_column(JSON, default=list)
    instructions_suspectes: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GeneratedFile(Base):
    """Fichier produit à la demande (export d'un jeu de données) : téléchargeable par son seul demandeur."""

    __tablename__ = "generated_files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64))
    jeu: Mapped[str] = mapped_column(String(60))
    format: Mapped[str] = mapped_column(String(10))
    nom: Mapped[str] = mapped_column(String(200))
    filtres: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    chemin: Mapped[str] = mapped_column(String(500))
    empreinte: Mapped[str] = mapped_column(String(64))
    lignes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ============================================================================ Mémoire des conversations
class Conversation(Base):
    """Conversation conservée côté serveur (source de vérité de l'historique), propre à un utilisateur."""

    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    titre: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConversationMessage(Base):
    """Un tour de conversation ; pour l'assistant, les faits structurés (sources, outils, refus) sont gardés."""

    __tablename__ = "conversation_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant
    contenu: Mapped[str] = mapped_column(Text)
    donnees: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ============================================================================ Exécution : décomptes et paiements
class PaymentEvent(Base):
    """Étape de traitement d'un décompte (suivi seulement : l'agent ne paie ni n'ordonnance jamais)."""

    __tablename__ = "payment_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    decompte: Mapped[str] = mapped_column(String(60))
    etape: Mapped[str] = mapped_column(String(30))  # terme_ou_demande | livraison | constatation | motifs_notifies | regularisation | mandatement | ordre_paiement_recu | paiement
    date_etape: Mapped[date] = mapped_column(Date)
    montant: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    piece: Mapped[str] = mapped_column(String(300))
    saisi_par: Mapped[str] = mapped_column(String(64))
    validation_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ErrorReport(Base):
    """Signalement d'une réponse erronée : jamais supprimé ; correction validée par un administrateur juridique."""

    __tablename__ = "error_reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    signale_par: Mapped[str] = mapped_column(String(64))
    conversation_id: Mapped[str | None] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text, default="")
    reponse: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text)
    correction_proposee: Mapped[str | None] = mapped_column(Text)
    audit_ref: Mapped[int | None] = mapped_column(Integer)
    statut: Mapped[str] = mapped_column(String(20), default="ouvert")
    historique: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
