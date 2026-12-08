"""CLI de démonstration. Étape 1 : affichage de la configuration."""

import typer
from rich.console import Console
from rich.table import Table

from core.config import get_settings

app = typer.Typer(help="Agent IA AFI : démonstration en terminal (données fictives).", no_args_is_help=True)
console = Console()


@app.command()
def info() -> None:
    """Affiche la configuration active (sans la clé)."""
    table = Table(title="Configuration Agent AFI")
    table.add_column("Paramètre")
    table.add_column("Valeur")
    for k, v in get_settings().public_view().items():
        table.add_row(k, str(v))
    console.print(table)


@app.command("init-db")
def init_db_cmd() -> None:
    """Crée les tables et charge les données FICTIVES (utilisateurs, marchés)."""
    from core.db import init_db, make_engine, make_session_factory
    from core.fixtures import load_fixtures

    engine = make_engine(get_settings().database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        load_fixtures(s)
        if get_settings().donnees_demo:
            from core.fixtures import load_demo

            load_demo(s)
            console.print("Jeu de démonstration enrichi chargé (DONNEES_DEMO=true).")
    console.print("Base initialisée.")


@app.command()
def ingest(complet: bool = typer.Option(True, help="Inclure la collecte HAICOP (manifest_collecte.yaml)")) -> None:
    """Indexe le référentiel documentaire (data/corpus/manifest.yaml, et la collecte par défaut)."""
    from core.db import make_engine, make_session_factory
    from rag.ingest import MANIFESTE_COLLECTE, MANIFESTE_PRINCIPAL, ingest_corpus

    noms = (MANIFESTE_PRINCIPAL, MANIFESTE_COLLECTE) if complet else (MANIFESTE_PRINCIPAL,)
    with make_session_factory(make_engine(get_settings().database_url))() as s:
        stats = ingest_corpus(s, manifestes=noms)
    console.print(f"Indexé : {stats['documents']} documents, {stats['passages']} passages.")


@app.command("importer-plan")
def importer_plan(fichier: str = typer.Argument("data/corpus/afi/plan_previsionnel_2026_maj_septembre.xlsx"),
                  version_plan: str = typer.Option("2026 mis à jour septembre 2026")) -> None:
    """Importe le plan prévisionnel annuel (Excel) dans la table plan_items (données internes AFI)."""
    from pathlib import Path

    from core.db import init_db, make_engine, make_session_factory
    from tools.markets.plan_import import load_plan

    engine = make_engine(get_settings().database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        stats = load_plan(s, Path(fichier), version_plan)
    console.print(f"Plan importé : {stats['lignes']} lignes, {stats['anomalies']} anomalie(s) de saisie signalée(s).")


@app.command("verifier-base")
def verifier_base() -> None:
    """Contrôles d'intégrité de la base (zéro erreur attendu) et statistiques."""
    from core.db import make_engine, make_session_factory
    from rag.integrite import verifier

    with make_session_factory(make_engine(get_settings().database_url))() as s:
        r = verifier(s)
    for c in r.controles:
        etat = "OK" if c.ok else ("ERREUR" if c.niveau == "erreur" else "à surveiller")
        console.print(f"[{etat}] {c.nom}" + ("" if c.ok else f" : {len(c.elements)} ({', '.join(c.elements[:3])}…)"))
    console.print(r.statistiques)
    raise typer.Exit(code=1 if r.erreurs else 0)


@app.command("creer-compte")
def creer_compte(identifiant: str = typer.Argument(..., help="Identifiant du compte (lettres, chiffres, _)"),
                 libelle: str = typer.Option(..., help="Libellé affiché"),
                 role: list[str] = typer.Option(..., help="Rôle (répéter l'option pour plusieurs rôles)"),
                 direction: list[str] = typer.Option(["*"], help="Direction visible (* = toutes)"),
                 niveau: str = typer.Option("interne", help="public | interne | confidentiel")) -> None:
    """Crée un compte (administrateur seulement, sur le poste du serveur) : pas d'inscription publique."""
    import re

    from core.db import init_db, make_engine, make_session_factory
    from core.models import Identifiant, User
    from security.audit import audit
    from security.auth import hash_password

    if not re.fullmatch(r"[a-z0-9_]{3,40}", identifiant):
        raise typer.BadParameter("identifiant : 3 à 40 caractères parmi a-z, 0-9, _")
    mdp = typer.prompt("Mot de passe (12 caractères minimum)", hide_input=True, confirmation_prompt=True)
    if len(mdp) < 12:
        raise typer.BadParameter("mot de passe trop court (12 caractères minimum)")
    engine = make_engine(get_settings().database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        if s.get(User, identifiant):
            raise typer.BadParameter(f"le compte {identifiant} existe déjà")
        s.add(User(id=identifiant, libelle=libelle, roles=list(role), directions=list(direction), niveau_confidentialite=niveau))
        s.flush()
        s.add(Identifiant(user_id=identifiant, empreinte=hash_password(mdp), cree_par="administrateur (CLI)"))
        audit(s, "compte_cree", user_id="administrateur", statut="ok", contenu={"compte": identifiant, "roles": list(role)})
        s.commit()
    console.print(f"Compte {identifiant} créé.")


@app.command()
def version() -> None:
    """Affiche la version."""
    console.print("agent-afi 0.1.0")


if __name__ == "__main__":
    app()
