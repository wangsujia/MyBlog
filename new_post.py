#!/usr/bin/env python3
"""
Scaffold a new Markdown blog post in content/posts/.
Usage:
  python3 new_post.py "如何设计高可用的缓存层" --slug cache-ha --lang zh --visibility public --tags Architecture,Backend
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
from pathlib import Path

POSTS_DIR = Path(__file__).resolve().parent / "content" / "posts"


def make_slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"[\s_]+", "-", s)
    return s or f"post-{dt.date.today().strftime('%Y%m%d')}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new bilingual blog post.")
    parser.add_argument("title", help="Article title")
    parser.add_argument("--slug", default="", help="URL slug (English recommended)")
    parser.add_argument("--lang", choices=["zh", "en"], default="zh")
    parser.add_argument("--visibility", choices=["public", "internal"], default="public")
    parser.add_argument("--tags", default="Engineering", help="Comma-separated tags")
    parser.add_argument("--translation-key", default="", help="Shared key to link ZH & EN pair")
    args = parser.parse_args()

    today = dt.date.today().isoformat()
    slug = args.slug or make_slug(args.title)
    filename = f"{today}-{slug}.md"
    target = POSTS_DIR / filename

    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SystemExit(f"File already exists: {target}")

    tags_list = [t.strip() for t in args.tags.split(",") if t.strip()]
    tags_yaml = ", ".join(tags_list)

    template = f"""---
title: "{args.title}"
subtitle: ""
slug: "{slug}"
date: "{today}"
lang: "{args.lang}"
visibility: "{args.visibility}"
translation_key: "{args.translation_key}"
tags: [{tags_yaml}]
draft: false
---

在这里开始撰写正文。

## 小节标题

> Medium 风格的引用区块，适合放核心观点或工程原则。

```python
def hello():
    print("Hello, Ink & Systems!")
```
"""
    target.write_text(template, encoding="utf-8")
    print(f"Created: {target}")


if __name__ == "__main__":
    main()
