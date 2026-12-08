from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from agents.orchestrator.chat import ChatEngine, ChatIn
from core.models import ImportedFile, MarketEvent, MarketProgressRecord, Market, Suspension
from security.guard import CallContext, approve_validation
from tools.registry import build_registry

MARKET_ID = "M-FICTIF-2025-003"
OTHER_MARKET_ID = "M-FICTIF-2026-002"
REGISTRY = build_registry()


@pytest.fixture
def call(session, principal):
    return lambda tool, params, user="agent_marches", agent="execution", validation_id=None: REGISTRY.call(
        CallContext(session, principal(user), agent), tool, params, validation_id
    )


def _params(**overrides):
    params = {
        "marche_id": MARKET_ID,
        "date_releve": "2025-07-01",
        "avancement_pct": "40",
        "source_information": "Rapport de chantier FICTIF",
        "author_information": "Équipe FICTIVE",
    }
    return {**params, **overrides}


def _approved_record(call, session, principal, params):
    pending = call("record_physical_progress", params)
    assert pending.statut == "validation_requise"
    assert pending.apercu["verification_status"] == "declare_non_verifie"
    approve_validation(session, principal("financier"), pending.validation_id, approuve=True, motif="Validation FICTIVE")
    return call("record_physical_progress", params, validation_id=pending.validation_id)


def _set_d07_source(session, source):
    market = session.get(Market, MARKET_ID)
    duration = dict(market.contrat["delai_execution"])
    duration["source"] = source
    market.contrat = {**market.contrat, "delai_execution": duration}
    session.flush()


def _imported_file(session, market_id):
    file = ImportedFile(
        market_id=market_id,
        nom="rapport-FICTIF.pdf",
        format="pdf",
        type_document="rapport_chantier",
        empreinte="a" * 64,
        chemin_original="fictif/rapport-FICTIF.pdf",
        taille=10,
        confidentialite="interne",
        texte="Contenu FICTIF",
        importe_par="agent_marches",
    )
    session.add(file)
    session.commit()
    return file


def test_record_requires_n2_and_server_identity_and_never_verifies(call, session, principal):
    params = _params(saisi_par="identite-fournie-par-le-client")
    pending = call("record_physical_progress", params)

    assert pending.statut == "validation_requise"
    assert pending.apercu["saisi_par"] == "agent_marches"
    assert session.query(MarketProgressRecord).count() == 0

    approve_validation(session, principal("financier"), pending.validation_id, approuve=True, motif="Validation FICTIVE")
    stored = call("record_physical_progress", params, validation_id=pending.validation_id)

    assert stored.statut == "ok"
    record = session.query(MarketProgressRecord).one()
    assert record.saisi_par == "agent_marches"
    assert record.verification_status == "declare_non_verifie"
    assert stored.donnees["verification_label"] == "Déclaré / non vérifié"


@pytest.mark.parametrize("value", ["0", "100"])
def test_progress_boundaries_are_accepted(call, session, principal, value):
    result = _approved_record(call, session, principal, _params(avancement_pct=value))

    assert result.statut == "ok"
    assert Decimal(str(result.donnees["avancement_pct"])) == Decimal(value)


@pytest.mark.parametrize("value", ["-0.01", "100.01", "NaN", "Infinity"])
def test_invalid_progress_values_are_rejected_without_validation(call, session, value):
    result = call("record_physical_progress", _params(avancement_pct=value))

    assert result.statut == "erreur"
    assert session.query(MarketProgressRecord).count() == 0


