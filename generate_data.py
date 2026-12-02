"""Genera file CSV giornalieri di ordini finti (seed fisso) nella cartella di input.

Contiene volutamente: righe non valide, un id duplicato, una correzione di ordini
del giorno precedente (stesso id, quantità diversa) e un file con schema sbagliato.
"""
import csv
import random
from datetime import date, timedelta

from ingestion.config import INPUT_DIR

SEED = 7
PRODOTTI = ["PRD-001", "PRD-002", "PRD-003", "PRD-004", "PRD-005"]
NEGOZI = ["Negozio Centro", "Negozio Nord", "Negozio Sud", ""]
HEADER = ["id_ordine", "data_ordine", "codice_prodotto", "quantita", "prezzo_unitario", "negozio"]


def valid_row(rng, order_id, day):
    return [order_id, day.isoformat(), rng.choice(PRODOTTI), rng.randint(1, 10),
            f"{rng.uniform(5, 120):.2f}", rng.choice(NEGOZI)]


def main():
    rng = random.Random(SEED)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    start = date(2026, 11, 2)
    next_id = 1000
    previous = []
    for d in range(3):
        day = start + timedelta(days=d)
        rows = []
        for _ in range(50):
            rows.append(valid_row(rng, next_id, day))
            next_id += 1
        # Righe non valide
        rows.append([next_id, day.isoformat(), "", 2, "10.00", "Negozio Centro"]); next_id += 1
        rows.append([next_id, day.isoformat(), "PRD-001", "due", "10.00", ""]); next_id += 1
        rows.append([next_id, "31/11/2026", "PRD-002", 1, "8.50", ""]); next_id += 1
        rows.append([next_id, day.isoformat(), "PRD-003", 1, "-4.00", ""]); next_id += 1
        rows.append(list(rows[0]))  # id duplicato nello stesso file
        # Correzione: il giorno dopo arrivano di nuovo 3 ordini del giorno prima con quantità diversa
        for old in previous[:3]:
            fixed = list(old)
            fixed[3] = int(fixed[3]) + 1
            rows.append(fixed)
        previous = rows[:50]
        with open(INPUT_DIR / f"ordini_{day:%Y%m%d}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            writer.writerows(rows)

    # File con schema sbagliato: manca la colonna prezzo_unitario
    with open(INPUT_DIR / "ordini_20261105.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id_ordine", "data_ordine", "codice_prodotto", "quantita", "negozio"])
        writer.writerow([9999, "2026-11-05", "PRD-001", 1, "Negozio Nord"])
    print(f"File generati in {INPUT_DIR}")


if __name__ == "__main__":
    main()
