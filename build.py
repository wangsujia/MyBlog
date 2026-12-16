#!/usr/bin/env python3
"""
Ink & Systems — Zero-Dependency Static Blog Generator
Supports Chinese & English bilingual posts, Medium-inspired typography,
and dual-target builds (public extranet vs. internal intranet).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = ROOT_DIR / "blog.config.json"
CONTENT_DIR = ROOT_DIR / "content"
POSTS_DIR = CONTENT_DIR / "posts"
PAGES_DIR = CONTENT_DIR / "pages"
STATIC_DIR = ROOT_DIR / "static"


@dataclass
class Post:
    slug: str
    title: str
    subtitle: str
    date: str
    lang: str  # "zh" or "en"
    tags: List[str]
    visibility: str  # "public" or "internal"
    translation_key: str
    draft: bool
    summary: str
    body_md: str
    body_html: str = ""
    toc: List[Tuple[int, str, str]] = field(default_factory=list)
    reading_minutes: int = 1
    word_count_label: str = ""
    translation_peer: Optional["Post"] = None


# ---------------------------------------------------------------------------
# Frontmatter Parser (Zero External Dependencies)
# ---------------------------------------------------------------------------

def parse_frontmatter(raw: str) -> Tuple[Dict[str, object], str]:
    text = raw.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text

    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.DOTALL)
    if not match:
        return {}, text

    fm_block, body = match.group(1), match.group(2)
    meta: Dict[str, object] = {}
    current_list_key: Optional[str] = None

    for line in fm_block.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if stripped.startswith("- ") and current_list_key is not None:
            val = _strip_quotes(stripped[2:].strip())
            meta[current_list_key].append(val)  # type: ignore[union-attr]
            continue

        if ":" in line:
            key, raw_val = line.split(":", 1)
            key = key.strip()
            val_str = raw_val.strip()
            current_list_key = None

            if val_str == "":
                meta[key] = []
                current_list_key = key
            elif val_str.startswith("[") and val_str.endswith("]"):
                inner = val_str[1:-1].strip()
                items = [_strip_quotes(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
                meta[key] = items
            elif val_str.lower() in ("true", "false"):
                meta[key] = val_str.lower() == "true"
            else:
                meta[key] = _strip_quotes(val_str)

    return meta, body


def _strip_quotes(s: str) -> str:
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


# ---------------------------------------------------------------------------
# Reading Time & Bilingual Word Count
# ---------------------------------------------------------------------------

def estimate_reading_time(md_text: str, lang: str) -> Tuple[int, str]:
    plain = re.sub(r"```.*?```", " ", md_text, flags=re.DOTALL)
    plain = re.sub(r"`[^`]+`", " ", plain)
    plain = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", plain)
    plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
    plain = re.sub(r"[#>*_~\-|]", " ", plain)

    cjk_chars = len(re.findall(r"[\u4e00-\u9fff\u3400-\u4dbf]", plain))
    latin_words = len(re.findall(r"[A-Za-z0-9_]+", plain))

    minutes = max(1, math.ceil(cjk_chars / 360.0 + latin_words / 220.0))
    if lang == "zh":
        total = cjk_chars + latin_words
        return minutes, f"约 {total} 字 · {minutes} 分钟阅读"
    return minutes, f"{minutes} min read"


# ---------------------------------------------------------------------------
# Markdown -> HTML Renderer (Editorial Grade, Pure Stdlib)
# ---------------------------------------------------------------------------

def slugify_heading(text: str, used: Dict[str, int]) -> str:
    cleaned = re.sub(r"<[^>]+>", "", text)
    cleaned = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", cleaned).strip().lower()
    slug = re.sub(r"[\s_]+", "-", cleaned) or "section"
    count = used.get(slug, 0)
    used[slug] = count + 1
    return slug if count == 0 else f"{slug}-{count + 1}"


# ---------------------------------------------------------------------------
# Offline LaTeX Math -> Editorial HTML Renderer (Zero External CDN)
# ---------------------------------------------------------------------------

LATEX_SYMBOLS: Dict[str, str] = {
    "times": "×", "cdot": "·", "div": "÷", "pm": "±", "mp": "∓",
    "approx": "≈", "neq": "≠", "ne": "≠", "le": "≤", "leq": "≤",
    "ge": "≥", "geq": "≥", "ll": "≪", "gg": "≫", "equiv": "≡",
    "sim": "∼", "simeq": "≃", "cong": "≅", "propto": "∝", "infty": "∞",
    "to": "→", "rightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔", "mapsto": "↦",
    "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆", "cup": "∪", "cap": "∩",
    "forall": "∀", "exists": "∃", "nabla": "∇", "partial": "∂",
    "sum": "∑", "prod": "∏", "int": "∫", "oint": "∮",
    "dots": "…", "ldots": "…", "cdots": "⋯", "vdots": "⋮",
    "langle": "⟨", "rangle": "⟩", "lceil": "⌈", "rceil": "⌉", "lfloor": "⌊", "rfloor": "⌋",
    "mid": "|", "parallel": "∥", "perp": "⊥", "circ": "∘", "oplus": "⊕", "otimes": "⊗",
    # Greek lowercase
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν",
    "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ", "tau": "τ",
    "upsilon": "υ", "phi": "ϕ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    # Greek uppercase
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
    "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # Named functions (upright)
    "log": "log", "ln": "ln", "exp": "exp", "sin": "sin", "cos": "cos", "tan": "tan",
    "max": "max", "min": "min", "arg": "arg", "argmax": "arg max", "argmin": "arg min",
    "softmax": "softmax", "lim": "lim", "sup": "sup", "inf": "inf", "det": "det",
}

LATEX_UPRIGHT_FUNCS = {
    "log", "ln", "exp", "sin", "cos", "tan", "max", "min", "arg",
    "argmax", "argmin", "softmax", "lim", "sup", "inf", "det",
}


def _read_braced_arg(expr: str, pos: int) -> Tuple[str, int]:
    n = len(expr)
    while pos < n and expr[pos].isspace():
        pos += 1
    if pos >= n:
        return "", pos
    if expr[pos] == "{":
        depth = 0
        start = pos + 1
        i = pos
        while i < n:
            ch = expr[i]
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return expr[start:i], i + 1
            i += 1
        return expr[start:], n
    if expr[pos] == "\\":
        m = re.match(r"\\([A-Za-z]+|.)", expr[pos:])
        if m:
            return m.group(0), pos + len(m.group(0))
    return expr[pos], pos + 1


def _render_latex_nodes(expr: str) -> str:
    out: List[str] = []
    i = 0
    n = len(expr)

    while i < n:
        ch = expr[i]

        if ch.isspace():
            i += 1
            continue

        # Grouping braces {...}
        if ch == "{":
            inner, next_i = _read_braced_arg(expr, i)
            out.append(_render_latex_nodes(inner))
            i = next_i
            continue

        # Superscript / Subscript
        if ch in ("^", "_"):
            arg, next_i = _read_braced_arg(expr, i + 1)
            tag = "sup" if ch == "^" else "sub"
            out.append(f"<{tag}>{_render_latex_nodes(arg)}</{tag}>")
            i = next_i
            continue

        # Commands \...
        if ch == "\\":
            if i + 1 >= n:
                i += 1
                continue
            nxt = expr[i + 1]
            if not nxt.isalpha():
                # Spacing & escaped punctuation commands
                if nxt in (",", ";", ":"):
                    out.append("&thinsp;")
                elif nxt == " ":
                    out.append("&nbsp;")
                elif nxt == "\\":
                    out.append("<br />")
                elif nxt in ("{", "}", "%", "$", "&", "#", "_"):
                    out.append(html.escape(nxt))
                else:
                    out.append(html.escape(nxt))
                i += 2
                continue

            m = re.match(r"([A-Za-z]+)", expr[i + 1 :])
            cmd = m.group(1) if m else ""
            i = i + 1 + len(cmd)

            if cmd in ("left", "right", "big", "Big", "bigg", "Bigg"):
                while i < n and expr[i].isspace():
                    i += 1
                if i < n:
                    if expr[i] == ".":
                        i += 1
                    elif expr[i] == "\\" and i + 1 < n and expr[i + 1] in ("{", "}", "|"):
                        out.append(html.escape(expr[i + 1]))
                        i += 2
                    else:
                        out.append(html.escape(expr[i]))
                        i += 1
                continue

            if cmd == "frac" or cmd == "dfrac" or cmd == "tfrac":
                num, i = _read_braced_arg(expr, i)
                den, i = _read_braced_arg(expr, i)
                out.append(
                    f'<span class="math-frac">'
                    f'<span class="math-num">{_render_latex_nodes(num)}</span>'
                    f'<span class="math-den">{_render_latex_nodes(den)}</span>'
                    f"</span>"
                )
                continue

            if cmd == "sqrt":
                idx_html = ""
                while i < n and expr[i].isspace():
                    i += 1
                if i < n and expr[i] == "[":
                    end_b = expr.find("]", i + 1)
                    if end_b != -1:
                        idx_html = f'<sup class="math-root-idx">{_render_latex_nodes(expr[i + 1 : end_b])}</sup>'
                        i = end_b + 1
                rad, i = _read_braced_arg(expr, i)
                out.append(
                    f'<span class="math-sqrt">{idx_html}<span class="math-sqrt-sign">√</span>'
                    f'<span class="math-rad">{_render_latex_nodes(rad)}</span></span>'
                )
                continue

            if cmd in ("text", "textrm", "mathrm", "operatorname", "mathsf", "texttt"):
                arg, i = _read_braced_arg(expr, i)
                out.append(f'<span class="math-text">{html.escape(arg)}</span>')
                continue

            if cmd in ("mathbf", "boldsymbol", "bm"):
                arg, i = _read_braced_arg(expr, i)
                out.append(f'<strong class="math-text">{_render_latex_nodes(arg)}</strong>')
                continue

            if cmd in ("mathbb", "mathcal", "mathit"):
                arg, i = _read_braced_arg(expr, i)
                out.append(f'<span class="math-var">{html.escape(arg)}</span>')
                continue

            if cmd in ("quad", "qquad"):
                out.append("&emsp;" if cmd == "quad" else "&emsp;&emsp;")
                continue

            if cmd in LATEX_SYMBOLS:
                sym = LATEX_SYMBOLS[cmd]
                if cmd in LATEX_UPRIGHT_FUNCS:
                    out.append(f'<span class="math-fn">{sym}</span>')
                elif sym in ("×", "·", "÷", "±", "∓", "≈", "≠", "≤", "≥", "≪", "≫", "≡", "∼", "→", "←", "⇒", "⇔", "∈", "∉"):
                    out.append(f'<span class="math-op">{sym}</span>')
                else:
                    out.append(sym)
                continue

            out.append(f'<span class="math-text">{html.escape(cmd)}</span>')
            continue

        # Binary operators with editorial breathing room
        if ch in ("=", "+", "<", ">"):
            out.append(f'<span class="math-op">{html.escape(ch)}</span>')
            i += 1
            continue

        if ch == "-":
            # Unary minus at start or after '(' / operator vs binary minus
            prev_is_op = not out or out[-1].endswith(("(", "[", "{", 'math-op">', "<sup>", "<sub>"))
            if prev_is_op:
                out.append("−")
            else:
                out.append('<span class="math-op">−</span>')
            i += 1
            continue

        # Latin variable letters -> italic math variable
        if ch.isascii() and ch.isalpha():
            out.append(f'<var class="math-var">{ch}</var>')
            i += 1
            continue

        # Digits, punctuation, CJK characters -> upright
        out.append(html.escape(ch))
        i += 1

    return "".join(out)


def render_latex_math(expr: str, display: bool = False) -> str:
    inner = _render_latex_nodes(expr.strip())
    if display:
        return f'<div class="math-display" role="math">{inner}</div>'
    return f'<span class="math-inline" role="math">{inner}</span>'


def render_inline(text: str) -> str:
    tokens: List[str] = []

    def _stash(html_str: str) -> str:
        tokens.append(html_str)
        return f"\x00TOK{len(tokens) - 1}\x00"

    # 1. Extract inline code first so symbols inside aren't parsed
    s = re.sub(r"`([^`]+)`", lambda m: _stash(f"<code>{html.escape(m.group(1))}</code>"), text)

    # 2. Extract safe inline HTML tags (<br>, <br/>, <br />, <kbd>, <mark>, <sup>, <sub>)
    s = re.sub(r"<br\s*/?>", lambda _m: _stash("<br />"), s, flags=re.IGNORECASE)
    s = re.sub(
        r"<(/?(?:sup|sub|kbd|mark))>",
        lambda m: _stash(f"<{m.group(1).lower()}>"),
        s,
        flags=re.IGNORECASE,
    )

    # 3. Extract inline/display LaTeX math ($...$ and $$...$$) before escaping/emphasis
    s = re.sub(
        r"\$\$(.+?)\$\$",
        lambda m: _stash(render_latex_math(m.group(1), display=True)),
        s,
    )
    s = re.sub(
        r"(?<!\\)\$(?!\s)((?:\\.|[^$\\])+?)(?<!\s)\$",
        lambda m: _stash(render_latex_math(m.group(1), display=False)),
        s,
    )
    s = s.replace(r"\$", "$")

    # 4. Escape remaining raw HTML safely
    s = html.escape(s)

    # 5. Images inline
    s = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}" loading="lazy" />',
        s,
    )

    # 6. Links
    def _link_repl(m: re.Match[str]) -> str:
        label, href = m.group(1), m.group(2)
        ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
        return f'<a href="{href}"{ext}>{label}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, s)

    # 7. Bold + Italic + Strikethrough
    s = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"~~(.+?)~~", r"<del>\1</del>", s)

    # 8. Restore stashed HTML tokens (iterate in reverse so nested order stays safe)
    for idx in range(len(tokens) - 1, -1, -1):
        s = s.replace(f"\x00TOK{idx}\x00", tokens[idx])
    return s


def render_markdown(md_text: str) -> Tuple[str, List[Tuple[int, str, str]]]:
    lines = md_text.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    toc: List[Tuple[int, str, str]] = []
    used_ids: Dict[str, int] = {}

    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence_match = re.match(r"^```([A-Za-z0-9_+-]*)\s*$", stripped)
        if fence_match:
            lang = fence_match.group(1) or "text"
            code_lines: List[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # consume closing fence
            code_escaped = html.escape("\n".join(code_lines))
            out.append(
                f'<div class="code-block">'
                f'<div class="code-header">'
                f'<span class="code-lang">{html.escape(lang)}</span>'
                f'<button type="button" class="copy-code-btn">Copy</button>'
                f'</div>'
                f'<pre><code data-lang="{html.escape(lang)}">{code_escaped}</code></pre>'
                f'</div>'
            )
            continue

        # Horizontal rule
        if re.match(r"^(\*{3,}|-{3,}|_{3,})$", stripped):
            out.append("<hr />")
            i += 1
            continue

        # Headings
        h_match = re.match(r"^(#{1,4})\s+(.+?)\s*#*$", stripped)
        if h_match:
            level = len(h_match.group(1))
            raw_title = h_match.group(2).strip()
            hid = slugify_heading(raw_title, used_ids)
            rendered = render_inline(raw_title)
            if level in (2, 3):
                toc.append((level, hid, re.sub(r"<[^>]+>", "", rendered)))
            out.append(f'<h{level} id="{hid}">{rendered}</h{level}>')
            i += 1
            continue

        # Standalone image figure
        fig_match = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", stripped)
        if fig_match:
            alt, src = fig_match.group(1), fig_match.group(2)
            cap = f"<figcaption>{html.escape(alt)}</figcaption>" if alt else ""
            out.append(
                f'<figure><img src="{html.escape(src)}" alt="{html.escape(alt)}" loading="lazy" />{cap}</figure>'
            )
            i += 1
            continue

        # Blockquote / Callout
        if stripped.startswith(">"):
            bq_lines: List[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            first = bq_lines[0] if bq_lines else ""
            callout_match = re.match(r"^\[!(NOTE|TIP|INFO|WARNING)\]\s*(.*)$", first, flags=re.IGNORECASE)
            if callout_match:
                label = callout_match.group(1).upper()
                rest = ([callout_match.group(2)] if callout_match.group(2) else []) + bq_lines[1:]
                inner_html = "<br />".join(render_inline(l) for l in rest if l)
                out.append(f'<div class="callout"><strong>{label}</strong><br />{inner_html}</div>')
            else:
                paras = "\n".join(bq_lines).split("\n\n")
                bq_html = "".join(f"<p>{render_inline(p.replace(chr(10), ' '))}</p>" for p in paras if p.strip())
                out.append(f"<blockquote>{bq_html}</blockquote>")
            continue

        # Display Math Block ($$ ... $$)
        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                out.append(render_latex_math(stripped[2:-2], display=True))
                i += 1
                continue
            math_lines: List[str] = []
            first_rest = stripped[2:].strip()
            if first_rest:
                math_lines.append(first_rest)
            i += 1
            while i < n and not lines[i].strip().endswith("$$"):
                math_lines.append(lines[i])
                i += 1
            if i < n:
                end_part = lines[i].strip()[:-2].strip()
                if end_part:
                    math_lines.append(end_part)
                i += 1
            out.append(render_latex_math("\n".join(math_lines), display=True))
            continue

        # Markdown Table
        if "|" in stripped and i + 1 < n and re.match(r"^\|?[\s:-]+\|[\s|:-]*$", lines[i + 1].strip()):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            align_cells = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            alignments: List[str] = []
            for ac in align_cells:
                if ac.startswith(":") and ac.endswith(":"):
                    alignments.append("center")
                elif ac.endswith(":"):
                    alignments.append("right")
                else:
                    alignments.append("left")

            i += 2  # skip header + separator
            rows: List[List[str]] = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1

            def _align_attr(idx: int) -> str:
                al = alignments[idx] if idx < len(alignments) else "left"
                return f' style="text-align:{al}"' if al != "left" else ""

            thead = "".join(f"<th{_align_attr(idx)}>{render_inline(c)}</th>" for idx, c in enumerate(header_cells))
            tbody_rows = []
            for r in rows:
                cells = "".join(f"<td{_align_attr(idx)}>{render_inline(c)}</td>" for idx, c in enumerate(r))
                tbody_rows.append(f"<tr>{cells}</tr>")
            out.append(
                f'<div class="table-wrap"><table><thead><tr>{thead}</tr></thead>'
                f'<tbody>{"".join(tbody_rows)}</tbody></table></div>'
            )
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: List[str] = []
            while i < n and re.match(r"^[-*+]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*+]\s+", "", lines[i].strip())
                items.append(f"<li>{render_inline(item_text)}</li>")
                i += 1
            out.append(f"<ul>{''.join(items)}</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{render_inline(item_text)}</li>")
                i += 1
            out.append(f"<ol>{''.join(items)}</ol>")
            continue

        # Paragraph (collect consecutive plain lines)
        para_lines: List[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith("```")
                or cur.startswith("$$")
                or cur.startswith(">")
                or re.match(r"^#{1,4}\s+", cur)
                or re.match(r"^[-*+]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
                or re.match(r"^(\*{3,}|-{3,}|_{3,})$", cur)
            ):
                break
            para_lines.append(cur)
            i += 1
        out.append(f"<p>{render_inline(' '.join(para_lines))}</p>")

    return "\n".join(out), toc


# ---------------------------------------------------------------------------
# Content Loading
# ---------------------------------------------------------------------------

def load_posts(include_internal: bool) -> List[Post]:
    posts: List[Post] = []
    if not POSTS_DIR.exists():
        return posts

    for md_file in sorted(POSTS_DIR.glob("*.md")):
        raw = md_file.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        if meta.get("draft") is True:
            continue

        visibility = str(meta.get("visibility", "public")).lower()
        if visibility == "internal" and not include_internal:
            continue

        slug = str(meta.get("slug") or md_file.stem)
        title = str(meta.get("title") or slug)
        subtitle = str(meta.get("subtitle") or "")
        date_str = str(meta.get("date") or dt.date.today().isoformat())
        lang = str(meta.get("lang") or "zh").lower()
        tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
        translation_key = str(meta.get("translation_key") or "")
        summary = str(meta.get("summary") or subtitle or _auto_excerpt(body))

        body_html, toc = render_markdown(body)
        minutes, word_label = estimate_reading_time(body, lang)

        posts.append(
            Post(
                slug=slug,
                title=title,
                subtitle=subtitle,
                date=date_str,
                lang=lang,
                tags=[str(t) for t in tags],
                visibility=visibility,
                translation_key=translation_key,
                draft=False,
                summary=summary,
                body_md=body,
                body_html=body_html,
                toc=toc,
                reading_minutes=minutes,
                word_count_label=word_label,
            )
        )

    # Sort newest first
    posts.sort(key=lambda p: (p.date, p.slug), reverse=True)

    # Link bilingual translations sharing translation_key
    by_key: Dict[str, List[Post]] = {}
    for p in posts:
        if p.translation_key:
            by_key.setdefault(p.translation_key, []).append(p)
    for group in by_key.values():
        if len(group) >= 2:
            for p in group:
                peers = [other for other in group if other.slug != p.slug]
                if peers:
                    p.translation_peer = peers[0]

    return posts


def _auto_excerpt(body_md: str, limit: int = 160) -> str:
    clean = re.sub(r"```.*?```", " ", body_md, flags=re.DOTALL)
    clean = re.sub(r"[#>*`_\[\]\(\)!-]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean[:limit] + ("..." if len(clean) > limit else "")


def format_date(date_str: str, lang: str) -> str:
    try:
        d = dt.date.fromisoformat(date_str[:10])
    except ValueError:
        return date_str
    if lang == "en":
        return d.strftime("%b %d, %Y").replace(" 0", " ")
    return f"{d.year} 年 {d.month} 月 {d.day} 日"


# ---------------------------------------------------------------------------
# HTML Templates (Medium Editorial Layout)
# ---------------------------------------------------------------------------

SUN_MOON_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="4"></circle>'
    '<path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41'
    'M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"></path>'
    '</svg>'
)

SEARCH_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="11" cy="11" r="8"></circle>'
    '<line x1="21" y1="21" x2="16.65" y2="16.65"></line>'
    '</svg>'
)


def render_shell(
    *,
    config: dict,
    target_cfg: dict,
    page_title: str,
    description: str,
    rel_root: str,
    body_html: str,
    html_lang: str = "zh-CN",
    show_search: bool = False,
    show_progress: bool = False,
    active_nav: str = "home",
) -> str:
    site = config["site"]
    site_name = html.escape(site["name"])
    badge = target_cfg.get("site_badge", "")
    badge_html = f'<span class="env-badge">{html.escape(badge)}</span>' if badge else ""
    year = dt.date.today().year

    search_html = ""
    if show_search:
        search_html = (
            '<div class="header-search">'
            f"{SEARCH_SVG}"
            '<input id="search-input" type="search" placeholder="搜索文章 / Search posts..." aria-label="Search posts" />'
            "</div>"
        )

    progress_html = '<div id="reading-progress" class="reading-progress"></div>' if show_progress else ""
    font_btn_html = (
        '<button type="button" id="font-toggle" class="icon-btn" title="切换衬线/无衬线字体">'
        '<span class="btn-label">无衬线</span></button>'
        if show_progress
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="{html_lang}" data-theme="light" data-font="{html.escape(site.get('default_font', 'serif'))}">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(page_title)}</title>
  <meta name="description" content="{html.escape(description)}" />
  <link rel="stylesheet" href="{rel_root}static/css/medium.css" />
  <link rel="alternate" type="application/rss+xml" title="{site_name}" href="{rel_root}rss.xml" />
  <script>
    (function(){{
      var t = localStorage.getItem("blog_theme");
      if (t) document.documentElement.setAttribute("data-theme", t);
      else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches)
        document.documentElement.setAttribute("data-theme", "dark");
      var f = localStorage.getItem("blog_font");
      if (f) document.documentElement.setAttribute("data-font", f);
    }})();
  </script>
</head>
<body>
  {progress_html}
  <header class="site-header">
    <div class="header-inner">
      <a class="brand" href="{rel_root}index.html">
        <span class="brand-mark">IS</span>
        <span>{site_name}</span>
        {badge_html}
      </a>
      {search_html}
      <nav class="header-nav" aria-label="Primary">
        <a class="nav-link {'active' if active_nav == 'home' else ''}" href="{rel_root}index.html">文章 / Stories</a>
        <a class="nav-link {'active' if active_nav == 'about' else ''}" href="{rel_root}about/index.html">关于 / About</a>
        {font_btn_html}
        <button type="button" id="theme-toggle" class="icon-btn" title="切换深浅色主题">
          {SUN_MOON_SVG}
          <span class="btn-label">深色</span>
        </button>
      </nav>
    </div>
  </header>

  {body_html}

  <footer class="site-footer">
    <div class="footer-inner">
      <div>© {year} {html.escape(config['author']['name'])} · {site_name}</div>
      <div class="footer-links">
        <a href="{rel_root}index.html">Home</a>
        <a href="{rel_root}about/index.html">About</a>
        <a href="{rel_root}rss.xml">RSS</a>
      </div>
    </div>
  </footer>
  <script src="{rel_root}static/js/app.js"></script>
</body>
</html>
"""


