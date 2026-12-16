(function () {
  "use strict";

  const state = {
    posts: [],
    currentFile: null,
    filter: "all",
    search: "",
    dirty: false,
    previewTimer: null,
  };

  const $ = (id) => document.getElementById(id);

  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove("show"), 2200);
  }

  function setDirty(isDirty) {
    state.dirty = isDirty;
    const status = $("save-status");
    status.textContent = isDirty ? "有未保存更改 · 按 ⌘S 保存" : "已保存并同步编译 ✓";
    status.classList.toggle("dirty", isDirty);
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      throw new Error(data.error || `HTTP ${res.status}`);
    }
    return data;
  }

  /* ---------- Sidebar Post List ---------- */
  function renderList() {
    const listEl = $("post-list");
    const q = state.search.trim().toLowerCase();
    const filtered = state.posts.filter((p) => {
      if (state.filter === "published" && p.draft) return false;
      if (state.filter === "draft" && !p.draft) return false;
      if (state.filter === "internal" && p.visibility !== "internal") return false;
      if (q) {
        const blob = `${p.title} ${p.slug} ${(p.tags || []).join(" ")}`.toLowerCase();
        if (!blob.includes(q)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      listEl.innerHTML = '<div style="padding:20px;text-align:center;color:#777;font-size:13px">暂无匹配文章</div>';
      return;
    }

    listEl.innerHTML = filtered
      .map((p) => {
        const active = p.filename === state.currentFile ? "active" : "";
        const langPill = `<span class="pill">${p.lang === "en" ? "EN" : "中文"}</span>`;
        const draftPill = p.draft ? '<span class="pill pill-draft">草稿</span>' : "";
        const intPill = p.visibility === "internal" ? '<span class="pill pill-internal">Internal</span>' : "";
        return `<button type="button" class="post-item ${active}" data-file="${escapeAttr(p.filename)}">
          <div class="post-item-title">${escapeHtml(p.title)}</div>
          <div class="post-item-meta">
            <span>${escapeHtml(p.date)}</span>
            ${langPill}${draftPill}${intPill}
          </div>
        </button>`;
      })
      .join("");

    listEl.querySelectorAll(".post-item").forEach((btn) => {
      btn.addEventListener("click", () => selectPost(btn.dataset.file));
    });
  }

  function escapeHtml(s) {
    return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function escapeAttr(s) {
    return escapeHtml(s).replace(/"/g, "&quot;");
  }

  async function loadPosts(selectFile) {
    const data = await api("/api/posts");
    state.posts = data.posts || [];
    renderList();
    const target = selectFile || state.currentFile || (state.posts[0] && state.posts[0].filename);
    if (target && state.posts.some((p) => p.filename === target)) {
      await selectPost(target);
    }
  }

  async function selectPost(filename) {
    if (state.dirty && state.currentFile && state.currentFile !== filename) {
      if (!confirm("当前文章有未保存更改，确定切换吗？")) return;
    }
    const post = await api(`/api/post?file=${encodeURIComponent(filename)}`);
    state.currentFile = post.filename;
    $("f-title").value = post.title || "";
    $("f-subtitle").value = post.subtitle || "";
    $("f-slug").value = post.slug || "";
    $("f-date").value = (post.date || "").slice(0, 10);
    $("f-lang").value = post.lang || "zh";
    $("f-visibility").value = post.visibility || "public";
    $("f-draft").value = post.draft ? "true" : "false";
    $("f-tags").value = (post.tags || []).join(", ");
    $("f-tkey").value = post.translation_key || "";
    $("f-body").value = post.body_md || "";
    $("view-post-link").href = `/posts/${encodeURIComponent(post.slug)}/index.html`;
    $("view-post-link").style.display = post.draft ? "none" : "inline-flex";

    setDirty(false);
    renderList();
    updatePreview();
  }

  /* ---------- Live Medium Preview ---------- */
  async function updatePreview() {
    $("p-title").textContent = $("f-title").value || "Untitled";
    $("p-subtitle").textContent = $("f-subtitle").value || "";
    $("p-subtitle").style.display = $("f-subtitle").value ? "block" : "none";
    const bodyEl = $("p-body");
    bodyEl.setAttribute("data-lang", $("f-lang").value || "zh");
    try {
      const res = await api("/api/preview", {
        method: "POST",
        body: JSON.stringify({ markdown: $("f-body").value }),
      });
      // Fix relative ../../static/ image paths so they load cleanly inside /studio
      bodyEl.innerHTML = (res.html || "").replaceAll("../../static/", "/static/");
    } catch (e) {
      bodyEl.innerHTML = `<p style="color:#c62828">Preview error: ${escapeHtml(e.message)}</p>`;
    }
  }

  function schedulePreview() {
    setDirty(true);
    clearTimeout(state.previewTimer);
    state.previewTimer = setTimeout(updatePreview, 180);
  }

  /* ---------- Save Current Post ---------- */
  async function saveCurrent() {
    if (!state.currentFile) return;
    const payload = {
      filename: state.currentFile,
      meta: {
        title: $("f-title").value,
        subtitle: $("f-subtitle").value,
        slug: $("f-slug").value,
        date: $("f-date").value,
        lang: $("f-lang").value,
        visibility: $("f-visibility").value,
        draft: $("f-draft").value === "true",
        tags: $("f-tags").value
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        translation_key: $("f-tkey").value,
      },
      body_md: $("f-body").value,
    };
    try {
      const saved = await api("/api/post", { method: "PUT", body: JSON.stringify(payload) });
      $("f-slug").value = saved.slug;
      $("view-post-link").href = `/posts/${encodeURIComponent(saved.slug)}/index.html`;
      $("view-post-link").style.display = saved.draft ? "none" : "inline-flex";
      setDirty(false);
      showToast("已保存并重新编译静态站点 ✓");
      const listData = await api("/api/posts");
      state.posts = listData.posts || [];
      renderList();
    } catch (e) {
      alert("保存失败: " + e.message);
    }
  }

  /* ---------- Image Upload & Paste ---------- */
  async function uploadImageFile(file) {
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const base64 = String(reader.result).split(",")[1];
        const res = await api("/api/upload-image", {
          method: "POST",
          body: JSON.stringify({ filename: file.name || "pasted.png", data_base64: base64 }),
        });
        insertAtCursor($("f-body"), "\n" + res.markdown + "\n");
        schedulePreview();
        showToast(`图片已保存到 ${res.path}`);
      } catch (e) {
        alert("图片上传失败: " + e.message);
      }
    };
    reader.readAsDataURL(file);
  }

  function insertAtCursor(textarea, text) {
    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    textarea.value = textarea.value.slice(0, start) + text + textarea.value.slice(end);
    textarea.selectionStart = textarea.selectionEnd = start + text.length;
    textarea.focus();
  }

  /* ---------- Modals ---------- */
  function openModal(id) {
    $(id).classList.add("open");
  }
  function closeModal(id) {
    $(id).classList.remove("open");
  }

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });

  /* ---------- New Post ---------- */
  $("new-post-btn").addEventListener("click", () => {
    $("n-title").value = "";
    $("n-subtitle").value = "";
    $("n-slug").value = "";
    openModal("new-modal");
    setTimeout(() => $("n-title").focus(), 40);
  });

  $("confirm-new-btn").addEventListener("click", async () => {
    const title = $("n-title").value.trim();
    if (!title) {
      alert("请填写文章标题");
      return;
    }
    try {
      const created = await api("/api/posts", {
        method: "POST",
        body: JSON.stringify({
          title,
          subtitle: $("n-subtitle").value,
          slug: $("n-slug").value,
          lang: $("n-lang").value,
          visibility: $("n-visibility").value,
          tags: $("n-tags").value
            .split(",")
            .map((t) => t.trim())
            .filter(Boolean),
          draft: $("n-draft").checked,
        }),
      });
      closeModal("new-modal");
      state.dirty = false;
      await loadPosts(created.filename);
      showToast("已创建新文章 ✓");
    } catch (e) {
      alert("创建失败: " + e.message);
    }
  });

  /* ---------- Translation Pair & Delete ---------- */
  $("pair-lang-btn").addEventListener("click", async () => {
    if (!state.currentFile) return;
    if (state.dirty) await saveCurrent();
    try {
      const pair = await api("/api/pair-translation", {
        method: "POST",
        body: JSON.stringify({ filename: state.currentFile }),
      });
      await loadPosts(pair.filename);
      showToast("已生成双语配对草稿并自动关联 translation_key ✓");
    } catch (e) {
      alert("生成双语配对稿失败: " + e.message);
    }
  });

  $("delete-btn").addEventListener("click", async () => {
    if (!state.currentFile) return;
    if (!confirm(`确定删除文件 ${state.currentFile} 吗？此操作不可撤销。`)) return;
    try {
      await api(`/api/post?file=${encodeURIComponent(state.currentFile)}`, { method: "DELETE" });
      state.currentFile = null;
      state.dirty = false;
      await loadPosts();
      showToast("已删除文章");
    } catch (e) {
      alert("删除失败: " + e.message);
    }
  });

  /* ---------- Publish & Push Center ---------- */
  async function refreshPublishStatus() {
    const box = $("git-status-box");
    const remoteBox = $("remote-bind-box");
    box.textContent = "正在读取 Git 与隔离状态...";
    try {
      const status = await api("/api/status");
      const g = status.git;
      const s = status.stats;
      const remoteNames = Object.keys(g.remotes || {});
      const remoteLine = remoteNames.length
        ? remoteNames.map((r) => `${r} -> ${g.remotes[r]}`).join("<br/>")
        : '<span style="color:#b45309">尚未绑定远程仓库（可先本地提交或下方绑定）</span>';
      const changesHtml = g.changes.length
        ? `待提交变更 (${g.changes.length} 项): <code>${escapeHtml(g.changes.slice(0, 6).join(", "))}${g.changes.length > 6 ? " ..." : ""}</code>`
        : "工作区干净（无未提交变更）";

      box.innerHTML = `
        <div><strong>文章统计：</strong>公开 ${s.published_public} 篇 · 内网专属 ${s.published_internal} 篇 · 草稿 ${s.drafts} 篇</div>
        <div><strong>Git 分支：</strong>${g.is_repo ? escapeHtml(g.branch) : "未初始化"}</div>
        <div><strong>远程仓库：</strong>${remoteLine}</div>
        <div><strong>当前状态：</strong>${changesHtml}</div>
      `;
      remoteBox.style.display = remoteNames.length === 0 ? "block" : "none";
    } catch (e) {
      box.textContent = "读取状态失败: " + e.message;
    }
  }

  $("open-publish-btn").addEventListener("click", async () => {
    if (state.dirty) await saveCurrent();
    $("publish-log").style.display = "none";
    openModal("publish-modal");
    await refreshPublishStatus();
  });

  $("bind-remote-btn").addEventListener("click", async () => {
    const url = $("p-remote-url").value.trim();
    if (!url) return alert("请输入远程仓库 URL");
    try {
      const res = await api("/api/bind-remote", {
        method: "POST",
        body: JSON.stringify({ url }),
      });
      $("publish-log").style.display = "block";
      $("publish-log").textContent = (res.logs || []).join("\n");
      await refreshPublishStatus();
      showToast("已绑定远程仓库并安装 pre-push 安全钩子 ✓");
    } catch (e) {
      alert("绑定失败: " + e.message);
    }
  });

  $("run-check-btn").addEventListener("click", async () => {
    const logEl = $("publish-log");
    logEl.style.display = "block";
    logEl.textContent = "正在执行构建与公网防泄露审计...";
    try {
      const res = await api("/api/check", { method: "POST", body: "{}" });
      const lines = [
        ...(res.info || []).map((l) => "[OK] " + l),
        ...(res.warnings || []).map((l) => "[WARN] " + l),
        ...(res.errors || []).map((l) => "[ERROR] " + l),
      ];
      logEl.textContent = lines.join("\n") || "检查完成。";
    } catch (e) {
      logEl.textContent = "[ERROR] " + e.message;
    }
  });

  $("confirm-publish-btn").addEventListener("click", async () => {
    const logEl = $("publish-log");
    logEl.style.display = "block";
    logEl.textContent = "正在执行构建、安全审计与推送...";
    try {
      const res = await api("/api/publish", {
        method: "POST",
        body: JSON.stringify({
          target: $("p-target").value,
          message: $("p-msg").value,
          dry_run: $("p-dry-run").checked,
        }),
      });
      logEl.textContent = (res.logs || []).join("\n");
      await refreshPublishStatus();
      showToast(res.ok ? "构建与推送流程完成 ✓" : "流程中断，请查看日志");
    } catch (e) {
      logEl.textContent = "[ERROR] " + e.message;
    }
  });

  /* ---------- Event Wiring ---------- */
  ["f-title", "f-subtitle", "f-slug", "f-date", "f-lang", "f-visibility", "f-draft", "f-tags", "f-tkey", "f-body"].forEach(
    (id) => {
      $(id).addEventListener("input", schedulePreview);
      $(id).addEventListener("change", schedulePreview);
    }
  );

  $("save-btn").addEventListener("click", saveCurrent);

  $("shutdown-btn").addEventListener("click", async () => {
    if (state.dirty && !confirm("当前文章有未保存更改，确定退出本地写作服务吗？")) return;
    if (!state.dirty && !confirm("确定关闭本地写作后台服务吗？关闭后可再次双击 APP 图标启动。")) return;
    try {
      await api("/api/shutdown", { method: "POST", body: "{}" });
      document.body.innerHTML =
        '<div style="height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:-apple-system,PingFang SC,sans-serif;color:#242424">' +
        '<h2 style="margin:0 0 8px">Ink &amp; Systems 写作服务已安全关闭</h2>' +
        '<p style="color:#6b6b6b;margin:0">你可以直接关闭此标签页；下次双击 <b>Ink &amp; Systems.app</b> 即可重新开始写作。</p>' +
        "</div>";
    } catch {
      window.close();
    }
  });

  $("upload-img-btn").addEventListener("click", () => $("img-file-input").click());
  $("img-file-input").addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) uploadImageFile(e.target.files[0]);
    e.target.value = "";
  });

  $("f-body").addEventListener("paste", (e) => {
    const items = e.clipboardData && e.clipboardData.items;
    if (!items) return;
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        e.preventDefault();
        const file = item.getAsFile();
        if (file) uploadImageFile(file);
        break;
      }
    }
  });

  $("post-search").addEventListener("input", (e) => {
    state.search = e.target.value;
    renderList();
  });

  document.querySelectorAll(".filter-chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filter-chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.filter = btn.dataset.filter;
      renderList();
    });
  });

  document.querySelectorAll(".segmented button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".segmented button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      $("panes").className = "panes mode-" + btn.dataset.mode;
    });
  });

  window.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveCurrent();
    }
  });

  loadPosts().catch((err) => {
    alert("加载文章列表失败: " + err.message);
  });
})();