def test_chronological_history_and_explicit_missing_information(call, session, principal):
    _approved_record(call, session, principal, _params(date_releve="2025-08-01", avancement_pct="60"))
    _approved_record(call, session, principal, _params(date_releve="2025-07-01", avancement_pct="40",
                                                      author_information=None))

    result = call("list_physical_progress", {"marche_id": MARKET_ID})

    assert result.statut == "ok"
    entries = result.donnees["releves"]
    assert [entry["date_releve"] for entry in entries] == ["2025-07-01", "2025-08-01"]
    assert any("Auteur de l'information non renseigné" in item for item in entries[0]["informations_manquantes"])
    assert any("Aucun justificatif" in item for item in entries[0]["informations_manquantes"])
    assert "aucune qualification de retard" in result.donnees["message"]
    assert "pénalité n'est produite" in result.donnees["message"]
    assert not {"pourcentage_delai_ecoule", "penalites"} & entries[0].keys()


def test_evolution_reports_changes_gaps_and_descriptive_d07_comparison(call, session, principal):
    _set_d07_source(session, "CCAP art. 8")
    _approved_record(call, session, principal, _params(date_releve="2025-07-01", avancement_pct="40"))
    _approved_record(call, session, principal, _params(date_releve="2025-08-01", avancement_pct="60"))

    result = call("list_physical_progress", {"marche_id": MARKET_ID})
    evolution = result.donnees["evolution"]

    assert result.statut == "ok"
    assert Decimal(str(evolution["variation_globale_pct_points"])) == Decimal("20.00")
    assert len(evolution["changements"]) == 1
    change = evolution["changements"][0]
    assert change["jours_sans_nouveau_releve"] == 31
    assert Decimal(str(change["variation_pct_points"])) == Decimal("20.00")
    first, second = evolution["points"]
    assert Decimal(str(first["temps_ecoule_pct"])) == Decimal("16.1")
    assert Decimal(str(first["ecart_avancement_temps_pct_points"])) == Decimal("23.90")
    assert first["calcul_technique_possible"] is True
    assert first["fiabilite_source"] == "non_verifiee"
    assert Decimal(str(second["temps_ecoule_pct"])) == Decimal("33.3")
    assert first["verification_status"] == "declare_non_verifie"
    assert first["verification_label"] == "Déclaré / non vérifié"
    assert first["source_information"] == "Rapport de chantier FICTIF"
    assert first["author_information"] == "Équipe FICTIVE"
    assert first["created_at"]
    assert "aucune qualification de retard" in result.donnees["message"]


def test_validated_prorogation_is_included_in_d07_comparison(call, session, principal):
    _set_d07_source(session, "CCAP art. 8")
    session.add(Suspension(
        market_id=MARKET_ID,
        code_delai="D07",
        type="prorogation",
        jours=15,
        piece="Avenant FICTIF",
        date_piece=date(2025, 7, 15),
        saisi_par="agent_marches",
    ))
    session.flush()
    _approved_record(call, session, principal, _params(date_releve="2025-08-01", avancement_pct="60"))

    result = call("list_physical_progress", {"marche_id": MARKET_ID})
    point = result.donnees["evolution"]["points"][0]

    assert Decimal(str(point["temps_ecoule_pct"])) == Decimal("30.8")
    assert point["d07_echeance"] == "2025-12-14"
    assert point["ajustements_d07"] == ["Prorogation du 2025-07-15 : 15 unité(s) ajoutée(s)."]


def test_fictitious_contract_source_blocks_d07_comparison(call, session, principal):
    _approved_record(call, session, principal, _params())

    point = call("list_physical_progress", {"marche_id": MARKET_ID}).donnees["evolution"]["points"][0]

    assert point["calcul_technique_possible"] is True
    assert point["fiabilite_source"] == "fictive"
    assert point["temps_ecoule_pct"] is None
    assert "explicitement fictive" in point["motif_comparaison_indisponible"]