def render_home_page(config: dict, target_cfg: dict, posts: List[Post]) -> str:
    site = config["site"]
    author = config["author"]

    # Collect tag frequencies
    tag_counts: Dict[str, int] = {}
    for p in posts:
        for t in p.tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
    sorted_tags = sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))

    zh_count = sum(1 for p in posts if p.lang == "zh")
    en_count = sum(1 for p in posts if p.lang == "en")

    cards_html: List[str] = []
    for p in posts:
        lang_label = "中文" if p.lang == "zh" else "English"
        internal_badge = '<span class="internal-pill">Internal</span>' if p.visibility == "internal" else ""
        tags_html = "".join(
            f'<button type="button" class="tag-pill" data-filter-tag="{html.escape(t)}">{html.escape(t)}</button>'
            for t in p.tags
        )
        search_blob = f"{p.title} {p.subtitle} {p.summary} {' '.join(p.tags)}"
        cards_html.append(
            f"""<article class="post-card" data-lang="{html.escape(p.lang)}" data-tags="{html.escape(','.join(p.tags))}" data-search="{html.escape(search_blob)}">
  <div class="post-card-meta-top">
    <img class="meta-avatar" src="{html.escape(author['avatar'])}" alt="{html.escape(author['name'])}" />
    <span class="meta-author">{html.escape(author['name'])}</span>
    <span class="meta-dot">·</span>
    <time datetime="{html.escape(p.date)}">{html.escape(format_date(p.date, p.lang))}</time>
    <span class="lang-pill">{lang_label}</span>
    {internal_badge}
  </div>
  <a class="post-card-link" href="posts/{html.escape(p.slug)}/index.html">
    <h2 class="post-card-title">{html.escape(p.title)}</h2>
    <p class="post-card-excerpt">{html.escape(p.summary)}</p>
  </a>
  <div class="post-card-footer">
    <div class="tag-list">{tags_html}</div>
    <span>{html.escape(p.word_count_label)}</span>
  </div>
</article>"""
        )

    sidebar_tags = "".join(
        f'<button type="button" class="tag-pill" data-filter-tag="{html.escape(t)}">{html.escape(t)}</button>'
        for t, _ in sorted_tags
    )

    author_links = "".join(
        f'<a href="{html.escape(l["url"])}" {"target=_blank rel=noopener" if l["url"].startswith("http") else ""}>{html.escape(l["label"])}</a>'
        for l in author.get("links", [])
    )

    target_note = (
        "当前为内网构建版本，包含标记为 <code>visibility: internal</code> 的内部技术文档。"
        if target_cfg.get("include_internal")
        else "纯静态零外部 CDN 依赖，同一份源码可分别输出公网版与内网版。"
    )

    body = f"""<main class="home-container">
  <section class="feed-column">
    <div class="hero-intro">
      <h1>{html.escape(site['name'])}</h1>
      <p class="hero-subtitle">{html.escape(site['subtitle_zh'])}</p>
      <p class="hero-subtitle-en">{html.escape(site['subtitle_en'])}</p>
    </div>

    <div class="filter-bar">
      <div class="filter-tabs" role="tablist" aria-label="Language filter">
        <button type="button" class="tab-btn active" data-lang="all">全部 All ({len(posts)})</button>
        <button type="button" class="tab-btn" data-lang="zh">中文 ({zh_count})</button>
        <button type="button" class="tab-btn" data-lang="en">English ({en_count})</button>
      </div>
      <div id="active-tag-indicator" class="active-tag-indicator">
        <span id="active-tag-name"></span>
        <button type="button" id="clear-tag-btn" class="clear-filter-btn">清除</button>
      </div>
    </div>

    <div class="post-feed">
      {''.join(cards_html)}
    </div>

    <div id="empty-state" class="empty-state">
      <p>没有找到匹配的文章 · No matching stories found.</p>
    </div>
  </section>

  <aside class="sidebar">
    <div class="sidebar-section author-card">
      <div class="author-card-header">
        <img class="author-avatar-lg" src="{html.escape(author['avatar'])}" alt="{html.escape(author['name'])}" />
        <div>
          <div class="author-name">{html.escape(author['name'])}</div>
          <div class="author-handle">{html.escape(author['handle'])}</div>
        </div>
      </div>
      <p class="author-bio">{html.escape(author['role_zh'])}</p>
      <p class="author-bio">{html.escape(author['role_en'])}</p>
      <div class="author-links">{author_links}</div>
    </div>

    <div class="sidebar-section">
      <h3 class="sidebar-title">主题标签 / Recommended Topics</h3>
      <div class="tag-list">{sidebar_tags}</div>
    </div>

    <div class="sidebar-section">
      <div class="sidebar-note">
        <strong>内外网双模构建 · Dual-Network Ready</strong>
        {target_note}
      </div>
    </div>
  </aside>
</main>"""

    return render_shell(
        config=config,
        target_cfg=target_cfg,
        page_title=site["name"],
        description=site["description"],
        rel_root="",
        body_html=body,
        html_lang="zh-CN",
        show_search=True,
        show_progress=False,
        active_nav="home",
    )


