import sys
from pathlib import Path

# Make ingest_campaigns.py importable from the tests folder.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
