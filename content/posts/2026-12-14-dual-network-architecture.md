---
title: "个人技术博客兼容内外网的工程实践：内容隔离、安全访问与双模部署"
subtitle: "如何用同一套代码仓库，安全、优雅地服务公网读者与公司内网 / 家庭局域网访问"
slug: "dual-network-blog-architecture"
date: "2026-12-14"
lang: "zh"
visibility: "public"
tags: [Architecture, DevOps, Network]
draft: false
---

很多工程师在搭建个人技术博客时，很快会遇到一个非常现实的需求：**有些文章适合公开发布到互联网**（如开源项目总结、通用架构思考、英文技术笔记）；而另一些笔记则**只适合在内网查阅**（如公司内部排障 Runbook、家庭实验室拓扑、尚未脱敏的实验记录）。

如果在公网和内网维护两套完全不同的博客，同步成本极高；如果混在一起只靠前端密码遮挡，又存在源码泄露风险。最优雅的解法，是在**构建期做物理隔离，在网络层做分流部署**。

## 一、构建期物理隔离：一套源码，两个产物

在本项目中，每篇 Markdown 文章的 Frontmatter 都支持 `visibility` 字段：

- `visibility: public`：公网与内网构建产物都会包含。
- `visibility: internal`：**仅出现在 `dist/internal`**，在 `dist/public` 构建阶段会被彻底跳过，连 HTML、RSS 与搜索索引中都不会留下任何痕迹。

```yaml
---
title: "内部集群排障 Runbook"
visibility: "internal"   # 构建 public 时完全不会输出该文件
---
```

这种方式保证了哪怕你把 `dist/public` 直接推送到 GitHub Pages 或 Cloudflare Pages，也绝对不会意外暴露内网文档。

## 二、三种最实用的内外网兼容部署模式

根据你拥有的基础设施条件，可以在以下三种方案中选择最顺手的一种：

| 方案 | 适用场景 | 优点 | 注意事项 |
| --- | --- | --- | --- |
| **方案 A：静态双发（推荐）** | 公网 Cloudflare/GitHub Pages + 内网 Nginx/NAS | 零公网服务器成本、绝对安全、极速访问 | 需配置两条发布命令或 CI Job |
| **方案 B：单机 Nginx + 内网穿透 / 组网** | 家庭 NAS / Mac Mini / 局域网服务器 | 一台机器统一托管，支持自动构建 | 推荐配合 Tailscale / Cloudflare Tunnel，避免直接暴露家庭公网 IP |
| **方案 C：Split-Horizon DNS（分流解析）** | 有自有域名 + 路由器/内网 DNS | 内外网使用**同一个域名**，内网直连快且可看内部文章 | 需在公网与内网 DNS 分别配置 A/CNAME 记录 |

## 三、推荐落地架构：零公网端口暴露

如果你在家里或实验室有一台常开机器（例如 NAS、树莓派或旧 Mac），同时希望公网能访问公开文章、内网和手机外出时能看全部文章，推荐这个极简组合：

1. **公网公开站**：通过 GitHub Actions 在 `main` 分支推送时运行 `python3 build.py --target public`，将 `dist/public` 发布到 Cloudflare Pages / Vercel / GitHub Pages。
2. **内网完整站**：在内网机器上通过 `docker` 或 `nginx` 直接挂载 `dist/internal`（仓库中已内置 `deploy/nginx.conf` 与 `deploy/Dockerfile`）。
3. **外出远程访问内网版**：使用 **Tailscale** 或 **ZeroTier** 组建加密虚拟局域网，无需在路由器上开放任何公网端口，即可用手机或笔记本安全访问完整的内网博客。

> [!NOTE]
> 如果涉及公司内部机密文档，请务必遵守所在企业的数据安全合规政策：不要将包含公司敏感信息的 Markdown 提交到个人公有 Git 仓库，可将内网专属文章放在独立的 Git Submodule 或企业内网 GitLab 仓库中，仅在构建内网版时合并。

## 四、使用内置 Nginx 配置快速托管

项目已提供开箱即用的 `deploy/nginx.conf`，开启了 Gzip 压缩、静态资源缓存以及安全响应头：

```nginx
server {
    listen 80;
    server_name blog.internal.local;
    root /usr/share/nginx/html;
    index index.html;

    location /static/ {
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location / {
        try_files $uri $uri/ =404;
    }
}
```

用最简单的静态产物承载最持久的内容，这正是技术博客能够陪伴你五年、十年的底气。
