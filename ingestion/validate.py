"""Validazione di un file giornaliero: schema, tipi, obbligatori, duplicati."""
import pandas as pd

# Colonna -> (tipo atteso, obbligatoria)
SCHEMA = {
    "id_ordine": ("int", True),
    "data_ordine": ("date", True),
    "codice_prodotto": ("str", True),
    "quantita": ("int", True),
    "prezzo_unitario": ("float", True),
    "negozio": ("str", False),
}


class SchemaError(Exception):
    """Il file non ha le colonne attese: non si carica nulla."""


def check_schema(df: pd.DataFrame) -> None:
    missing = [c for c in SCHEMA if c not in df.columns]
    if missing:
        raise SchemaError(f"colonne mancanti: {', '.join(missing)}")


def _row_errors(row) -> list[str]:
    errors = []
    for col, (kind, required) in SCHEMA.items():
        value = row[col]
        if value is None or str(value).strip() == "":
            if required:
                errors.append(f"{col} obbligatorio")
            continue
        value = str(value).strip()
        try:
            if kind == "int":
                int(value)
            elif kind == "float":
                float(value)
            elif kind == "date":
                pd.to_datetime(value, format="%Y-%m-%d")
        except ValueError:
            errors.append(f"{col} non valido ({value})")
    # Regole di business
    if not errors:
        if int(row["quantita"]) <= 0:
            errors.append("quantita deve essere > 0")
        if float(row["prezzo_unitario"]) < 0:
            errors.append("prezzo_unitario negativo")
    return errors


def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Divide le righe in valide (già tipizzate) e scartate (con il motivo)."""
    check_schema(df)
    df = df[list(SCHEMA)].copy()
    motivi = df.apply(lambda r: "; ".join(_row_errors(r)), axis=1)

    # Duplicati dello stesso id nel file: tengo la prima occorrenza
    dup = df["id_ordine"].astype(str).str.strip().duplicated(keep="first") & (motivi == "")
    motivi[dup] = "id_ordine duplicato nel file"

    errors = df[motivi != ""].assign(motivo=motivi[motivi != ""])
    valid = df[motivi == ""].copy()
    valid["id_ordine"] = valid["id_ordine"].astype(int)
    valid["data_ordine"] = pd.to_datetime(valid["data_ordine"]).dt.date
    valid["codice_prodotto"] = valid["codice_prodotto"].str.strip().str.upper()
    valid["quantita"] = valid["quantita"].astype(int)
    valid["prezzo_unitario"] = valid["prezzo_unitario"].astype(float).round(2)
    valid["negozio"] = valid["negozio"].where(valid["negozio"].notna(), None)
    return valid, errors
