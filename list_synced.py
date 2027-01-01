from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    docs = Path(__file__).resolve().parent / "docs" / "books"
    records = []
    for jf in sorted(docs.glob("*/*.json")):
        rec = json.loads(jf.read_text(encoding="utf-8"))
        url = (rec.get("notion_url") or "").split("?")[0]
        records.append(
            {
                "show": rec.get("show"),
                "date": rec.get("date"),
                "slug": rec.get("slug"),
                "title": rec.get("title"),
                "notion_url": url,
            }
        )
    print(json.dumps({"count": len(records), "synced": records}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