def render_post_page(
    config: dict,
    target_cfg: dict,
    post: Post,
    prev_post: Optional[Post],
    next_post: Optional[Post],
) -> str:
    author = config["author"]
    site = config["site"]
    rel_root = "../../"

    lang_label = "中文" if post.lang == "zh" else "English"
    internal_badge = '<span class="internal-pill">Internal Only</span>' if post.visibility == "internal" else ""

    translation_html = ""
    if post.translation_peer:
        peer = post.translation_peer
        if peer.lang == "en":
            prompt = "This story is also available in English."
            cta = f"Read in English →"
        else:
            prompt = "本文同时提供中文版本。"
            cta = "阅读中文版 →"
        translation_html = (
            f'<div class="translation-banner">'
            f'<span>{prompt}</span>'
            f'<a href="../{html.escape(peer.slug)}/index.html">{cta}</a>'
            f'</div>'
        )

    toc_html = ""
    if len(post.toc) >= 2:
        toc_items = "".join(
            f'<li><a class="toc-h{lvl}" href="#{html.escape(hid)}">{html.escape(label)}</a></li>'
            for lvl, hid, label in post.toc
        )
        toc_label = "目录 / On this page" if post.lang == "zh" else "On this page"
        toc_html = (
            f'<aside class="article-toc" aria-label="Table of contents">'
            f'<div class="toc-title">{toc_label}</div>'
            f'<ul class="toc-list">{toc_items}</ul>'
            f'</aside>'
        )

    tags_html = "".join(
        f'<a class="tag-pill" href="{rel_root}index.html?tag={html.escape(t)}">{html.escape(t)}</a>'
        for t in post.tags
    )

    nav_cards = ""
    if prev_post or next_post:
        left = (
            f'<a class="article-nav-card" href="../{html.escape(prev_post.slug)}/index.html">'
            f'<div class="article-nav-label">← 较新一篇 / Newer</div>'
            f'<div class="article-nav-title">{html.escape(prev_post.title)}</div></a>'
            if prev_post
            else "<div></div>"
        )
        right = (
            f'<a class="article-nav-card" href="../{html.escape(next_post.slug)}/index.html">'
            f'<div class="article-nav-label">较早一篇 / Older →</div>'
            f'<div class="article-nav-title">{html.escape(next_post.title)}</div></a>'
            if next_post
            else "<div></div>"
        )
        nav_cards = f'<nav class="article-nav" aria-label="Article navigation">{left}{right}</nav>'

    subtitle_html = f'<p class="article-subtitle">{html.escape(post.subtitle)}</p>' if post.subtitle else ""

    body = f"""<div class="article-layout">
  <article class="article-main">
    <header class="article-header">
      <div class="article-kicker">
        <span class="lang-pill">{lang_label}</span>
        {internal_badge}
      </div>
      <h1 class="article-title">{html.escape(post.title)}</h1>
      {subtitle_html}
      <div class="article-byline">
        <div class="byline-left">
          <img class="byline-avatar" src="{rel_root}{html.escape(author['avatar'])}" alt="{html.escape(author['name'])}" />
          <div>
            <div class="byline-name">{html.escape(author['name'])}</div>
            <div class="byline-meta">
              <time datetime="{html.escape(post.date)}">{html.escape(format_date(post.date, post.lang))}</time>
              <span>·</span>
              <span>{html.escape(post.word_count_label)}</span>
            </div>
          </div>
        </div>
      </div>
      {translation_html}
    </header>

    <div class="article-body" data-lang="{html.escape(post.lang)}">
      {post.body_html}
    </div>

    <footer class="article-footer">
      <div class="tag-list">{tags_html}</div>
      {nav_cards}
    </footer>
  </article>
  {toc_html}
</div>"""

    return render_shell(
        config=config,
        target_cfg=target_cfg,
        page_title=f"{post.title} — {site['name']}",
        description=post.summary,
        rel_root=rel_root,
        body_html=body,
        html_lang="zh-CN" if post.lang == "zh" else "en",
        show_search=False,
        show_progress=True,
        active_nav="home",
    )


