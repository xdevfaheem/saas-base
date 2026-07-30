import json
from pathlib import Path

from app.server import app

repo_root = Path(__file__).resolve().parent.parent.parent
output = repo_root / "openapi.json"

output.write_text(json.dumps(app.openapi(), indent=2))
print(f"Schema exported → {output}")
