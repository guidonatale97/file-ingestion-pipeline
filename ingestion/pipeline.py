"""Pipeline: per ogni file in input valida, carica, scarta gli errori e registra l'esecuzione.

Uso: python -m ingestion.pipeline
"""
import logging
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from ingestion import config
from ingestion.db import get_engine, upsert_ordini, write_log
from ingestion.validate import SchemaError, validate

log = logging.getLogger("ingestion")


def process_file(engine, path: Path, error_dir: Path) -> dict:
    start, avvio = time.perf_counter(), datetime.now()
    result = {"file": path.name, "avvio": avvio, "righe_lette": 0, "righe_caricate": 0,
              "righe_scartate": 0, "esito": "OK", "messaggio": None}
    try:
        # dtype=str: i tipi li controlla la validazione, non pandas
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        result["righe_lette"] = len(df)
        valid, errors = validate(df)
        if not errors.empty:
            error_dir.mkdir(parents=True, exist_ok=True)
            errors.to_csv(error_dir / f"{path.stem}_errori.csv", index=False)
            result.update(righe_scartate=len(errors), esito="OK_CON_SCARTI")
        result["righe_caricate"] = upsert_ordini(engine, valid, path.name)
    except SchemaError as exc:
        result.update(esito="ERRORE", messaggio=str(exc), righe_scartate=result["righe_lette"])
    except Exception as exc:  # errore non previsto: lo registro e passo al file successivo
        result.update(esito="ERRORE", messaggio=f"{type(exc).__name__}: {exc}"[:500])
    result["durata_sec"] = round(time.perf_counter() - start, 3)
    write_log(engine, **result)
    log.info("%s -> %s (lette %s, caricate %s, scartate %s)", path.name, result["esito"],
             result["righe_lette"], result["righe_caricate"], result["righe_scartate"])
    return result


def build_report(engine, path: Path) -> str:
    runs = pd.read_sql("SELECT * FROM log_esecuzioni ORDER BY id", engine)
    totale = pd.read_sql("SELECT COUNT(*) AS n FROM ordini", engine)["n"].iloc[0]
    last = runs.groupby("file").tail(1)  # ultima esecuzione per file
    cols = ["file", "esito", "righe_lette", "righe_caricate", "righe_scartate", "durata_sec", "messaggio"]
    lines = [
        "# Report ingestion",
        f"Generato il {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"- Esecuzioni registrate: {len(runs)}",
        f"- Ordini presenti nel database: {totale}",
        f"- File con errori bloccanti: {(last['esito'] == 'ERRORE').sum()}",
        "",
        "## Ultima esecuzione per file",
        "",
        "| " + " | ".join(cols) + " |",
        "|" + "---|" * len(cols),
    ]
    for _, r in last[cols].fillna("").iterrows():
        lines.append("| " + " | ".join(str(v) for v in r) + " |")
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def run(database_url=config.DATABASE_URL, input_dir=config.INPUT_DIR,
        error_dir=config.ERROR_DIR, report_path=config.REPORT_PATH) -> list[dict]:
    if database_url.startswith("sqlite:///"):
        Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = get_engine(database_url)
    results = [process_file(engine, p, Path(error_dir))
               for p in sorted(Path(input_dir).glob(config.FILE_PATTERN))]
    print(build_report(engine, Path(report_path)))
    engine.dispose()
    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
