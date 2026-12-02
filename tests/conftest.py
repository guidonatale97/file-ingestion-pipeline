import sys
from pathlib import Path

# Permette ai test di importare il pacchetto "ingestion" dalla radice del progetto
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
