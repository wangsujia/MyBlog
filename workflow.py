#!/usr/bin/env python3
"""
Core New / Edit / Check / Publish workflow engine for Ink & Systems.
Shared by both CLI (`blog.py`) and local Web Studio (`studio.py`).
Pure Python 3.9+ standard library (zero external dependencies).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from build import (
    CONFIG_PATH,
    POSTS_DIR,
    ROOT_DIR,
    STATIC_DIR,
    build_target,
    estimate_reading_time,
    parse_frontmatter,
)


def load_config() -> Dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def save_config(cfg: Dict[str, Any]) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sanitize_slug(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s or f"post-{dt.date.today().strftime('%Y%m%d')}"


def format_frontmatter(meta: Dict[str, Any]) -> str:
    def _q(val: Any) -> str:
        text = str(val or "").replace("\\", "\\\\").replace('"', '\\"')
        return f'"{text}"'

    tags = meta.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    tags_yaml = ", ".join(str(t).strip() for t in tags if str(t).strip())

    lines = [
        "---",
        f"title: {_q(meta.get('title', 'Untitled'))}",
        f"subtitle: {_q(meta.get('subtitle', ''))}",
        f"slug: {_q(meta.get('slug', ''))}",
        f"date: {_q(meta.get('date', dt.date.today().isoformat()))}",
        f"lang: {_q(meta.get('lang', 'zh'))}",
        f"visibility: {_q(meta.get('visibility', 'public'))}",
        f"translation_key: {_q(meta.get('translation_key', ''))}",
        f"tags: [{tags_yaml}]",
        f"draft: {'true' if bool(meta.get('draft', False)) else 'false'}",
        "---",
    ]
    return "\n".join(lines) + "\n\n"


def _post_record_from_file(md_file: Path) -> Dict[str, Any]:
    raw = md_file.read_text(encoding="utf-8")
    meta, body = parse_frontmatter(raw)
    lang = str(meta.get("lang") or "zh").lower()
    tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
    minutes, word_label = estimate_reading_time(body, lang)
    return {
        "filename": md_file.name,
        "path": str(md_file),
        "title": str(meta.get("title") or md_file.stem),
        "subtitle": str(meta.get("subtitle") or ""),
        "slug": str(meta.get("slug") or md_file.stem),
        "date": str(meta.get("date") or dt.date.today().isoformat()),
        "lang": lang,
        "visibility": str(meta.get("visibility") or "public").lower(),
        "translation_key": str(meta.get("translation_key") or ""),
        "tags": [str(t) for t in tags],
        "draft": bool(meta.get("draft", False)),
        "reading_minutes": minutes,
        "word_count_label": word_label,
        "body_md": body,
    }


def list_all_posts(include_body: bool = False) -> List[Dict[str, Any]]:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    records: List[Dict[str, Any]] = []
    for md_file in sorted(POSTS_DIR.glob("*.md")):
        rec = _post_record_from_file(md_file)
        if not include_body:
            rec.pop("body_md", None)
        records.append(rec)
    records.sort(key=lambda r: (r["date"], r["filename"]), reverse=True)
    return records


def get_post(filename: str) -> Dict[str, Any]:
    safe_name = Path(filename).name
    target = POSTS_DIR / safe_name
    if not target.exists():
        raise FileNotFoundError(f"Post not found: {safe_name}")
    return _post_record_from_file(target)


def find_post(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip().lower()
    posts = list_all_posts(include_body=False)
    for p in posts:
        if p["slug"].lower() == q or p["filename"].lower() == q:
            return p
    for p in posts:
        if q in p["slug"].lower() or q in p["title"].lower() or q in p["filename"].lower():
            return p
    return None


def create_post(
    *,
    title: str,
    subtitle: str = "",
    slug: str = "",
    date: str = "",
    lang: str = "zh",
    visibility: str = "public",
    tags: Optional[List[str]] = None,
    translation_key: str = "",
    draft: bool = True,
    body_md: str = "",
) -> Dict[str, Any]:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    post_date = date or dt.date.today().isoformat()
    post_slug = sanitize_slug(slug or title)

    existing_slugs = {p["slug"] for p in list_all_posts()}
    if post_slug in existing_slugs:
        suffix = 2
        while f"{post_slug}-{suffix}" in existing_slugs:
            suffix += 1
        post_slug = f"{post_slug}-{suffix}"

    filename = f"{post_date}-{post_slug}.md"
    target = POSTS_DIR / filename
    if target.exists():
        raise FileExistsError(f"Post file already exists: {filename}")

    if not body_md.strip():
        if lang == "en":
            body_md = (
                "Start writing your story here.\n\n"
                "## Section Title\n\n"
                "> A quiet blockquote for an engineering principle worth remembering.\n\n"
                "```python\n"
                "def hello() -> None:\n"
                '    print("Hello, Ink & Systems!")\n'
                "```\n"
            )
        else:
            body_md = (
                "在这里开始撰写正文。\n\n"
                "## 小节标题\n\n"
                "> Medium 风格的引用区块，适合放核心观点或工程原则。\n\n"
                "```python\n"
                "def hello() -> None:\n"
                '    print("Hello, Ink & Systems!")\n'
                "```\n"
            )

    meta = {
        "title": title.strip() or "Untitled",
        "subtitle": subtitle.strip(),
        "slug": post_slug,
        "date": post_date,
        "lang": lang if lang in ("zh", "en") else "zh",
        "visibility": visibility if visibility in ("public", "internal") else "public",
        "translation_key": translation_key.strip(),
        "tags": tags or ["Engineering"],
        "draft": bool(draft),
    }
    target.write_text(format_frontmatter(meta) + body_md.lstrip("\n"), encoding="utf-8")
    rebuild_all_silent()
    return _post_record_from_file(target)


def save_post(filename: str, meta: Dict[str, Any], body_md: str) -> Dict[str, Any]:
    safe_name = Path(filename).name
    target = POSTS_DIR / safe_name
    if not target.exists():
        raise FileNotFoundError(f"Post not found: {safe_name}")

    slug = sanitize_slug(str(meta.get("slug") or target.stem))
    # Prevent slug collision with other posts
    for other in list_all_posts():
        if other["filename"] != safe_name and other["slug"] == slug:
            raise ValueError(f"Slug '{slug}' is already used by {other['filename']}")

    clean_meta = {
        "title": str(meta.get("title") or "Untitled").strip(),
        "subtitle": str(meta.get("subtitle") or "").strip(),
        "slug": slug,
        "date": str(meta.get("date") or dt.date.today().isoformat()).strip(),
        "lang": "en" if str(meta.get("lang")).lower() == "en" else "zh",
        "visibility": "internal" if str(meta.get("visibility")).lower() == "internal" else "public",
        "translation_key": str(meta.get("translation_key") or "").strip(),
        "tags": meta.get("tags") or [],
        "draft": bool(meta.get("draft", False)),
    }
    target.write_text(format_frontmatter(clean_meta) + body_md.lstrip("\n"), encoding="utf-8")
    rebuild_all_silent()
    return _post_record_from_file(target)


def delete_post(filename: str) -> None:
    safe_name = Path(filename).name
    target = POSTS_DIR / safe_name
    if not target.exists():
        raise FileNotFoundError(f"Post not found: {safe_name}")
    target.unlink()
    rebuild_all_silent()


def create_translation_pair(source_filename: str) -> Dict[str, Any]:
    src = get_post(source_filename)
    target_lang = "en" if src["lang"] == "zh" else "zh"

    # Ensure source has a translation_key
    t_key = src["translation_key"] or re.sub(r"-(zh|en)$", "", src["slug"])
    if not src["translation_key"]:
        src["translation_key"] = t_key
        save_post(src["filename"], src, src["body_md"])

    base_slug = re.sub(r"-(zh|en)$", "", src["slug"])
    new_slug = f"{base_slug}-{target_lang}"
    new_title = (
        f"[EN Draft] {src['title']}" if target_lang == "en" else f"[中文草稿] {src['title']}"
    )
    return create_post(
        title=new_title,
        subtitle=src["subtitle"],
        slug=new_slug,
        date=src["date"],
        lang=target_lang,
        visibility=src["visibility"],
        tags=src["tags"],
        translation_key=t_key,
        draft=True,
        body_md=src["body_md"],
    )


def save_uploaded_image(orig_name: str, data: bytes) -> Dict[str, str]:
    ext = Path(orig_name).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"):
        ext = ".png"
    ym = dt.date.today().strftime("%Y%m")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = sanitize_slug(Path(orig_name).stem)[:32] or "image"
    rel_dir = Path("static") / "images" / "posts" / ym
    abs_dir = ROOT_DIR / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    final_name = f"{stamp}-{stem}{ext}"
    (abs_dir / final_name).write_bytes(data)

    # Copy into existing dist targets immediately so preview works right away
    for sub in ("public", "internal"):
        dist_img_dir = ROOT_DIR / "dist" / sub / rel_dir
        if (ROOT_DIR / "dist" / sub).exists():
            dist_img_dir.mkdir(parents=True, exist_ok=True)
            (dist_img_dir / final_name).write_bytes(data)

    rel_from_post = f"../../static/images/posts/{ym}/{final_name}"
    return {
        "filename": final_name,
        "path": f"static/images/posts/{ym}/{final_name}",
        "markdown": f"![{stem}]({rel_from_post})",
        "url": f"/static/images/posts/{ym}/{final_name}",
    }


def rebuild_all_silent() -> None:
    cfg = load_config()
    for t in ("public", "internal"):
        build_target(cfg, t)


# ---------------------------------------------------------------------------
# Pre-Push Safety Audit & Isolation Check
# ---------------------------------------------------------------------------

def run_checks(build_first: bool = True) -> Dict[str, Any]:
    cfg = load_config()
    errors: List[str] = []
    warnings: List[str] = []
    info: List[str] = []

    posts = list_all_posts(include_body=True)
    seen_slugs: Dict[str, str] = {}
    internal_slugs: List[str] = []

    for p in posts:
        fname = p["filename"]
        if not p["title"].strip():
            errors.append(f"{fname}: 缺少标题 (title)")
        if p["lang"] not in ("zh", "en"):
            errors.append(f"{fname}: lang 必须是 'zh' 或 'en'，当前为 '{p['lang']}'")
        if p["visibility"] not in ("public", "internal"):
            errors.append(f"{fname}: visibility 必须是 'public' 或 'internal'")
        if p["slug"] in seen_slugs:
            errors.append(f"{fname}: slug '{p['slug']}' 与 {seen_slugs[p['slug']]} 重复")
        seen_slugs[p["slug"]] = fname

        if p["visibility"] == "internal" and not p["draft"]:
            internal_slugs.append(p["slug"])

        # Warn on external image URLs that may fail on intranet
        ext_imgs = re.findall(r"!\[[^\]]*\]\((https?://[^)]+)\)", p["body_md"])
        if ext_imgs:
            warnings.append(
                f"{fname}: 检测到 {len(ext_imgs)} 张外链图片，内网离线环境可能无法加载，建议改为本地 static/images/ 上传。"
            )

    pub_cfg = cfg.get("publish", {})
    if pub_cfg.get("block_internal_in_public_repo") and internal_slugs:
        errors.append(
            "配置开启了 block_internal_in_public_repo=true，但仓库中存在 internal 文章："
            + ", ".join(internal_slugs)
        )

    if build_first and not errors:
        pub_dir = build_target(cfg, "public")
        int_dir = build_target(cfg, "internal")
        info.append(f"构建成功：public -> {pub_dir.relative_to(ROOT_DIR)}, internal -> {int_dir.relative_to(ROOT_DIR)}")

        # Strict leak audit on dist/public
        pub_posts_dir = pub_dir / "posts"
        pub_index_text = (pub_dir / "index.html").read_text(encoding="utf-8")
        pub_rss_text = (pub_dir / "rss.xml").read_text(encoding="utf-8")
        pub_search_text = (pub_dir / "search-index.json").read_text(encoding="utf-8")

        for slug in internal_slugs:
            if (pub_posts_dir / slug).exists():
                errors.append(f"严重安全告警：internal 文章 '{slug}' 泄露到了 dist/public/posts/！")
            if slug in pub_index_text or slug in pub_rss_text or slug in pub_search_text:
                errors.append(f"严重安全告警：internal 文章 '{slug}' 出现在公网索引或 RSS 中！")

        if not errors:
            info.append(
                f"隔离审计通过：共检查 {len(posts)} 篇文章（其中 {len(internal_slugs)} 篇 internal），0 泄露。"
            )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "stats": {
            "total": len(posts),
            "published_public": sum(1 for p in posts if not p["draft"] and p["visibility"] == "public"),
            "published_internal": sum(1 for p in posts if not p["draft"] and p["visibility"] == "internal"),
            "drafts": sum(1 for p in posts if p["draft"]),
        },
    }


# ---------------------------------------------------------------------------
# Git & Dual-Network Push Pipeline
# ---------------------------------------------------------------------------

def _run_cmd(cmd: List[str], check: bool = False) -> Tuple[int, str]:
    env = dict(**__import__("os").environ)
    env.setdefault("GIT_TERMINAL_PROMPT", "0")
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed ({' '.join(cmd)}):\n{proc.stdout}")
    return proc.returncode, proc.stdout.strip()


def get_git_status() -> Dict[str, Any]:
    is_repo = (ROOT_DIR / ".git" / "HEAD").exists()
    if not is_repo:
        return {
            "is_repo": False,
            "branch": "",
            "remotes": {},
            "changes": [],
            "clean": True,
        }

    code, branch = _run_cmd(["git", "symbolic-ref", "--short", "HEAD"])
    if code != 0 or not branch:
        _, branch = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    _, status_out = _run_cmd(["git", "status", "--porcelain"])
    _, remote_out = _run_cmd(["git", "remote", "-v"])

    remotes: Dict[str, str] = {}
    for line in remote_out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] not in remotes:
            remotes[parts[0]] = parts[1]

    changes = [line for line in status_out.splitlines() if line.strip()]
    return {
        "is_repo": True,
        "branch": branch or "main",
        "remotes": remotes,
        "changes": changes,
        "clean": len(changes) == 0,
    }


def setup_git_repo(remote_url: str = "", remote_name: str = "origin", branch: str = "main") -> List[str]:
    logs: List[str] = []
    if not (ROOT_DIR / ".git" / "HEAD").exists():
        code, out = _run_cmd(["git", "init", "-b", branch, "--template="])
        logs.append(out or f"Initialized git repository on branch '{branch}'.")
        if code != 0:
            raise RuntimeError(out)

    if remote_url:
        code, _ = _run_cmd(["git", "remote", "get-url", remote_name])
        if code == 0:
            _run_cmd(["git", "remote", "set-url", remote_name, remote_url], check=True)
            logs.append(f"Updated remote '{remote_name}' -> {remote_url}")
        else:
            _run_cmd(["git", "remote", "add", remote_name, remote_url], check=True)
            logs.append(f"Added remote '{remote_name}' -> {remote_url}")

    hook_path = install_pre_push_hook()
    logs.append(f"Installed pre-push safety hook -> {hook_path.relative_to(ROOT_DIR)}")
    return logs


def install_pre_push_hook() -> Path:
    hooks_dir = ROOT_DIR / ".githooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook_file = hooks_dir / "pre-push"
    hook_content = """#!/bin/sh