def test_fictitious_calendar_blocks_calendar_day_deadline_report(call, session, principal):
    _set_d07_source(session, "CCAP art. 8")
    market = session.get(Market, MARKET_ID)
    duration = dict(market.contrat["delai_execution"])
    duration["unite"] = "jours_calendaires"
    duration["report_jour_non_ouvrable"] = True
    market.contrat = {**market.contrat, "delai_execution": duration}
    session.flush()
    _approved_record(call, session, principal, _params())

    point = call("list_physical_progress", {"marche_id": MARKET_ID}).donnees["evolution"]["points"][0]

    assert point["calcul_technique_possible"] is True
    assert point["temps_ecoule_pct"] is None
    assert "calendrier marqué FICTIF" in point["motif_comparaison_indisponible"]
    assert "report de l'échéance D07" in point["motif_comparaison_indisponible"]


def test_d07_comparison_is_not_calculated_when_contract_data_is_missing(call, session, principal):
    _approved_record(call, session, principal, _params())
    market = session.get(Market, MARKET_ID)
    market.contrat = {**market.contrat, "delai_execution": None}
    session.flush()

    result = call("list_physical_progress", {"marche_id": MARKET_ID})
    point = result.donnees["evolution"]["points"][0]

    assert point["temps_ecoule_pct"] is None
    assert "délai contractuel D07 absent" in point["motif_comparaison_indisponible"]


def test_d07_comparison_is_not_calculated_for_unconfirmed_suspension_mode(call, session, principal):
    session.add(Suspension(
        market_id=MARKET_ID,
        code_delai="D07",
        type="suspension",
        date_debut=date(2025, 7, 10),
        date_fin=date(2025, 7, 15),
        piece="Ordre de suspension FICTIF",
        date_piece=date(2025, 7, 10),
        saisi_par="agent_marches",
    ))
    session.flush()
    _approved_record(call, session, principal, _params(date_releve="2025-07-20"))

    result = call("list_physical_progress", {"marche_id": MARKET_ID})
    point = result.donnees["evolution"]["points"][0]

    assert point["temps_ecoule_pct"] is None
    assert "mode_suspension" in point["motif_comparaison_indisponible"]


def test_physical_evolution_request_uses_persisted_history(session, principal):
    call = lambda tool, params, user="agent_marches", agent="execution", validation_id=None: REGISTRY.call(
        CallContext(session, principal(user), agent), tool, params, validation_id
    )
    _approved_record(call, session, principal, _params(date_releve="2025-07-01", avancement_pct="40"))
    _approved_record(call, session, principal, _params(date_releve="2025-08-01", avancement_pct="60"))
    engine = ChatEngine(REGISTRY)

    out = engine.answer(
        session,
        principal("agent_marches"),
        ChatIn(message=f"Analyse l'évolution des relevés d'avancement physique du marché {MARKET_ID}; "
                       "le texte mentionne aussi 40 % et 65 %."),
    )

    assert out.intention == "historique_avancement_physique"
    assert len(out.suivi_physique["points"]) == 2
    assert "Comparaison descriptive au délai D07" in out.reponse
    assert "projection" not in out.reponse.lower()
    assert "65 %" not in out.reponse
    assert not out.calculs
    assert "recommand" not in out.reponse.lower()


def test_correction_appends_and_preserves_previous_record(call, session, principal):
    original = _approved_record(call, session, principal, _params())
    correction = _approved_record(
        call, session, principal,
        _params(date_releve="2025-07-01", avancement_pct="42", corrects_id=original.donnees["record_id"],
                correction_reason="Correction FICTIVE d'une valeur mal saisie"),
    )

    records = session.query(MarketProgressRecord).order_by(MarketProgressRecord.id).all()

    assert len(records) == 2
    assert records[0].avancement_pct == Decimal("40")
    assert records[1].avancement_pct == Decimal("42")
    assert records[1].corrects_id == records[0].id
    assert correction.donnees["correction_reason"].startswith("Correction FICTIVE")
    history = call("list_physical_progress", {"marche_id": MARKET_ID})
    evolution = history.donnees["evolution"]
    assert len(history.donnees["releves"]) == 2
    assert history.donnees["releves"][0]["remplace_par_id"] == records[1].id
    assert [point["record_id"] for point in evolution["points"]] == [records[1].id]
    assert evolution["variation_globale_pct_points"] is None


