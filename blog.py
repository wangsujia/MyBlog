#!/usr/bin/env python3
"""
Ink & Systems — Unified CLI for New / Edit / Preview / Check / Publish workflow.

Examples:
  python3 blog.py studio                                  # 启动本地预览 + 可视化写作发布台 (/studio)
  python3 blog.py new "分布式缓存笔记" --lang zh --open    # 新建文章并直接打开编辑
  python3 blog.py list                                    # 查看全部文章（含草稿与内网文章）
  python3 blog.py edit dual-network                       # 用编辑器打开匹配的文章
  python3 blog.py pair 2026-12-14-dual-network...md       # 一键生成另一语言配对稿
  python3 blog.py check                                   # 执行构建与公网防泄露审计
  python3 blog.py publish -m "feat: add new essay"        # 安全自检 -> 构建 -> Git提交推送 -> 内网同步
  python3 blog.py remote https://github.com/u/repo.git    # 绑定远程仓库并安装 pre-push 保护钩子
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

from build import build_target
from studio import run_studio_server
from workflow import (
    create_post,
    create_translation_pair,
    find_post,
    list_all_posts,
    load_config,
    publish_site,
    run_checks,
    setup_git_repo,
)


def open_in_editor(file_path: str) -> None:
    editor = os.environ.get("EDITOR")
    candidates = [editor] if editor else []
    candidates += ["cursor", "code", "open"]
    for cmd in candidates:
        if cmd and shutil.which(cmd):
            subprocess.Popen([cmd, file_path])
            print(f"[edit] 已使用 `{cmd}` 打开: {file_path}")
            return
    print(f"[edit] 请手动编辑文件: {file_path}")


def cmd_list(_args: argparse.Namespace) -> int:
    posts = list_all_posts(include_body=False)
    if not posts:
        print("暂无文章。运行 `python3 blog.py new \"你的标题\"` 创建第一篇。")
        return 0
    print(f"{'DATE':<12} {'LANG':<5} {'VIS':<9} {'STATE':<7} {'SLUG':<36} TITLE")
    print("-" * 100)
    for p in posts:
        state = "draft" if p["draft"] else "pub"
        print(
            f"{p['date']:<12} {p['lang']:<5} {p['visibility']:<9} {state:<7} "
            f"{p['slug'][:35]:<36} {p['title']}"
        )
    print(f"\n共 {len(posts)} 篇文章。")
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    title = args.title
    if not title:
        title = input("文章标题 (Title): ").strip()
        if not title:
            print("已取消：标题不能为空。")
            return 1

    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    rec = create_post(
        title=title,
        subtitle=args.subtitle,
        slug=args.slug,
        lang=args.lang,
        visibility=args.visibility,
        tags=tags,
        translation_key=args.translation_key,
        draft=args.draft,
    )
    print(f"[new] 已创建文章: {rec['path']}")
    print(f"      slug={rec['slug']}  lang={rec['lang']}  visibility={rec['visibility']}  draft={rec['draft']}")
    if args.open:
        open_in_editor(rec["path"])
    return 0


def cmd_edit(args: argparse.Namespace) -> int:
    rec = find_post(args.query)
    if not rec:
        print(f"[edit] 未找到匹配 '{args.query}' 的文章。可先运行 `python3 blog.py list` 查看。")
        return 1
    open_in_editor(rec["path"])
    return 0


def cmd_pair(args: argparse.Namespace) -> int:
    rec = find_post(args.query)
    if not rec:
        print(f"[pair] 未找到匹配 '{args.query}' 的源文章。")
        return 1
    pair = create_translation_pair(rec["filename"])
    print(f"[pair] 已创建双语配对草稿: {pair['path']} (lang={pair['lang']}, translation_key={pair['translation_key']})")
    if args.open:
        open_in_editor(pair["path"])
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    cfg = load_config()
    targets = ["public", "internal"] if args.target == "all" else [args.target]
    for t in targets:
        build_target(cfg, t)
    return 0


def cmd_check(_args: argparse.Namespace) -> int:
    res = run_checks(build_first=True)
    for line in res["info"]:
        print(f"[OK]    {line}")
    for warn in res["warnings"]:
        print(f"[WARN]  {warn}")
    for err in res["errors"]:
        print(f"[ERROR] {err}")
    return 0 if res["ok"] else 1


def cmd_publish(args: argparse.Namespace) -> int:
    res = publish_site(
        target=args.target,
        message=args.message,
        dry_run=args.dry_run,
        skip_git=args.skip_git,
    )
    for line in res["logs"]:
        print(line)
    return 0 if res["ok"] else 1


def cmd_remote(args: argparse.Namespace) -> int:
    logs = setup_git_repo(remote_url=args.url, remote_name=args.name, branch=args.branch)
    for line in logs:
        print(f"[git] {line}")
    return 0


def cmd_studio(args: argparse.Namespace) -> int:
    run_studio_server(target=args.target, host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blog.py",
        description="Ink & Systems 统一工作流 CLI（新建 / 编辑 / 预览 / 审计 / 推送）",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_studio = sub.add_parser("studio", help="启动本地博客预览与可视化写作发布工作台 (/studio)")
    p_studio.add_argument("--target", choices=["public", "internal"], default="internal")
    p_studio.add_argument("--host", default="127.0.0.1")
    p_studio.add_argument("--port", type=int, default=8000)
    p_studio.set_defaults(func=cmd_studio)

    p_list = sub.add_parser("list", help="列出所有文章（含草稿与内网专属）")
    p_list.set_defaults(func=cmd_list)

    p_new = sub.add_parser("new", help="新建 Markdown 文章")
    p_new.add_argument("title", nargs="?", default="", help="文章标题（留空则交互输入）")
    p_new.add_argument("--subtitle", default="", help="副标题")
    p_new.add_argument("--slug", default="", help="URL slug（推荐英文短横线）")
    p_new.add_argument("--lang", choices=["zh", "en"], default="zh")
    p_new.add_argument("--visibility", choices=["public", "internal"], default="public")
    p_new.add_argument("--tags", default="Engineering", help="逗号分隔标签")
    p_new.add_argument("--translation-key", default="", help="双语互链 Key")
    p_new.add_argument("--draft", action="store_true", help="创建为草稿（不立即发布）")
    p_new.add_argument("--open", action="store_true", help="创建后立即用编辑器打开")
    p_new.set_defaults(func=cmd_new)

    p_edit = sub.add_parser("edit", help="按 slug/标题/文件名快速打开文章编辑")
    p_edit.add_argument("query", help="slug、文件名或标题关键词")
    p_edit.set_defaults(func=cmd_edit)

    p_pair = sub.add_parser("pair", help="为已有文章一键创建另一语言的配对草稿")
    p_pair.add_argument("query", help="源文章的 slug、文件名或关键词")
    p_pair.add_argument("--open", action="store_true", help="创建后立即打开")
    p_pair.set_defaults(func=cmd_pair)

    p_build = sub.add_parser("build", help="构建静态站点产物")
    p_build.add_argument("--target", choices=["all", "public", "internal"], default="all")
    p_build.set_defaults(func=cmd_build)

    p_check = sub.add_parser("check", help="推送前安全与公网防泄露审计")
    p_check.set_defaults(func=cmd_check)

    p_pub = sub.add_parser("publish", help="全流程发布：自检 -> 构建 -> Git 提交推送 -> 内网同步")
    p_pub.add_argument("-m", "--message", default="", help="Git Commit 提交说明")
    p_pub.add_argument("--target", choices=["all", "public", "internal"], default="all")
    p_pub.add_argument("--dry-run", action="store_true", help="仅预演，不真正执行 commit/push/sync")
    p_pub.add_argument("--skip-git", action="store_true", help="跳过 Git 提交与推送，仅构建与内网同步")
    p_pub.set_defaults(func=cmd_publish)

    p_remote = sub.add_parser("remote", help="初始化 Git 仓库、绑定远端地址并安装 pre-push 防泄露钩子")
    p_remote.add_argument("url", help="Git 远程仓库地址（如 GitHub / GitLab SSH 或 HTTPS）")
    p_remote.add_argument("--name", default="origin")
    p_remote.add_argument("--branch", default="main")
    p_remote.set_defaults(func=cmd_remote)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