# Ink & Systems pre-push safety guard
# Activated via: git config core.hooksPath .githooks
set -e
echo "[pre-push] Running Ink & Systems safety & isolation check..."
python3 blog.py check
"""
    hook_file.write_text(hook_content, encoding="utf-8")
    hook_file.chmod(0o755)
    if (ROOT_DIR / ".git" / "HEAD").exists():
        _run_cmd(["git", "config", "core.hooksPath", ".githooks"])
    return hook_file


def publish_site(
    *,
    target: str = "all",
    message: str = "",
    dry_run: bool = False,
    skip_git: bool = False,
) -> Dict[str, Any]:
    """
    Full Publish Pipeline:
      1. Safety audit & dual-target build
      2. Git commit & push (triggers public Pages / CI deploy)
      3. Optional Intranet push (rsync / local_copy / custom_command)
    """
    logs: List[str] = []
    cfg = load_config()
    pub_cfg = cfg.get("publish", {})

    # Step 1: Audit + Build
    check_res = run_checks(build_first=True)
    for line in check_res["info"]:
        logs.append(f"[check] {line}")
    for warn in check_res["warnings"]:
        logs.append(f"[warn]  {warn}")
    if not check_res["ok"]:
        for err in check_res["errors"]:
            logs.append(f"[error] {err}")
        return {"ok": False, "logs": logs, "check": check_res}

    # Step 2: Git commit + push (Public / Source repo)
    if target in ("all", "public") and not skip_git:
        git_state = get_git_status()
        if not git_state["is_repo"]:
            logs.append("[git] 尚未初始化 Git 仓库。可运行 `python3 blog.py remote <你的仓库URL>` 一键初始化并绑定远端。")
        else:
            prefix = pub_cfg.get("auto_commit_prefix", "content")
            commit_msg = message.strip() or f"{prefix}: publish blog update ({dt.datetime.now().strftime('%Y-%m-%d %H:%M')})"
            remote = pub_cfg.get("git_remote", "origin")
            branch = pub_cfg.get("git_branch", git_state["branch"] or "main")

            if not git_state["clean"]:
                if dry_run:
                    logs.append(f"[dry-run] git add -A && git commit -m \"{commit_msg}\"")
                else:
                    _run_cmd(["git", "add", "-A"], check=True)
                    code, out = _run_cmd(["git", "commit", "-m", commit_msg])
                    logs.append(f"[git commit] {out}")
                    if code != 0 and "nothing to commit" not in out.lower():
                        return {"ok": False, "logs": logs, "check": check_res}
            else:
                logs.append("[git] 工作区无新增未提交变更。")

            if remote in git_state["remotes"]:
                if dry_run:
                    logs.append(f"[dry-run] git push -u {remote} {branch}")
                else:
                    code, out = _run_cmd(["git", "push", "-u", remote, branch])
                    logs.append(f"[git push] {out or 'Pushed successfully.'}")
                    if code != 0:
                        return {"ok": False, "logs": logs, "check": check_res}
            else:
                logs.append(
                    f"[git] 本地提交已完成，但尚未配置远端 '{remote}'。"
                    f"绑定方式：python3 blog.py remote https://github.com/<你的用户名>/<仓库名>.git"
                )

    # Step 3: Intranet Push Channel (Optional, configurable in blog.config.json)
    if target in ("all", "internal"):
        int_push = pub_cfg.get("internal_push", {})
        if not int_push.get("enabled"):
            logs.append(
                "[internal] 内网自动推送当前未启用（dist/internal 已构建就绪）。"
                "如需自动同步到内网服务器/NAS，请在 blog.config.json 的 publish.internal_push 中开启。"
            )
        else:
            mode = int_push.get("mode", "rsync")
            src_dir = str((ROOT_DIR / "dist" / "internal").resolve()) + "/"
            if mode == "rsync":
                dest = int_push.get("destination", "").strip()
                if not dest:
                    logs.append("[error] internal_push.destination 未填写。")
                    return {"ok": False, "logs": logs, "check": check_res}
                cmd = ["rsync", "-avz", "--delete", src_dir, dest]
                if dry_run:
                    logs.append(f"[dry-run] {' '.join(cmd)}")
                else:
                    code, out = _run_cmd(cmd)
                    logs.append(f"[rsync] {out}")
                    if code != 0:
                        return {"ok": False, "logs": logs, "check": check_res}
            elif mode == "local_copy":
                dest_path = Path(int_push.get("local_copy_dir", "").strip())
                if not str(dest_path):
                    logs.append("[error] internal_push.local_copy_dir 未填写。")
                    return {"ok": False, "logs": logs, "check": check_res}
                if dry_run:
                    logs.append(f"[dry-run] copy dist/internal -> {dest_path}")
                else:
                    if dest_path.exists():
                        shutil.rmtree(dest_path)
                    shutil.copytree(ROOT_DIR / "dist" / "internal", dest_path)
                    logs.append(f"[local_copy] 已同步 dist/internal -> {dest_path}")
            elif mode == "command":
                custom = int_push.get("custom_command", "").strip()
                if not custom:
                    logs.append("[error] internal_push.custom_command 未填写。")
                    return {"ok": False, "logs": logs, "check": check_res}
                if dry_run:
                    logs.append(f"[dry-run] sh -c {custom!r}")
                else:
                    code, out = _run_cmd(["sh", "-c", custom])
                    logs.append(f"[command] {out}")
                    if code != 0:
                        return {"ok": False, "logs": logs, "check": check_res}

    return {"ok": True, "logs": logs, "check": check_res}