def test_successive_corrections_keep_only_the_latest_record_current(call, session, principal):
    original = _approved_record(call, session, principal, _params())
    correction = _approved_record(
        call, session, principal,
        _params(avancement_pct="42", corrects_id=original.donnees["record_id"],
                correction_reason="Première correction FICTIVE"),
    )
    latest = _approved_record(
        call, session, principal,
        _params(avancement_pct="43", corrects_id=correction.donnees["record_id"],
                correction_reason="Correction successive FICTIVE"),
    )

    history = call("list_physical_progress", {"marche_id": MARKET_ID})
    entries = history.donnees["releves"]
    points = history.donnees["evolution"]["points"]

    assert len(entries) == 3
    assert [entry["record_id"] for entry in entries] == [
        original.donnees["record_id"], correction.donnees["record_id"], latest.donnees["record_id"],
    ]
    assert [point["record_id"] for point in points] == [latest.donnees["record_id"]]
    assert entries[0]["remplace_par_id"] == correction.donnees["record_id"]
    assert entries[1]["remplace_par_id"] == latest.donnees["record_id"]


def test_concurrent_corrections_cannot_create_a_branch(call, session, principal):
    original = _approved_record(call, session, principal, _params())
    corrections = [
        _params(avancement_pct=value, corrects_id=original.donnees["record_id"],
                correction_reason=f"Correction concurrente FICTIVE {value}")
        for value in ("42", "43")
    ]
    pending = [call("record_physical_progress", params) for params in corrections]
    assert all(result.statut == "validation_requise" for result in pending)

    approve_validation(session, principal("financier"), pending[0].validation_id, approuve=True, motif="Validation FICTIVE")
    first_saved = call("record_physical_progress", corrections[0], validation_id=pending[0].validation_id)
    approve_validation(session, principal("financier"), pending[1].validation_id, approuve=True, motif="Validation FICTIVE")
    second_saved = call("record_physical_progress", corrections[1], validation_id=pending[1].validation_id)

    assert first_saved.statut == "ok"
    assert second_saved.statut == "refuse"
    assert "déjà corrigé" in second_saved.message
    assert session.query(MarketProgressRecord).count() == 2
    history = call("list_physical_progress", {"marche_id": MARKET_ID})
    assert len(history.donnees["evolution"]["points"]) == 1


def test_correction_requires_an_existing_record_from_the_same_market(call, session, principal):
    other = _approved_record(
        call, session, principal,
        _params(marche_id=OTHER_MARKET_ID, date_releve=date.today().isoformat()),
    )
    missing = call(
        "record_physical_progress",
        _params(corrects_id=999999, correction_reason="Référence FICTIVE invalide"),
    )
    wrong_market = call(
        "record_physical_progress",
        _params(corrects_id=other.donnees["record_id"], correction_reason="Référence FICTIVE inter-marchés"),
    )

    assert missing.statut == "refuse"
    assert wrong_market.statut == "refuse"
    assert session.query(MarketProgressRecord).count() == 1


def test_correction_unique_index_is_enforced_by_database(call, session, principal):
    original = _approved_record(call, session, principal, _params())
    _approved_record(
        call, session, principal,
        _params(avancement_pct="42", corrects_id=original.donnees["record_id"],
                correction_reason="Correction FICTIVE"),
    )
    indexes = inspect(session.get_bind()).get_indexes("market_progress_records")
    correction_index = next(index for index in indexes if index["name"] == "uq_market_progress_corrects_id")
    assert bool(correction_index["unique"])

    duplicate = MarketProgressRecord(
        market_id=MARKET_ID,
        date_releve=date(2025, 7, 1),
        avancement_pct=Decimal("43"),
        source_information="Rapport FICTIF",
        author_information="Équipe FICTIVE",
        saisi_par="agent_marches",
        corrects_id=original.donnees["record_id"],
        correction_reason="Branche FICTIVE",
    )
    session.add(duplicate)
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_justificatif_must_belong_to_same_market(call, session, principal):
    local_file = _imported_file(session, MARKET_ID)
    other_file = _imported_file(session, OTHER_MARKET_ID)

    accepted = _approved_record(call, session, principal, _params(reference_document_id=local_file.id))
    refused = call("record_physical_progress", _params(reference_document_id=other_file.id))
    history = call("list_physical_progress", {"marche_id": MARKET_ID})

    assert accepted.statut == "ok"
    assert refused.statut == "refuse"
    assert "même marché" in refused.message
    assert session.query(MarketProgressRecord).count() == 1
    assert history.donnees["releves"][0]["reference_document"]["fichier_id"] == local_file.id


