"""python scripts/check_zodory_texts.py kama_report path/to/file.json   What is missing or wrong in a report's text file."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from modules.zodory.reports import problems

if __name__ == "__main__":
    found = problems(sys.argv[1], json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")))
    print("\n".join(found) or "OK")
    sys.exit(bool(found))
