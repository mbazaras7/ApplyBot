"""Write the API's OpenAPI description to frontend/openapi.json.

    uv run python scripts/export_openapi.py

Run it after changing the API; the frontend's `npm run gen:api` turns it into
TypeScript types.
"""

import json
from pathlib import Path

from applybot.api.openapi import openapi_schema

OUTPUT = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(openapi_schema(), indent=2, sort_keys=True) + "\n"
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
