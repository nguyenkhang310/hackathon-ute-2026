"""Generate the web's read-only reference catalog; never duplicate detector logic."""

import argparse
import json
from pathlib import Path

from .knowledge import browser_catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    destination = (
        Path(__file__).resolve().parents[4]
        / "frontend/web/src/lib"
        / "scamKnowledge.generated.json"
    )
    content = json.dumps(browser_catalog(), ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not destination.exists() or destination.read_text() != content:
            parser.exit(1, "Reference catalog is out of date; run export_knowledge.\n")
    else:
        destination.write_text(content)
    print(
        "Reference catalog matches backend knowledge." if args.check else "Exported public catalog."
    )


if __name__ == "__main__":
    main()
