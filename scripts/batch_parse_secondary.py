"""Batch-parse every source_documents/secondary/*.html into
output/secondary/<celex>.json.

Deterministic, no manual intervention — run this once per batch of source
documents rather than converting them one at a time by hand.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sources.eu.export import to_json
from common.paths import OUTPUT_DIR, SOURCE_DIR
from common.pdf_text import get_pdf_text

RAW_DIR = SOURCE_DIR / "secondary"
OUT_DIR = OUTPUT_DIR / "secondary"


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for html_path in sorted(RAW_DIR.glob("*.html")):
        celex = html_path.stem
        try:
            data = to_json(html_path)
            pdf_path = html_path.with_suffix(".pdf")
            get_pdf_text(pdf_path)  # writes source_documents/secondary/<celex>.txt, cached
        except Exception as e:
            results.append((celex, None, None, None, f"{type(e).__name__}: {e}"))
            continue
        out_path = OUT_DIR / f"{celex}.json"
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        results.append((celex, len(data["recitals"]), len(data["articles"]), len(data["annexes"]), None))

    ok = [r for r in results if r[4] is None]
    failed = [r for r in results if r[4] is not None]
    print(f"{len(ok)}/{len(results)} parsed cleanly, {len(failed)} failed\n")
    for celex, recitals, articles, annexes, error in results:
        if error:
            print(f"FAIL {celex}: {error}")
        else:
            print(f"OK   {celex}: recitals={recitals} articles={articles} annexes={annexes}")

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