def render_about_page(config: dict, target_cfg: dict) -> str:
    about_md = PAGES_DIR / "about.md"
    if about_md.exists():
        meta, body_md = parse_frontmatter(about_md.read_text(encoding="utf-8"))
        title = str(meta.get("title") or "关于 / About")
        subtitle = str(meta.get("subtitle") or "")
        body_html, _ = render_markdown(body_md)
    else:
        title = "关于 / About"
        subtitle = config["site"]["subtitle_zh"]
        body_html = f"<p>{html.escape(config['author']['role_zh'])}</p>"

    subtitle_html = f'<p class="article-subtitle">{html.escape(subtitle)}</p>' if subtitle else ""
    body = f"""<main class="page-container">
  <header class="article-header">
    <h1 class="article-title">{html.escape(title)}</h1>
    {subtitle_html}
  </header>
  <div class="article-body" data-lang="zh">
    {body_html}
  </div>
</main>"""

    return render_shell(
        config=config,
        target_cfg=target_cfg,
        page_title=f"{title} — {config['site']['name']}",
        description=config["site"]["description"],
        rel_root="../",
        body_html=body,
        html_lang="zh-CN",
        show_search=False,
        show_progress=False,
        active_nav="about",
    )


def render_rss(config: dict, target_cfg: dict, posts: List[Post]) -> str:
    site = config["site"]
    base = target_cfg["base_url"].rstrip("/")
    items = []
    for p in posts[:20]:
        link = f"{base}/posts/{p.slug}/index.html"
        items.append(
            f"""    <item>
      <title>{html.escape(p.title)}</title>
      <link>{html.escape(link)}</link>
      <guid>{html.escape(link)}</guid>
      <pubDate>{html.escape(p.date)}</pubDate>
      <description>{html.escape(p.summary)}</description>
    </item>"""
        )
    return f"""<?xml version="1.0" encoding="UTF-8" ?>
<rss version="2.0">
  <channel>
    <title>{html.escape(site['name'])}</title>
    <link>{html.escape(base)}</link>
    <description>{html.escape(site['description'])}</description>
{chr(10).join(items)}
  </channel>
</rss>
"""


