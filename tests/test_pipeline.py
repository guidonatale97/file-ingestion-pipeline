import pandas as pd
import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from ingestion.db import get_engine
from ingestion.pipeline import run
from ingestion.retry import retry
from ingestion.validate import SchemaError, validate

HEADER = "id_ordine,data_ordine,codice_prodotto,quantita,prezzo_unitario,negozio\n"


def frame(csv_body: str) -> pd.DataFrame:
    from io import StringIO
    return pd.read_csv(StringIO(HEADER + csv_body), dtype=str, keep_default_na=False)


def test_validate_splits_valid_and_invalid_rows():
    df = frame(
        "1,2026-11-02,prd-001,2,10.00,Centro\n"
        "2,2026-11-02,,2,10.00,Centro\n"        # obbligatorio mancante
        "3,2026-11-02,PRD-001,due,10.00,\n"     # tipo sbagliato
        "4,31/11/2026,PRD-001,1,10.00,\n"       # data non valida
        "5,2026-11-02,PRD-001,0,10.00,\n"       # quantità non positiva
        "1,2026-11-02,PRD-002,1,5.00,\n"        # duplicato
    )
    valid, errors = validate(df)
    assert list(valid["id_ordine"]) == [1]
    assert valid["codice_prodotto"].iloc[0] == "PRD-001"
    assert len(errors) == 5
    assert "id_ordine duplicato nel file" in errors["motivo"].tolist()


def test_validate_rejects_wrong_schema():
    df = pd.DataFrame({"id_ordine": ["1"], "data_ordine": ["2026-11-02"]})
    with pytest.raises(SchemaError):
        validate(df)


def test_retry_recovers_from_temporary_errors():
    calls = {"n": 0}

    @retry(times=3, delay=0)
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise OperationalError("SELECT 1", {}, Exception("database is locked"))
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3


def test_retry_gives_up_after_max_attempts():
    @retry(times=2, delay=0)
    def always_fails():
        raise OperationalError("SELECT 1", {}, Exception("down"))

    with pytest.raises(OperationalError):
        always_fails()


@pytest.fixture
def workspace(tmp_path):
    (tmp_path / "input").mkdir()
    return {
        "database_url": f"sqlite:///{tmp_path / 'test.db'}",
        "input_dir": tmp_path / "input",
        "error_dir": tmp_path / "errori",
        "report_path": tmp_path / "report.md",
    }


def test_run_is_idempotent_and_logs_every_execution(workspace):
    (workspace["input_dir"] / "ordini_20261102.csv").write_text(
        HEADER + "1,2026-11-02,PRD-001,2,10.00,Centro\n2,2026-11-02,PRD-002,1,5.00,\n3,2026-11-02,,1,5.00,\n"
    )
    first = run(**workspace)
    second = run(**workspace)  # stesso file rieseguito

    engine = get_engine(workspace["database_url"])
    with engine.connect() as conn:
        n_ordini = conn.execute(text("SELECT COUNT(*) FROM ordini")).scalar()
        n_log = conn.execute(text("SELECT COUNT(*) FROM log_esecuzioni")).scalar()
    assert n_ordini == 2
    assert n_log == 2
    assert first[0]["esito"] == second[0]["esito"] == "OK_CON_SCARTI"
    assert (workspace["error_dir"] / "ordini_20261102_errori.csv").exists()
    assert workspace["report_path"].exists()


def test_run_updates_corrected_rows(workspace):
    f = workspace["input_dir"] / "ordini_20261102.csv"
    f.write_text(HEADER + "1,2026-11-02,PRD-001,2,10.00,Centro\n")
    run(**workspace)
    f.write_text(HEADER + "1,2026-11-02,PRD-001,5,10.00,Centro\n")  # correzione
    run(**workspace)

    engine = get_engine(workspace["database_url"])
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT quantita FROM ordini")).fetchall()
    assert rows == [(5,)]


def test_run_logs_schema_error_without_loading(workspace):
    (workspace["input_dir"] / "ordini_20261105.csv").write_text("id_ordine,quantita\n1,2\n")
    result = run(**workspace)[0]
    assert result["esito"] == "ERRORE"
    assert "prezzo_unitario" in result["messaggio"]
    assert result["righe_caricate"] == 0
