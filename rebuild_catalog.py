from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from build_book import SHOW_META


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def _write_acquisition_feed(
    out_file: Path,
    feed_id: str,
    title: str,
    self_href: str,
    root_href: str,
    prefix: str,
    items: List[Dict[str, Any]],
    now_utc: str,
) -> None:
    entries: List[str] = []
    for it in items:
        epub_href = prefix + it["epub"]
        cover_href = prefix + it["cover"]
        author = SHOW_META[it["show"]]["author"]
        summary_parts = []
        if it.get("duration"):
            summary_parts.append(it["duration"])
        if it.get("guest"):
            summary_parts.append(it["guest"])
        header = " · ".join(summary_parts)
        summary = f"[{header}] {it.get('summary', '')}" if header else it.get("summary", "")
        entries.append(
            f"""  <entry>
    <title>{_esc(it["book_title"])}</title>
    <id>urn:kindle-podcast-library:{_esc(it["show"])}:{_esc(it["slug"])}</id>
    <updated>{_esc(it.get("edited") or now_utc)}</updated>
    <author><name>{_esc(author)}</name></author>
    <summary type="text">{_esc(summary)}</summary>
    <link rel="http://opds-spec.org/image" href="{_esc(cover_href)}" type="image/png"/>
    <link rel="http://opds-spec.org/image/thumbnail" href="{_esc(cover_href)}" type="image/png"/>
    <link rel="http://opds-spec.org/acquisition" href="{_esc(epub_href)}" type="application/epub+zip"/>
  </entry>"""
        )

    xml = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">
  <id>{_esc(feed_id)}</id>
  <title>{_esc(title)}</title>
  <updated>{now_utc}</updated>
  <author><name>Notion Podcast Library</name></author>
  <link rel="self" href="{_esc(self_href)}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
  <link rel="start" href="{_esc(root_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation"/>
{chr(10).join(entries)}
</feed>
"""
    out_file.write_text(xml, encoding="utf-8")


def rebuild_catalog(docs_dir: Path, base_url: str = "") -> None:
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    all_items: List[Dict[str, Any]] = []
    by_show: Dict[str, List[Dict[str, Any]]] = {"huberman": [], "allin": []}

    for show in ("huberman", "allin"):
        sdir = docs_dir / "books" / show
        if not sdir.exists():
            continue
        for jf in sorted(sdir.glob("*.json")):
            rec = json.loads(jf.read_text(encoding="utf-8"))
            if (docs_dir / rec["epub"]).exists():
                by_show[show].append(rec)
                all_items.append(rec)

    # Sort newest first by release date, then slug
    for lst in (all_items, by_show["huberman"], by_show["allin"]):
        lst.sort(key=lambda r: (r.get("date", ""), r.get("slug", "")), reverse=True)

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prefix = base_url.rstrip("/") + "/" if base_url else ""
    root_href = prefix + "opds.xml"

    # Acquisition feeds
    _write_acquisition_feed(
        docs_dir / "opds-latest.xml",
        "urn:kindle-podcast-library:latest",
        "最新更新 · All Podcasts",
        prefix + "opds-latest.xml",
        root_href,
        prefix,
        all_items,
        now_utc,
    )
    _write_acquisition_feed(
        docs_dir / "opds-huberman.xml",
        "urn:kindle-podcast-library:huberman",
        "Huberman Lab Summaries",
        prefix + "opds-huberman.xml",
        root_href,
        prefix,
        by_show["huberman"],
        now_utc,
    )
    _write_acquisition_feed(
        docs_dir / "opds-allin.xml",
        "urn:kindle-podcast-library:allin",
        "All-In Podcast Summaries",
        prefix + "opds-allin.xml",
        root_href,
        prefix,
        by_show["allin"],
        now_utc,
    )

    # Root Navigation OPDS catalog (shows 3 clean shelves inside KOReader)
    root_opds = f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opds="http://opds-spec.org/2010/catalog">
  <id>urn:kindle-podcast-library:root</id>
  <title>Notion Podcast Library</title>
  <updated>{now_utc}</updated>
  <author><name>Notion Podcast Library</name></author>
  <link rel="self" href="{_esc(root_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation"/>
  <link rel="start" href="{_esc(root_href)}" type="application/atom+xml;profile=opds-catalog;kind=navigation"/>

  <entry>
    <title>最新更新 · All Latest ({len(all_items)})</title>
    <id>urn:kindle-podcast-library:nav:latest</id>
    <updated>{now_utc}</updated>
    <content type="text">Huberman Lab + All-In Podcast 按日期倒序排列</content>
    <link rel="subsection" href="{_esc(prefix + 'opds-latest.xml')}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
  </entry>

  <entry>
    <title>Huberman Lab Summaries ({len(by_show['huberman'])})</title>
    <id>urn:kindle-podcast-library:nav:huberman</id>
    <updated>{now_utc}</updated>
    <content type="text">Andrew Huberman 神經科學、健康與實操協議筆記</content>
    <link rel="subsection" href="{_esc(prefix + 'opds-huberman.xml')}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
  </entry>

  <entry>
    <title>All-In Podcast Summaries ({len(by_show['allin'])})</title>
    <id>urn:kindle-podcast-library:nav:allin</id>
    <updated>{now_utc}</updated>
    <content type="text">矽谷科技、AI、宏觀市場與政策深度拆解</content>
    <link rel="subsection" href="{_esc(prefix + 'opds-allin.xml')}" type="application/atom+xml;profile=opds-catalog;kind=acquisition"/>
  </entry>
</feed>
"""
    (docs_dir / "opds.xml").write_text(root_opds, encoding="utf-8")

    # Machine-readable manifest.json for Kindle 1-tap full auto-sync script
    manifest = {
        "updated": now_utc,
        "base_url": base_url.rstrip("/"),
        "count": len(all_items),
        "books": [
            {
                "show": it["show"],
                "folder": it["folder"],
                "slug": it["slug"],
                "date": it["date"],
                "title": it["title"],
                "epub": it["epub"],
                "sha256": it["sha256"],
            }
            for it in all_items
        ],
    }
    (docs_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Clean web index
    def _render_cards(items: List[Dict[str, Any]]) -> str:
        cards = []
        for it in items:
            cards.append(
                f'<div class="card">'
                f'<a href="{_esc(it["epub"])}"><img src="{_esc(it["cover"])}" loading="lazy" alt="cover"/></a>'
                f'<div class="info"><strong>{_esc(it["date"])}</strong> · {_esc(it["duration"])}<br/>'
                f'<a href="{_esc(it["epub"])}">{_esc(it["title"])}</a></div></div>'
            )
        return "\n".join(cards)

    index_html = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>Notion Podcast Library · Kindle OPDS</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 980px; margin: 2rem auto; padding: 0 1rem; color: #111; }}
    code {{ background: #eee; padding: 3px 7px; border-radius: 4px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 18px; margin-bottom: 2rem; }}
    .card {{ border: 1px solid #ccc; padding: 10px; }}
    .card img {{ width: 100%; border: 1px solid #222; display: block; margin-bottom: 8px; }}
    .info {{ font-size: 0.9rem; line-height: 1.4; }}
  </style>
</head>
<body>
  <h1>Notion Podcast Library (Kindle KOReader)</h1>
  <p>KOReader OPDS 訂閱連結：<code>{_esc(prefix + 'opds.xml')}</code></p>
  <h2>All-In Podcast Summaries ({len(by_show['allin'])})</h2>
  <div class="grid">{_render_cards(by_show['allin'])}</div>
  <h2>Huberman Lab Summaries ({len(by_show['huberman'])})</h2>
  <div class="grid">{_render_cards(by_show['huberman'])}</div>
</body>
</html>
"""
    (docs_dir / "index.html").write_text(index_html, encoding="utf-8")
    print(f"[ok] OPDS catalog rebuilt: {len(all_items)} books ({len(by_show['huberman'])} Huberman, {len(by_show['allin'])} All-In)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Rebuild OPDS 1.2 catalog and manifest.json")
    parser.add_argument("--docs", default="docs", help="GitHub Pages docs directory")
    parser.add_argument("--base-url", default="", help="Public GitHub Pages base URL (e.g. https://laichacola.github.io/kindle-podcast-library)")
    args = parser.parse_args()
    rebuild_catalog(Path(args.docs), base_url=args.base_url)


if __name__ == "__main__":
    main()