def test_market_permissions_apply_to_read_and_write(call, session):
    params = _params(marche_id=OTHER_MARKET_ID)

    denied_write = call("record_physical_progress", params, user="tech_amenagement")
    denied_read = call("list_physical_progress", {"marche_id": OTHER_MARKET_ID}, user="tech_amenagement")

    assert denied_write.statut == "refuse"
    assert denied_read.statut == "refuse"
    assert denied_read.donnees is None
    assert session.query(MarketProgressRecord).count() == 0


def test_future_or_pre_commencement_dates_are_refused(call, session):
    future = call("record_physical_progress", _params(date_releve=(date.today() + timedelta(days=1)).isoformat()))
    before_start = call("record_physical_progress", _params(date_releve="2025-05-01"))

    assert future.statut == "refuse" and "futur" in future.message
    assert before_start.statut == "refuse" and "antérieure" in before_start.message
    assert session.query(MarketProgressRecord).count() == 0


def test_missing_market_start_date_is_reported_instead_of_inferred(call, session, principal):
    params = _params(marche_id=OTHER_MARKET_ID, date_releve=date.today().isoformat())
    pending = call("record_physical_progress", params)

    assert pending.statut == "validation_requise"
    assert any("absente" in item for item in pending.apercu["informations_manquantes"])
    approve_validation(session, principal("financier"), pending.validation_id, approuve=True, motif="Validation FICTIVE")
    saved = call("record_physical_progress", params, validation_id=pending.validation_id)
    history = call("list_physical_progress", {"marche_id": OTHER_MARKET_ID})

    assert saved.statut == "ok"
    assert any("absente" in item for item in history.donnees["releves"][0]["informations_manquantes"])


def test_execution_agent_distinguishes_record_request_from_conversation_analysis(session, principal):
    engine = ChatEngine(REGISTRY)
    out = engine.answer(
        session,
        principal("agent_marches"),
        ChatIn(message=f"Enregistrer un relevé d'avancement physique pour {MARKET_ID}; "
                       "date: 2025-07-01; avancement: 40%; source: rapport FICTIF; autre donnée: 65%"),
    )

    assert out.intention == "enregistrement_avancement_physique"
    assert out.agent == "execution"
    assert out.validations
    assert session.query(MarketProgressRecord).count() == 0
    assert "aucun relevé n'a encore été enregistré" in out.reponse


