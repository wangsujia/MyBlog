---
title: "[内部示例] 研发环境排障手册与服务拓扑备忘"
subtitle: "本文标记为 visibility: internal —— 仅在内网构建版 (dist/internal) 中可见"
slug: "internal-runbook-sample"
date: "2026-12-10"
lang: "zh"
visibility: "internal"
tags: [Internal, DevOps, Runbook]
draft: false
---

这篇文章用于演示 **内外网内容隔离机制**。

当你执行 `python3 build.py --target public` 时，这篇文档会被**完全过滤掉**，不会出现在公网目录 `dist/public`、RSS 订阅或搜索索引中；当你执行 `python3 build.py --target internal` 时，它会自动带上醒目的 **Internal** 标签，供内网环境或个人私有网络查阅。

## 本地快速验证隔离效果

你可以在终端对比两个构建目录的产出文件：

```bash
python3 build.py --target all
ls dist/public/posts/
ls dist/internal/posts/
```

你会看到 `internal-runbook-sample` 仅存在于 `dist/internal/posts/` 中。

## 常见内网服务清单模板

| 服务名称 | 内网地址 | 备注 |
| --- | --- | --- |
| Blog Internal | `http://blog.internal.local` | 本站内网完整版 |
| Git Mirror | `http://git.internal.local` | 内网代码镜像仓库 |
| Metrics Dashboard | `http://grafana.internal.local` | 监控面板 |
