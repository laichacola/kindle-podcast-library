from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

SCREEN_WIDTH = 1264
SCREEN_HEIGHT = 1680

SHOW_META: Dict[str, Dict[str, str]] = {
    "huberman": {
        "name": "Huberman Lab Summaries",
        "banner": "HUBERMAN LAB",
        "tagline": "NEUROSCIENCE · HEALTH · PROTOCOLS",
        "author": "Andrew Huberman (Summary)",
        "folder": "Huberman Lab",
    },
    "allin": {
        "name": "All-In Podcast Summaries",
        "banner": "ALL-IN PODCAST",
        "tagline": "TECH · MARKETS · AI · GEOPOLITICS",
        "author": "All-In Podcast (Summary)",
        "folder": "All-In Podcast",
    },
}

FONT_CANDIDATES_REGULAR = [
    "fonts/LXGWWenKai-Regular.ttf",
    "/Users/zipfung/.gemini/antigravity/scratch/kindle-daily-brief/fonts/LXGWWenKai-Regular.ttf",
    "/Users/zipfung/.gemini/antigravity/brain/3df33c36-64ee-43a8-88b2-c73e7b46a040/scratch/kindle-kit/LXGWWenKai-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]

FONT_CANDIDATES_BOLD = [
    "fonts/LXGWWenKai-Medium.ttf",
    "/Users/zipfung/.gemini/antigravity/scratch/kindle-daily-brief/fonts/LXGWWenKai-Medium.ttf",
    "/Users/zipfung/.gemini/antigravity/brain/3df33c36-64ee-43a8-88b2-c73e7b46a040/scratch/kindle-kit/LXGWWenKai-Medium.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]

TOKEN_RE = re.compile(r"[A-Za-z0-9$%.,:/+-]+|\s+|.")
NO_LINE_START = set(",.;:!?)]}，。、；：！？）】》」』…")

EPUB_CSS = """
body {
  margin: 0.6em 0.85em;
  line-height: 1.7;
  color: #000000;
}
h1 {
  font-size: 1.5em;
  line-height: 1.3;
  border-bottom: 2px solid #000;
  padding-bottom: 0.25em;
  margin: 0.35em 0 0.7em 0;
}
h2 {
  font-size: 1.25em;
  line-height: 1.35;
  border-bottom: 1px solid #333;
  padding-bottom: 0.2em;
  margin: 1.1em 0 0.55em 0;
}
h3 {
  font-size: 1.08em;
  line-height: 1.4;
  margin: 1.0em 0 0.4em 0;
}
p {
  margin: 0.45em 0 0.65em 0;
}
ul, ol {
  margin: 0.4em 0 0.7em 0;
  padding-left: 1.45em;
}
li {
  margin: 0.28em 0;
}
code {
  font-family: monospace;
  font-size: 0.9em;
  border: 1px solid #999;
  padding: 0 0.25em;
}
pre {
  font-family: monospace;
  font-size: 0.85em;
  border: 1px solid #444;
  padding: 0.6em;
  white-space: pre-wrap;
  margin: 0.7em 0;
}
hr {
  border: none;
  border-top: 1px solid #666;
  margin: 1.1em 0;
}
blockquote, .quote-box {
  border-left: 4px solid #000;
  padding: 0.45em 0.85em;
  margin: 0.85em 0;
  background-color: #f3f3f3;
}
.meta-card {
  border-top: 2px solid #000;
  border-bottom: 2px solid #000;
  padding: 0.6em 0;
  margin: 0.6em 0 1em 0;
  font-size: 0.92em;
}
.tag {
  display: inline-block;
  border: 1px solid #000;
  padding: 0.05em 0.4em;
  margin: 0.15em 0.25em 0.15em 0;
  font-size: 0.82em;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 0.8em 0;
  font-size: 0.9em;
}
th, td {
  border: 1px solid #444;
  padding: 0.35em 0.45em;
  text-align: left;
  vertical-align: top;
}
th {
  background-color: #eaeaea;
  font-weight: bold;
}
.cover-wrap {
  text-align: center;
  margin: 0;
  padding: 0;
}
.cover-wrap img {
  max-width: 100%;
  max-height: 100%;
}
"""


def _find_font(candidates: Sequence[str]) -> str:
    base = Path(__file__).resolve().parent
    for cand in candidates:
        p = Path(cand)
        if not p.is_absolute():
            p = base / p
        if p.exists():
            return str(p)
    raise FileNotFoundError(f"No usable CJK font found in: {candidates}")


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int) -> List[str]:
    text = " ".join((text or "").split())
    if not text:
        return []
    tokens = TOKEN_RE.findall(text)
    lines: List[str] = []
    cur = ""
    for tok in tokens:
        if not cur and tok.isspace():
            continue
        cand = cur + tok
        if font.getlength(cand) <= max_width or (
            len(tok) == 1 and tok in NO_LINE_START and font.getlength(cand) <= max_width + 12
        ):
            cur = cand
        else:
            if cur.strip():
                lines.append(cur.rstrip())
                if len(lines) >= max_lines:
                    last = lines[-1]
                    while last and font.getlength(last + "…") > max_width:
                        last = last[:-1]
                    lines[-1] = last.rstrip() + "…"
                    return lines
                cur = tok.lstrip()
            else:
                part = ""
                for ch in tok:
                    if font.getlength(part + ch) <= max_width:
                        part += ch
                    else:
                        if part:
                            lines.append(part)
                            if len(lines) >= max_lines:
                                last = lines[-1]
                                while last and font.getlength(last + "…") > max_width:
                                    last = last[:-1]
                                lines[-1] = last.rstrip() + "…"
                                return lines
                        part = ch
                cur = part
    if cur.strip() and len(lines) < max_lines:
        lines.append(cur.rstrip())
    return lines


def render_cover(
    out_png: Path,
    show: str,
    title: str,
    date_str: str,
    duration: str,
    guest_or_lineup: str,
    topics: List[str],
    summary: str,
) -> Path:
    reg_path = _find_font(FONT_CANDIDATES_REGULAR)
    bold_path = _find_font(FONT_CANDIDATES_BOLD)
    meta = SHOW_META[show]

    f_banner = ImageFont.truetype(bold_path, 48)
    f_tag_en = ImageFont.truetype(reg_path, 22)
    f_date = ImageFont.truetype(bold_path, 28)
    f_title = ImageFont.truetype(bold_path, 62)
    f_guest = ImageFont.truetype(reg_path, 30)
    f_pill = ImageFont.truetype(bold_path, 23)
    f_sum_hdr = ImageFont.truetype(bold_path, 26)
    f_sum = ImageFont.truetype(reg_path, 28)
    f_footer = ImageFont.truetype(reg_path, 22)

    img = Image.new("L", (SCREEN_WIDTH, SCREEN_HEIGHT), 255)
    draw = ImageDraw.Draw(img)

    M = 74
    W = SCREEN_WIDTH - 2 * M

    # Outer frame accent
    draw.rectangle([36, 36, SCREEN_WIDTH - 36, SCREEN_HEIGHT - 36], outline=30, width=3)

    # Top show banner (inverted black for Huberman, double-bordered crisp style for All-In)
    y = 74
    if show == "huberman":
        draw.rectangle([M, y, M + W, y + 126], fill=15)
        draw.text((M + 34, y + 20), meta["banner"], font=f_banner, fill=255)
        draw.text((M + 36, y + 82), meta["tagline"], font=f_tag_en, fill=210)
    else:
        draw.rectangle([M, y, M + W, y + 126], fill=242, outline=0, width=5)
        draw.rectangle([M, y, M + 22, y + 126], fill=0)
        draw.text((M + 46, y + 20), meta["banner"], font=f_banner, fill=0)
        draw.text((M + 48, y + 82), meta["tagline"], font=f_tag_en, fill=60)
    y += 162

    # Date & Duration row
    date_line = date_str or "UNDATED"
    if duration:
        date_line += f"   ·   {duration}"
    draw.text((M, y), date_line, font=f_date, fill=40)
    y += 50
    draw.line([M, y, M + W, y], fill=0, width=3)
    y += 42

    # Main Episode Title
    title_lines = _wrap_text(title, f_title, W, max_lines=5)
    for line in title_lines:
        draw.text((M, y), line, font=f_title, fill=0)
        y += 80
    y += 16

    # Guest / Lineup
    if guest_or_lineup:
        g_lines = _wrap_text(guest_or_lineup, f_guest, W, max_lines=2)
        for line in g_lines:
            draw.text((M, y), line, font=f_guest, fill=65)
            y += 42
        y += 20

    # Topic pills
    if topics:
        px = M
        py = y
        for topic in topics[:6]:
            label = f" {topic} "
            pw = int(f_pill.getlength(label)) + 20
            if px + pw > M + W:
                px = M
                py += 46
            draw.rectangle([px, py, px + pw, py + 36], outline=0, width=2, fill=248)
            draw.text((px + 10, py + 5), label, font=f_pill, fill=0)
            px += pw + 14
        y = py + 62

    # Executive Summary box anchored cleanly in lower half
    box_top = max(y + 18, 960)
    box_bottom = SCREEN_HEIGHT - 130
    if summary and box_top < box_bottom - 140:
        draw.rectangle([M, box_top, M + W, box_top + 4], fill=0)
        sy = box_top + 24
        draw.text((M, sy), "EXECUTIVE SUMMARY · 核心提要", font=f_sum_hdr, fill=0)
        sy += 48
        max_sum_lines = max(3, (box_bottom - sy - 20) // 44)
        for line in _wrap_text(summary, f_sum, W, max_lines=max_sum_lines):
            draw.text((M, sy), line, font=f_sum, fill=35)
            sy += 44

    # Footer
    fy = SCREEN_HEIGHT - 102
    draw.line([M, fy - 16, M + W, fy - 16], fill=160, width=1)
    draw.text((M, fy), f"NOTION KNOWLEDGE EDITION  ·  {meta['name']}", font=f_footer, fill=80)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, format="PNG", optimize=True)
    return out_png


def _unescape_notion(text: str) -> str:
    text = text.replace("\\\\$", "$").replace("\\$", "$")
    text = text.replace("\\[", "[").replace("\\]", "]").replace("\\|", "|")
    text = re.sub(r'<date\s+start="([^"]+)"(?:\s+end="([^"]+)")?\s*/?>', lambda m: f"{m.group(1)} – {m.group(2)}" if m.group(2) else m.group(1), text)
    return text


def _inline_md_to_xhtml(text: str) -> str:
    text = _unescape_notion(text)
    # Protect existing safe inline HTML tags from Notion markdown (<b>, <i>, <code>, <s>, <u>, <br/>)
    placeholders: List[str] = []

    def _stash(raw_html: str) -> str:
        idx = len(placeholders)
        placeholders.append(raw_html)
        return f"\x00PH{idx}\x00"

    # Markdown links [label](url)
    def _link_repl(m: re.Match) -> str:
        lbl = _inline_md_to_xhtml(m.group(1))
        href = html.escape(m.group(2).strip(), quote=True)
        return _stash(f'<a href="{href}">{lbl}</a>')

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _link_repl, text)

    # Inline `code`
    text = re.sub(
        r"`([^`]+)`",
        lambda m: _stash(f"<code>{html.escape(m.group(1))}</code>"),
        text,
    )

    # Stash known Notion inline tags cleanly
    def _tag_repl(m: re.Match) -> str:
        slash = m.group(1) or ""
        tag = m.group(2).lower()
        if tag == "b":
            return _stash(f"<{slash}strong>")
        if tag == "i":
            return _stash(f"<{slash}em>")
        if tag in ("code", "strong", "em", "u", "s", "sub", "sup"):
            return _stash(f"<{slash}{tag}>")
        if tag == "br":
            return _stash("<br/>")
        return ""

    text = re.sub(r"<(/?)(b|i|strong|em|code|u|s|sub|sup|br)\b[^>]*/?>", _tag_repl, text, flags=re.I)

    # Markdown **bold** and *italic*
    text = re.sub(r"\*\*([^*]+)\*\*", lambda m: _stash(f"<strong>{html.escape(m.group(1))}</strong>"), text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", lambda m: _stash(f"<em>{html.escape(m.group(1))}</em>"), text)

    # Escape any remaining raw XML chars
    text = html.escape(text, quote=False)

    # Restore placeholders (iteratively in case links contained bold/code)
    for _ in range(3):
        if "\x00PH" not in text:
            break
        text = re.sub(r"\x00PH(\d+)\x00", lambda m: placeholders[int(m.group(1))], text)

    return text


def _blocks_to_xhtml(md_text: str) -> str:
    lines = md_text.splitlines()
    out: List[str] = []
    i = 0
    n = len(lines)

    def _close_lists(stack: List[str]) -> None:
        while stack:
            out.append(f"</{stack.pop()}>")

    list_stack: List[str] = []
    list_indents: List[int] = []

    while i < n:
        raw = lines[i]
        stripped = raw.strip()

        # Blank line
        if not stripped:
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            i += 1
            continue

        # <quote> ... </quote> or <callout ...> ... </callout>
        if stripped.startswith("<quote>") or stripped.startswith("<callout"):
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            end_tag = "</quote>" if stripped.startswith("<quote>") else "</callout>"
            inner_lines: List[str] = []
            first = re.sub(r"^<(?:quote|callout[^>]*)>", "", stripped)
            if end_tag in first:
                inner_lines.append(first.replace(end_tag, ""))
                i += 1
            else:
                if first.strip():
                    inner_lines.append(first)
                i += 1
                while i < n and end_tag not in lines[i]:
                    inner_lines.append(lines[i])
                    i += 1
                if i < n:
                    tail = lines[i].split(end_tag, 1)[0]
                    if tail.strip():
                        inner_lines.append(tail)
                    i += 1
            paras = [p.strip() for p in "\n".join(inner_lines).split("\n\n") if p.strip()]
            q_html = "".join(f"<p>{_inline_md_to_xhtml(p.replace(chr(10), ' '))}</p>" for p in paras)
            out.append(f'<div class="quote-box">{q_html}</div>')
            continue

        # Fenced code block
        if stripped.startswith("```"):
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            code_lines: List[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre>{html.escape(chr(10).join(code_lines))}</pre>")
            continue

        # Horizontal rule
        if re.match(r"^[-*_]{3,}$", stripped):
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            out.append("<hr/>")
            i += 1
            continue

        # Headings
        hm = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if hm:
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            lvl = min(4, len(hm.group(1)))
            out.append(f"<h{lvl}>{_inline_md_to_xhtml(hm.group(2).strip())}</h{lvl}>")
            i += 1
            continue

        # Markdown table
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1].strip()):
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            body_rows = []
            while i < n and lines[i].strip().startswith("|"):
                body_rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th_html = "".join(f"<th>{_inline_md_to_xhtml(c)}</th>" for c in header_cells)
            tr_html = "".join(
                "<tr>" + "".join(f"<td>{_inline_md_to_xhtml(c)}</td>" for c in r) + "</tr>"
                for r in body_rows
            )
            out.append(f"<table><thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>")
            continue

        # Bullet / numbered list
        lm = re.match(r"^(\s*)(?:([-*+])|(\d+)\.)\s+(.+)$", raw)
        if lm:
            indent = len(lm.group(1).replace("\t", "  "))
            ltype = "ul" if lm.group(2) else "ol"
            content = lm.group(4).strip()

            if not list_stack:
                list_stack.append(ltype)
                list_indents.append(indent)
                out.append(f"<{ltype}>")
            elif indent > list_indents[-1]:
                list_stack.append(ltype)
                list_indents.append(indent)
                out.append(f"<{ltype}>")
            else:
                while len(list_indents) > 1 and indent < list_indents[-1]:
                    out.append(f"</{list_stack.pop()}>")
                    list_indents.pop()
                if list_stack[-1] != ltype:
                    out.append(f"</{list_stack.pop()}>")
                    list_indents.pop()
                    list_stack.append(ltype)
                    list_indents.append(indent)
                    out.append(f"<{ltype}>")

            out.append(f"<li>{_inline_md_to_xhtml(content)}</li>")
            i += 1
            continue

        # Blockquote (> ...)
        if stripped.startswith("> "):
            while list_stack:
                out.append(f"</{list_stack.pop()}>")
                list_indents.pop()
            q_lines = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{_inline_md_to_xhtml(' '.join(q_lines))}</p></blockquote>")
            continue

        # Normal paragraph
        while list_stack:
            out.append(f"</{list_stack.pop()}>")
            list_indents.pop()
        out.append(f"<p>{_inline_md_to_xhtml(stripped)}</p>")
        i += 1

    while list_stack:
        out.append(f"</{list_stack.pop()}>")
        list_indents.pop()

    return "\n".join(out)