def test_end_to_end_progress_record_approval_history_and_market_access(session):
    from tests.api_client import LoginClient
    from apps.api import main

    main.app.dependency_overrides[main.get_session] = lambda: session
    client = LoginClient(main.app)
    conversation_id = "physical-progress-e2e"
    market_id = OTHER_MARKET_ID
    report_date = date.today().isoformat()

    def ask(user, message):
        response = client.post(
            "/api/chat",
            json={"user_id": user, "conversation_id": f"{conversation_id}-{user}", "message": message},
        )
        assert response.status_code == 200, response.text
        return response.json()

    def request_record(value):
        return ask(
            "agent_marches",
            f"Enregistrer un relevé d'avancement physique pour {market_id}; "
            f"date: {report_date}; avancement: {value}%; source: rapport de chantier FICTIF",
        )

    def approve(result, expected_count):
        assert result["intention"] == "enregistrement_avancement_physique"
        assert len(result["validations"]) == 1
        validation_id = result["validations"][0]["validation_id"]
        assert session.query(MarketProgressRecord).count() == expected_count
        response = client.post(
            f"/api/validations/{validation_id}",
            json={"user_id": "financier", "approuve": True, "motif": "Approbation FICTIVE de test"},
        )
        assert response.status_code == 200, response.text
        return response.json()

    try:
        first = request_record(40)
        assert first["agent"] == "execution"
        assert len(first["validations"]) == 1
        assert first["validations"][0]["outil"] == "record_physical_progress"
        assert session.query(MarketProgressRecord).count() == 0
        validation_id = first["validations"][0]["validation_id"]

        requester_queue = client.get("/api/validations", params={"user_id": "agent_marches"}).json()
        requester_item = next(item for item in requester_queue if item["validation_id"] == validation_id)
        assert requester_item["statut"] == "en_attente"
        assert requester_item["peut_valider"] is False
        validator_queue = client.get("/api/validations", params={"user_id": "financier"}).json()
        validator_item = next(item for item in validator_queue if item["validation_id"] == validation_id)
        assert validator_item["outil"] == "record_physical_progress"
        assert validator_item["peut_valider"] is True
        assert client.get("/api/validations", params={"user_id": "dg"}).json() == []
        assert client.get("/api/validations", params={"user_id": "invite"}).json() == []
        denied_decision = client.post(
            f"/api/validations/{validation_id}",
            json={"user_id": "dg", "approuve": True},
        )
        assert denied_decision.status_code == 403
        assert session.query(MarketProgressRecord).count() == 0

        first_approval = approve(first, expected_count=0)
        assert first_approval["statut"] == "executee"
        assert first_approval["resultat"]["avancement_pct"] == "40"
        requester_after_approval = client.get("/api/validations", params={"user_id": "agent_marches"}).json()
        requester_result = next(item for item in requester_after_approval if item["validation_id"] == validation_id)
        assert requester_result["statut"] == "executee"
        assert requester_result["decide_par"] == "financier"
        assert requester_result["motif"] == "Approbation FICTIVE de test"
        first_record = session.query(MarketProgressRecord).one()
        assert first_record.saisi_par == "agent_marches"
        assert first_record.verification_status == "declare_non_verifie"

        history = ask("agent_marches", f"Consulter l'historique des relevés d'avancement physique pour {market_id}.")
        assert history["intention"] == "historique_avancement_physique"
        assert history["agent"] == "execution"
        assert len(history["outils"]) == 1 and history["outils"][0]["statut"] == "ok"
        assert "40" in history["reponse"]
        assert "rapport de chantier FICTIF" in history["reponse"]
        assert "Déclaré / non vérifié" in history["reponse"]
        assert len(history["suivi_physique"]["points"]) == 1
        assert history["suivi_physique"]["points"][0]["verification_status"] == "declare_non_verifie"

        second = request_record(55)
        second_approval = approve(second, expected_count=1)
        assert second_approval["statut"] == "executee"
        records = session.query(MarketProgressRecord).order_by(MarketProgressRecord.id).all()
        assert len(records) == 2
        assert [Decimal(record.avancement_pct) for record in records] == [Decimal("40"), Decimal("55")]
        assert records[0].id == first_record.id

        denied = ask("tech_amenagement", f"Consulter l'historique des relevés d'avancement physique pour {market_id}.")
        assert denied["intention"] == "historique_avancement_physique"
        assert denied["outils"][0]["statut"] == "refuse"
        assert "introuvable ou non autorisé" in denied["reponse"]

        analysis = ask(
            "agent_marches",
            "Le marché est réalisé à 40 % alors que 65 % du délai est écoulé. Analyse la situation.",
        )
        assert analysis["intention"] == "analyse_execution"
        assert session.query(MarketProgressRecord).count() == 2
    finally:
        main.app.dependency_overrides.clear()