# ---------------------------------------------------------------------------
# Build Pipeline
# ---------------------------------------------------------------------------

def build_target(config: dict, target_name: str) -> Path:
    targets = config["targets"]
    if target_name not in targets:
        raise ValueError(f"Unknown target '{target_name}'. Available: {list(targets.keys())}")

    target_cfg = targets[target_name]
    out_dir = ROOT_DIR / target_cfg["output_dir"]
    include_internal = bool(target_cfg.get("include_internal", False))

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy static assets (exclude local-only studio workbench)
    if STATIC_DIR.exists():
        shutil.copytree(
            STATIC_DIR,
            out_dir / "static",
            ignore=shutil.ignore_patterns("studio"),
        )

    posts = load_posts(include_internal=include_internal)

    # Home page
    (out_dir / "index.html").write_text(
        render_home_page(config, target_cfg, posts), encoding="utf-8"
    )

    # Article pages
    for idx, post in enumerate(posts):
        prev_post = posts[idx - 1] if idx > 0 else None
        next_post = posts[idx + 1] if idx + 1 < len(posts) else None
        post_dir = out_dir / "posts" / post.slug
        post_dir.mkdir(parents=True, exist_ok=True)
        (post_dir / "index.html").write_text(
            render_post_page(config, target_cfg, post, prev_post, next_post),
            encoding="utf-8",
        )

    # About page
    about_dir = out_dir / "about"
    about_dir.mkdir(parents=True, exist_ok=True)
    (about_dir / "index.html").write_text(
        render_about_page(config, target_cfg), encoding="utf-8"
    )

    # RSS & search index
    (out_dir / "rss.xml").write_text(
        render_rss(config, target_cfg, posts), encoding="utf-8"
    )
    search_index = [
        {
            "slug": p.slug,
            "title": p.title,
            "subtitle": p.subtitle,
            "summary": p.summary,
            "lang": p.lang,
            "tags": p.tags,
            "date": p.date,
            "visibility": p.visibility,
        }
        for p in posts
    ]
    (out_dir / "search-index.json").write_text(
        json.dumps(search_index, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"[build] target={target_name:<8} posts={len(posts):<3} "
        f"include_internal={str(include_internal):<5} -> {out_dir.relative_to(ROOT_DIR)}"
    )
    return out_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Ink & Systems static blog.")
    parser.add_argument(
        "--target",
        choices=["public", "internal", "all"],
        default="all",
        help="Build target: 'public' (extranet), 'internal' (intranet), or 'all' (default).",
    )
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    targets = ["public", "internal"] if args.target == "all" else [args.target]
    for t in targets:
        build_target(config, t)
    return 0


if __name__ == "__main__":
    sys.exit(main())