def _split_h2_sections(md_content: str) -> List[Tuple[str, str]]:
    """Split markdown into chapters at top-level ## headings for crisp KOReader TOC navigation."""
    sections: List[Tuple[str, str]] = []
    cur_title: Optional[str] = None
    cur_lines: List[str] = []

    for line in md_content.splitlines():
        m = re.match(r"^##\s+(.+)$", line.strip())
        if m:
            if cur_title is not None or any(l.strip() for l in cur_lines):
                sections.append((cur_title or "Overview", "\n".join(cur_lines).strip()))
            cur_title = _unescape_notion(m.group(1).strip())
            cur_lines = []
        else:
            cur_lines.append(line)

    if cur_title is not None or any(l.strip() for l in cur_lines):
        sections.append((cur_title or "Content", "\n".join(cur_lines).strip()))
    return sections


def _xhtml_doc(title: str, body: str) -> str:
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="zh-Hant">
<head>
  <meta charset="utf-8"/>
  <title>{html.escape(title, quote=True)}</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
{body}
</body>
</html>
"""


def parse_notion_fetch_json(path: Path) -> Dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    text = raw.get("text", "")

    # Auto-detect show from ancestor-path or path field
    path_name = raw.get("path", "")
    if "all-in" in path_name.lower() or "All-In Podcast" in text:
        show = "allin"
    else:
        show = "huberman"

    props: Dict[str, Any] = {}
    pm = re.search(r"<properties>\s*(\{.*?\})\s*</properties>", text, flags=re.S)
    if pm:
        try:
            props = json.loads(pm.group(1))
        except Exception:
            props = {}

    cm = re.search(r"<content>\s*(.*?)\s*</content>", text, flags=re.S)
    content_md = cm.group(1).strip() if cm else text

    title = _unescape_notion(props.get("Episode") or raw.get("title") or path.stem)
    date_str = props.get("date:Date:start") or ""
    duration = props.get("Duration") or ""
    summary = _unescape_notion(props.get("Summary") or "")
    guest = _unescape_notion(props.get("Guest") or props.get("Lineup") or "")
    topics = props.get("Topics") or props.get("Key Themes") or []
    if isinstance(topics, str):
        try:
            topics = json.loads(topics)
        except Exception:
            topics = [t.strip() for t in topics.split(",") if t.strip()]
    episode_link = props.get("Episode Link") or ""
    notion_url = props.get("url") or raw.get("url") or ""
    edited = raw.get("page_last_edited_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    return {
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


def _slugify(date_str: str, title: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-").lower()
    clean = clean[:52].rstrip("-") or "episode"
    prefix = date_str if re.match(r"^\d{4}-\d{2}-\d{2}$", date_str) else "undated"
    return f"{prefix}-{clean}"


def build_episode_epub(ep: Dict[str, Any], docs_dir: Path) -> Dict[str, Any]:
    show = ep["show"]
    show_meta = SHOW_META[show]
    title = ep["title"]
    date_str = ep.get("date", "")
    slug = _slugify(date_str, title)

    book_dir = docs_dir / "books" / show
    book_dir.mkdir(parents=True, exist_ok=True)
    cover_path = book_dir / f"{slug}.png"
    epub_path = book_dir / f"{slug}.epub"
    meta_path = book_dir / f"{slug}.json"

    render_cover(
        out_png=cover_path,
        show=show,
        title=title,
        date_str=date_str,
        duration=ep.get("duration", ""),
        guest_or_lineup=ep.get("guest", ""),
        topics=ep.get("topics", []),
        summary=ep.get("summary", ""),
    )

    book_title = f"[{date_str}] {title}" if date_str else title
    book_id = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'kindle-podcast-library/{show}/{slug}')}"
    modified = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    chapters: List[Tuple[str, str, str]] = [
        ("cover.xhtml", "封面", _xhtml_doc(book_title, '<div class="cover-wrap"><img src="cover.png" alt="Cover"/></div>'))
    ]

    # Intro / Metadata header on first content section
    sections = _split_h2_sections(ep["content_md"])
    for idx, (sec_title, sec_md) in enumerate(sections, 1):
        body_parts: List[str] = []
        if idx == 1:
            tags_html = "".join(f'<span class="tag">{html.escape(t)}</span>' for t in ep.get("topics", []))
            meta_bits = []
            if date_str:
                meta_bits.append(f"<strong>Date:</strong> {html.escape(date_str)}")
            if ep.get("duration"):
                meta_bits.append(f"<strong>Duration:</strong> {html.escape(ep['duration'])}")
            if ep.get("guest"):
                meta_bits.append(f"<strong>Host/Guest:</strong> {html.escape(ep['guest'])}")
            body_parts.append(f"<h1>{html.escape(title)}</h1>")
            body_parts.append(
                f'<div class="meta-card">{" · ".join(meta_bits)}'
                + (f"<div style=\"margin-top:0.35em\">{tags_html}</div>" if tags_html else "")
                + "</div>"
            )
        body_parts.append(f"<h2>{html.escape(sec_title)}</h2>")
        body_parts.append(_blocks_to_xhtml(sec_md))
        chapters.append((f"sec{idx:02d}.xhtml", sec_title, _xhtml_doc(sec_title, "\n".join(body_parts))))

    nav_items = "\n".join(
        f'      <li><a href="{fname}">{html.escape(lbl)}</a></li>' for fname, lbl, _ in chapters
    )
    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-Hant">
<head><meta charset="utf-8"/><title>目錄</title></head>
<body>
  <nav epub:type="toc" id="toc">
    <h1>目錄</h1>
    <ol>
{nav_items}
    </ol>
  </nav>
</body>
</html>
"""

    ncx_points = "\n".join(
        f"""    <navPoint id="np-{i}" playOrder="{i}">
      <navLabel><text>{html.escape(lbl)}</text></navLabel>
      <content src="{fname}"/>
    </navPoint>"""
        for i, (fname, lbl, _) in enumerate(chapters, 1)
    )
    toc_ncx = f"""<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="{book_id}"/>
    <meta name="dtb:depth" content="1"/>
  </head>
  <docTitle><text>{html.escape(book_title)}</text></docTitle>
  <navMap>
{ncx_points}
  </navMap>
</ncx>
"""

    manifest = [
        '    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="css" href="style.css" media-type="text/css"/>',
        '    <item id="cover-img" href="cover.png" media-type="image/png" properties="cover-image"/>',
    ]
    spine = []
    for i, (fname, _, _) in enumerate(chapters, 1):
        manifest.append(f'    <item id="ch{i}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine.append(f'    <itemref idref="ch{i}"/>')

    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{book_id}</dc:identifier>
    <dc:title>{html.escape(book_title)}</dc:title>
    <dc:creator>{html.escape(show_meta["author"])}</dc:creator>
    <dc:language>zh-Hant</dc:language>
    <dc:description>{html.escape(ep.get("summary", ""))}</dc:description>
    <meta property="dcterms:modified">{modified}</meta>
    <meta name="cover" content="cover-img"/>
  </metadata>
  <manifest>
{chr(10).join(manifest)}
  </manifest>
  <spine toc="ncx">
{chr(10).join(spine)}
  </spine>
</package>
"""

    container = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", EPUB_CSS, compress_type=zipfile.ZIP_DEFLATED)
        zf.write(cover_path, "OEBPS/cover.png", compress_type=zipfile.ZIP_DEFLATED)
        for fname, _, content_xhtml in chapters:
            zf.writestr(f"OEBPS/{fname}", content_xhtml, compress_type=zipfile.ZIP_DEFLATED)

    sha256 = hashlib.sha256(epub_path.read_bytes()).hexdigest()[:16]
    record = {
        "show": show,
        "show_name": show_meta["name"],
        "folder": show_meta["folder"],
        "slug": slug,
        "title": title,
        "book_title": book_title,
        "date": date_str,
        "duration": ep.get("duration", ""),
        "guest": ep.get("guest", ""),
        "topics": ep.get("topics", []),
        "summary": ep.get("summary", ""),
        "episode_link": ep.get("episode_link", ""),
        "notion_url": ep.get("notion_url", ""),
        "edited": ep.get("edited", modified),
        "epub": f"books/{show}/{slug}.epub",
        "cover": f"books/{show}/{slug}.png",
        "sha256": sha256,
    }
    meta_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert Notion podcast episode into EPUB3 + Cover")
    parser.add_argument("--notion-json", help="Path to saved notion-fetch JSON file")
    parser.add_argument("--md", help="Path to plain markdown file (alternative to --notion-json)")
    parser.add_argument("--show", choices=["huberman", "allin"], help="Show key (auto-detected for --notion-json)")
    parser.add_argument("--title", default="", help="Episode title (for --md mode)")
    parser.add_argument("--date", default="", help="Release date YYYY-MM-DD (for --md mode)")
    parser.add_argument("--duration", default="", help="Episode duration")
    parser.add_argument("--guest", default="", help="Guest / Lineup")
    parser.add_argument("--summary", default="", help="Executive summary")
    parser.add_argument("--topics", default="", help="Comma-separated topics")
    parser.add_argument("--notion-url", default="", help="Original Notion page URL for deduplication")
    parser.add_argument("--docs", default="docs", help="Output GitHub Pages docs directory")
    args = parser.parse_args()

    if args.notion_json:
        ep = parse_notion_fetch_json(Path(args.notion_json))
        if args.show:
            ep["show"] = args.show
    elif args.md:
        if not args.show or not args.title:
            raise SystemExit("--md requires --show and --title")
        ep = {
            "show": args.show,
            "title": args.title,
            "date": args.date,
            "duration": args.duration,
            "guest": args.guest,
            "summary": args.summary,
            "topics": [t.strip() for t in args.topics.split(",") if t.strip()],
            "notion_url": args.notion_url,
            "content_md": Path(args.md).read_text(encoding="utf-8"),
        }
    else:
        raise SystemExit("Provide either --notion-json or --md")

    rec = build_episode_epub(ep, Path(args.docs))
    print(f"[ok] {rec['show']} | {rec['date']} | {rec['title']} -> {rec['epub']}")


if __name__ == "__main__":
    main()
