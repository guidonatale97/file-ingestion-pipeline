"""Tabelle del database e caricamento idempotente."""
from datetime import datetime

import pandas as pd
from sqlalchemy import (Column, Date, DateTime, Float, Integer, MetaData, String, Table,
                        create_engine)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ingestion.retry import retry

metadata = MetaData()

ordini = Table(
    "ordini", metadata,
    Column("id_ordine", Integer, primary_key=True),
    Column("data_ordine", Date, nullable=False),
    Column("codice_prodotto", String(20), nullable=False),
    Column("quantita", Integer, nullable=False),
    Column("prezzo_unitario", Float, nullable=False),
    Column("negozio", String(50)),
    Column("file_origine", String(100), nullable=False),
    Column("caricato_il", DateTime, nullable=False),
)

esecuzioni = Table(
    "log_esecuzioni", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("file", String(100), nullable=False),
    Column("avvio", DateTime, nullable=False),
    Column("righe_lette", Integer, nullable=False),
    Column("righe_caricate", Integer, nullable=False),
    Column("righe_scartate", Integer, nullable=False),
    Column("esito", String(20), nullable=False),
    Column("durata_sec", Float, nullable=False),
    Column("messaggio", String(500)),
)


def get_engine(url: str):
    engine = create_engine(url)
    metadata.create_all(engine)
    return engine


@retry(times=3, delay=0.5)
def upsert_ordini(engine, df: pd.DataFrame, file_name: str) -> int:
    """Inserisce o aggiorna per id_ordine: rieseguire lo stesso file non crea duplicati."""
    if df.empty:
        return 0
    records = df.assign(file_origine=file_name, caricato_il=datetime.now()).to_dict("records")
    insert = pg_insert if engine.dialect.name == "postgresql" else sqlite_insert
    # shortcut: un solo INSERT multi-riga, va spezzato a blocchi per file da decine di migliaia di righe
    stmt = insert(ordini).values(records)
    update_cols = {c.name: stmt.excluded[c.name] for c in ordini.columns if c.name != "id_ordine"}
    stmt = stmt.on_conflict_do_update(index_elements=["id_ordine"], set_=update_cols)
    with engine.begin() as conn:  # una transazione per file: o tutto o niente
        conn.execute(stmt)
    return len(records)


def write_log(engine, **values) -> None:
    with engine.begin() as conn:
        conn.execute(esecuzioni.insert().values(**values))