def test_migration_adds_table_without_changing_existing_events(tmp_path):
    from core.db import Base, init_db, make_engine, make_session_factory
    import core.models  # noqa: F401

    engine = make_engine(f"sqlite:///{tmp_path / 'existing.sqlite'}")
    baseline = [table for table in Base.metadata.sorted_tables
                if table.name not in {"market_progress_records", "chunk_embeddings"}]
    Base.metadata.create_all(engine, tables=baseline)
    session = make_session_factory(engine)()
    session.add(Market(
        id="M-FICTIF-MIGRATION-001",
        objet="Marché FICTIF conservé pendant migration",
        phase="execution",
        direction="DIR-FICTIF",
        confidentialite="interne",
    ))
    session.flush()
    session.add(MarketEvent(
        market_id="M-FICTIF-MIGRATION-001",
        type="test_fictif",
        date_evenement=date(2025, 1, 1),
        piece="Pièce FICTIVE",
        details={},
        saisi_par="agent_marches",
    ))
    session.commit()

    init_db(engine)
    init_db(engine)

    assert session.query(MarketEvent).count() == 1
    assert session.query(MarketProgressRecord).count() == 0
    assert session.execute(text("SELECT COUNT(*) FROM schema_migrations")).scalar_one() == 2
    session.close()
    engine.dispose()


def test_migration_refuses_existing_correction_branches_without_data_loss(tmp_path):
    from core.db import Base, make_engine, make_session_factory
    from core.migrations import _VERSION, _versions, run_migrations
    import core.models  # noqa: F401

    engine = make_engine(f"sqlite:///{tmp_path / 'branched-corrections.sqlite'}")
    baseline = [table for table in Base.metadata.sorted_tables
                if table.name not in {"market_progress_records", "chunk_embeddings"}]
    Base.metadata.create_all(engine, tables=baseline)

    correction_index = next(
        index for index in MarketProgressRecord.__table__.indexes
        if index.name == "uq_market_progress_corrects_id"
    )
    MarketProgressRecord.__table__.indexes.remove(correction_index)
    try:
        MarketProgressRecord.__table__.create(engine)
    finally:
        MarketProgressRecord.__table__.indexes.add(correction_index)

    session = make_session_factory(engine)()
    session.add(Market(
        id="M-FICTIF-BRANCHED-001",
        objet="Marché FICTIF avec corrections concurrentes",
        phase="execution",
        direction="DIR-FICTIF",
        confidentialite="interne",
    ))
    session.flush()
    original = MarketProgressRecord(
        market_id="M-FICTIF-BRANCHED-001",
        date_releve=date(2025, 1, 1),
        avancement_pct=Decimal("40"),
        source_information="Rapport FICTIF",
        saisi_par="agent_marches",
    )
    session.add(original)
    session.flush()
    session.add_all([
        MarketProgressRecord(
            market_id="M-FICTIF-BRANCHED-001",
            date_releve=date(2025, 1, 2),
            avancement_pct=Decimal(value),
            source_information="Correction FICTIVE",
            saisi_par="agent_marches",
            corrects_id=original.id,
            correction_reason="Branche historique FICTIVE",
        )
        for value in ("41", "42")
    ])
    session.commit()
    with engine.begin() as conn:
        _versions.create(conn)
        conn.execute(
            _versions.insert().values(
                version=_VERSION,
                applied_at=datetime.now(timezone.utc),
            )
        )

    with pytest.raises(RuntimeError, match="sans modification des données"):
        run_migrations(engine)

    assert session.query(MarketProgressRecord).count() == 3
    assert session.execute(text("SELECT COUNT(*) FROM schema_migrations")).scalar_one() == 1
    assert not any(
        index["name"] == "uq_market_progress_corrects_id"
        for index in inspect(engine).get_indexes("market_progress_records")
    )
    session.close()
    engine.dispose()
