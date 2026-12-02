# file-ingestion-pipeline

Pipeline che carica nel database i **file CSV giornalieri di ordini**: li valida, carica le righe buone in modo **idempotente**, scarta quelle non valide in un file di errori, registra ogni esecuzione in una tabella di log e genera un report riepilogativo.

> Tutti i dati sono inventati e generati da `generate_data.py` con seed fisso.

## Il problema

Ogni giorno arriva un file con gli ordini del giorno prima. I file non sono mai perfetti: campi vuoti, numeri scritti a parole, date impossibili, righe duplicate, a volte una colonna mancante. Inoltre un file può essere rielaborato (perché corretto o per errore) e questo **non deve creare duplicati**. Serve anche sapere, per ogni esecuzione, cosa è successo.

## Architettura

```
 data/input/ordini_AAAAMMGG.csv
            │
            ▼
   validate()  ── schema, tipi, obbligatori, regole, duplicati ──► data/errori/<file>_errori.csv
            │ righe valide
            ▼
   upsert_ordini()  (retry su errori temporanei, una transazione per file)
            │
            ▼
   tabella ordini  ◄── chiave id_ordine: rieseguire lo stesso file aggiorna, non duplica
            │
   write_log() ──► tabella log_esecuzioni (file, righe lette/caricate/scartate, esito, durata)
            │
   build_report() ──► output/report_ingestion.md
```

| File | Ruolo |
|---|---|
| `ingestion/config.py` | Percorsi e `DATABASE_URL` da variabili d'ambiente |
| `ingestion/validate.py` | Schema del file e regole di validazione riga per riga |
| `ingestion/db.py` | Definizione delle tabelle, upsert idempotente, scrittura del log |
| `ingestion/retry.py` | Decoratore di retry con attesa crescente |
| `ingestion/pipeline.py` | Orchestrazione dei file e report finale |
| `generate_data.py` | Crea file di esempio con errori voluti |
| `tests/` | Test con pytest |

## Come eseguirlo

Con Python 3.11:

```bash
pip install -r requirements.txt
python generate_data.py
python -m ingestion.pipeline
```

Rieseguendo l'ultimo comando il numero di ordini nel database resta uguale, mentre nel log compare una nuova esecuzione per ogni file. I test si lanciano con `pytest`.

Per usare PostgreSQL copia `.env.example` in `.env` e imposta `DATABASE_URL` (serve anche `pip install psycopg2-binary`).

## Scelte tecniche

- **Upsert sulla chiave `id_ordine`** (`INSERT ... ON CONFLICT DO UPDATE`, disponibile sia in SQLite sia in PostgreSQL): è ciò che rende la pipeline idempotente e permette di applicare le correzioni.
- **Lettura come testo (`dtype=str`)**: i tipi li controlla la validazione, così una riga sbagliata viene scartata con un motivo leggibile invece di far fallire l'intero file.
- **Due livelli di errore**: lo schema sbagliato blocca il file (esito `ERRORE`), una riga sbagliata viene solo scartata (esito `OK_CON_SCARTI`).
- **Una transazione per file**: o si carica tutto il file valido o niente, mai mezzo file.
- **Retry con backoff esponenziale** solo sugli `OperationalError` (database occupato, connessione persa), non sugli errori di dati, che riprovando non cambierebbero.

## Possibili miglioramenti

- Spostare i file elaborati in una cartella `archivio/` e saltare quelli già caricati (hash del contenuto).
- Caricamento a blocchi per file molto grandi.
- Schema in un file YAML invece che nel codice.
- Orchestrazione con uno scheduler (cron, Airflow) e notifica in caso di esito `ERRORE`.
