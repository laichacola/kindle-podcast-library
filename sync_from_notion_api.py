from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from build_book import build_episode_epub
from rebuild_catalog import rebuild_catalog

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

# Target Notion databases (Huberman Lab Summaries & All-In Podcast Summaries)
DATABASES: List[Tuple[str, str]] = [
    ("huberman", "442199fb-cc75-8193-9921-d03ae41c3dec"),
    ("allin", "442199fb-cc75-8107-882e-d28b9e3b6a02"),
]

UUID32_RE = re.compile(r"([0-9a-fA-F]{32})")


def _norm_id(raw: str) -> str:
    compact = (raw or "").split("?")[0].replace("-", "")
    matches = UUID32_RE.findall(compact)
    return matches[-1].lower() if matches else ""


def _notion_request(
    method: str,
    path: str,
    token: str,
    payload: Optional[Dict[str, Any]] = None,
    retries: int = 3,
) -> Dict[str, Any]:
    url = f"{NOTION_API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    ctx = ssl.create_default_context()

    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                wait = float(exc.headers.get("Retry-After", 1.5 * (attempt + 1)))
                time.sleep(wait)
                continue
            raise RuntimeError(f"Notion API {method} {path} failed ({exc.code}): {body}") from exc
    raise RuntimeError(f"Notion API {method} {path} exhausted retries")


def _query_database_pages(db_id: str, token: str) -> List[Dict[str, Any]]:
    pages: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    while True:
        body: Dict[str, Any] = {
            "page_size": 100,
            "sorts": [{"property": "Date", "direction": "descending"}],
        }
        if cursor:
            body["start_cursor"] = cursor
        resp = _notion_request("POST", f"/databases/{db_id}/query", token, body)
        pages.extend(resp.get("results", []))
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return pages


def _fetch_blocks(block_id: str, token: str, depth: int = 0) -> List[Dict[str, Any]]:
    if depth > 4:
        return []
    blocks: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    while True:
        q = f"?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
        resp = _notion_request("GET", f"/blocks/{block_id}/children{q}", token)
        for blk in resp.get("results", []):
            if blk.get("has_children") and blk.get("type") not in ("child_page", "child_database"):
                blk["_children"] = _fetch_blocks(blk["id"], token, depth + 1)
            blocks.append(blk)
        if not resp.get("has_more"):
            break
        cursor = resp.get("next_cursor")
    return blocks


def _rich_text_to_md(rich_list: List[Dict[str, Any]]) -> str:
    parts: List[str] = []
    for seg in rich_list or []:
        text = seg.get("plain_text", "")
        if not text:
            continue
        ann = seg.get("annotations", {})
        href = seg.get("href") or (seg.get("text", {}).get("link") or {}).get("url")
        if ann.get("code"):
            text = f"<code>{text}</code>"
        else:
            if ann.get("bold"):
                text = f"<b>{text}</b>"
            if ann.get("italic"):
                text = f"<i>{text}</i>"
        if href:
            text = f"[{text}]({href})"
        parts.append(text)
    return "".join(parts)


def _plain_text(rich_list: List[Dict[str, Any]]) -> str:
    return "".join(seg.get("plain_text", "") for seg in (rich_list or [])).strip()


