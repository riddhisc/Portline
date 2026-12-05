"""Generate or check contracts/openapi.json from the FastAPI app.

    python scripts/generate_openapi.py            # rewrite contracts/openapi.json (UTF-8, no BOM)
    python scripts/generate_openapi.py --check    # exit 1 if the committed file is out of date

Changing the contract is a deliberate act: after regenerating, add an entry to contracts/CHANGELOG.md
(additive change = minor note; breaking change = new schema_version) and re-sync Fortline.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
os.environ.setdefault("DATABASE_URL", "sqlite:///./_openapi_unused.db")

from app.main import app  # noqa: E402

TARGET = ROOT / "contracts" / "openapi.json"


def contract_signature(document: dict) -> dict:
    """Return the API shape that must stay in sync across FastAPI patch releases."""
    schemas = document.get("components", {}).get("schemas", {})
    return {
        "paths": document.get("paths", {}),
        "schema_properties": {
            name: schema.get("properties", {}) for name, schema in schemas.items()
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    fresh = app.openapi()
    if args.check:
        committed = json.loads(TARGET.read_text(encoding="utf-8-sig"))  # tolerate a BOM
        if contract_signature(committed) == contract_signature(fresh):
            print("OpenAPI contract is fresh.")
            return 0
        fp, cp = set(fresh["paths"]), set(committed["paths"])
        print("ERROR: contracts/openapi.json is out of date with the FastAPI app.")
        print(f"  paths only in code: {sorted(fp - cp)[:10]}")
        print(f"  paths only in contract: {sorted(cp - fp)[:10]}")
        fs, cs = fresh["components"]["schemas"], committed["components"]["schemas"]
        for name in sorted(set(fs) & set(cs)):
            if fs[name] != cs[name]:
                added = sorted(set(fs[name].get("properties", {})) - set(cs[name].get("properties", {})))
                print(f"  schema changed: {name} (new properties: {added})")
        print("Run: python scripts/generate_openapi.py  (then update contracts/CHANGELOG.md)")
        return 1

    TARGET.write_text(json.dumps(fresh, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {TARGET}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