def _blocks_to_markdown(blocks: List[Dict[str, Any]], indent: int = 0) -> str:
    lines: List[str] = []
    pad = "  " * indent
    num_counter = 0

    for blk in blocks:
        btype = blk.get("type", "")
        data = blk.get(btype, {}) or {}
        children = blk.get("_children", [])

        if btype != "numbered_list_item":
            num_counter = 0

        if btype == "heading_1":
            lines.append(f"\n# {_rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "heading_2":
            lines.append(f"\n## {_rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "heading_3":
            lines.append(f"\n### {_rich_text_to_md(data.get('rich_text', []))}\n")
        elif btype == "paragraph":
            txt = _rich_text_to_md(data.get("rich_text", []))
            if txt.strip():
                lines.append(f"{pad}{txt}\n")
            if children:
                lines.append(_blocks_to_markdown(children, indent + 1))
        elif btype == "bulleted_list_item":
            txt = _rich_text_to_md(data.get("rich_text", []))
            lines.append(f"{pad}- {txt}")
            if children:
                lines.append(_blocks_to_markdown(children, indent + 1))
        elif btype == "numbered_list_item":
            num_counter += 1
            txt = _rich_text_to_md(data.get("rich_text", []))
            lines.append(f"{pad}{num_counter}. {txt}")
            if children:
                lines.append(_blocks_to_markdown(children, indent + 1))
        elif btype == "to_do":
            mark = "[x]" if data.get("checked") else "[ ]"
            txt = _rich_text_to_md(data.get("rich_text", []))
            lines.append(f"{pad}- {mark} {txt}")
            if children:
                lines.append(_blocks_to_markdown(children, indent + 1))
        elif btype in ("quote", "callout"):
            inner = [_rich_text_to_md(data.get("rich_text", []))]
            if children:
                inner.append(_blocks_to_markdown(children, 0))
            body = "\n\n".join(p.strip() for p in inner if p.strip())
            lines.append(f"\n<quote>\n{body}\n</quote>\n")
        elif btype == "toggle":
            txt = _rich_text_to_md(data.get("rich_text", []))
            lines.append(f"\n### {txt}\n")
            if children:
                lines.append(_blocks_to_markdown(children, indent))
        elif btype == "divider":
            lines.append("\n---\n")
        elif btype == "code":
            code_txt = _plain_text(data.get("rich_text", []))
            lang = data.get("language", "")
            lines.append(f"\n```{lang}\n{code_txt}\n```\n")
        elif btype == "table":
            rows = []
            for row_blk in children:
                cells = row_blk.get("table_row", {}).get("cells", [])
                rows.append([_rich_text_to_md(c).replace("|", "\\|") for c in cells])
            if rows:
                header = rows[0]
                lines.append("\n| " + " | ".join(header) + " |")
                lines.append("| " + " | ".join(["---"] * len(header)) + " |")
                for r in rows[1:]:
                    lines.append("| " + " | ".join(r) + " |")
                lines.append("")

    return "\n".join(lines).strip()


def _prop_text(props: Dict[str, Any], *names: str) -> str:
    for name in names:
        p = props.get(name)
        if not p:
            continue
        ptype = p.get("type")
        if ptype == "title":
            return _plain_text(p.get("title", []))
        if ptype == "rich_text":
            return _plain_text(p.get("rich_text", []))
        if ptype == "url":
            return (p.get("url") or "").strip()
        if ptype == "date":
            return ((p.get("date") or {}).get("start") or "").strip()
        if ptype == "select":
            return ((p.get("select") or {}).get("name") or "").strip()
    return ""


def _prop_multi(props: Dict[str, Any], *names: str) -> List[str]:
    for name in names:
        p = props.get(name)
        if p and p.get("type") == "multi_select":
            return [opt.get("name", "").strip() for opt in p.get("multi_select", []) if opt.get("name")]
    return []


def _load_existing_state(docs_dir: Path) -> Dict[str, Dict[str, Any]]:
    state: Dict[str, Dict[str, Any]] = {}
    for jf in (docs_dir / "books").glob("*/*.json"):
        try:
            rec = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        pid = _norm_id(rec.get("notion_url", ""))
        if pid:
            state[pid] = rec
    return state


def sync_all(docs_dir: Path, base_url: str, token: str, force: bool = False) -> int:
    existing = _load_existing_state(docs_dir)
    updated_count = 0

    for show, db_id in DATABASES:
        print(f"[info] Querying Notion database: {show} ({db_id})")
        try:
            pages = _query_database_pages(db_id, token)
        except Exception as exc:
            print(f"[error] Failed querying {show}: {exc}")
            raise

        print(f"       Found {len(pages)} pages in {show}")
        for page in pages:
            if page.get("archived") or page.get("in_trash"):
                continue
            pid = _norm_id(page.get("id", ""))
            edited = page.get("last_edited_time", "")
            prev = existing.get(pid)

            # Skip if already synced and not modified since last build
            if not force and prev is not None:
                prev_edited = prev.get("edited", "")
                if prev_edited and edited and prev_edited >= edited:
                    continue
                if prev_edited and not edited:
                    continue

            props = page.get("properties", {})
            title = _prop_text(props, "Episode", "Name")
            if not title:
                continue
            date_str = _prop_text(props, "Date")
            duration = _prop_text(props, "Duration")
            guest = _prop_text(props, "Guest", "Lineup")
            summary = _prop_text(props, "Summary")
            topics = _prop_multi(props, "Topics", "Key Themes")
            episode_link = _prop_text(props, "Episode Link")
            notion_url = f"https://app.notion.com/p/{pid}"

            print(f"[sync] Fetching blocks for: [{show}] {date_str} {title}")
            blocks = _fetch_blocks(page["id"], token)
            content_md = _blocks_to_markdown(blocks)

            ep = {
                "show": show,
                "title": title,
                "date": date_str,
                "duration": duration,
                "summary": summary,
                "guest": guest,
                "topics": topics,
                "episode_link": episode_link,
                "notion_url": notion_url,
                "edited": edited,
                "content_md": content_md,
            }
            rec = build_episode_epub(ep, docs_dir)
            if prev is not None and prev.get("slug") and prev["slug"] != rec["slug"]:
                old_slug = prev["slug"]
                for ext in (".epub", ".png", ".json"):
                    old_f = docs_dir / "books" / show / f"{old_slug}{ext}"
                    if old_f.exists():
                        old_f.unlink()
                        print(f"       Removed stale renamed file: {old_f.name}")
            print(f"       Built -> {rec['epub']}")
            updated_count += 1

    if updated_count > 0 or force:
        rebuild_catalog(docs_dir, base_url=base_url)
    else:
        print("[info] No new or updated episodes found; catalog unchanged.")

    return updated_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Incrementally sync Notion podcast DBs to Kindle EPUB3 + OPDS")
    parser.add_argument("--docs", default="docs", help="GitHub Pages docs directory")
    parser.add_argument(
        "--base-url",
        default="https://laichacola.github.io/kindle-podcast-library",
        help="Public GitHub Pages base URL",
    )
    parser.add_argument("--force", action="store_true", help="Force rebuild all episodes")
    args = parser.parse_args()

    token = os.getenv("NOTION_TOKEN", "").strip()
    if not token:
        raise SystemExit("Error: NOTION_TOKEN environment variable is required.")

    count = sync_all(Path(args.docs), args.base_url, token, force=args.force)
    print(f"[done] Synced {count} episode(s).")


if __name__ == "__main__":
    main()
