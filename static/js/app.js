/**
 * Ink & Systems — Interactive Client Script
 * Zero external dependencies: works offline, on Intranet, and on Public Internet.
 */
(function () {
  "use strict";

  const root = document.documentElement;

  /* ------------------------------------------------------------------
     1. Theme (Light / Dark) & Reading Font (Serif / Sans) Persistence
     ------------------------------------------------------------------ */
  const savedTheme = localStorage.getItem("blog_theme");
  if (savedTheme === "dark" || savedTheme === "light") {
    root.setAttribute("data-theme", savedTheme);
  } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    root.setAttribute("data-theme", "dark");
  }

  const savedFont = localStorage.getItem("blog_font");
  if (savedFont === "serif" || savedFont === "sans") {
    root.setAttribute("data-font", savedFont);
  }

  function updateThemeButton() {
    const btn = document.getElementById("theme-toggle");
    if (!btn) return;
    const isDark = root.getAttribute("data-theme") === "dark";
    btn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
    const label = btn.querySelector(".btn-label");
    if (label) label.textContent = isDark ? "浅色" : "深色";
  }

  function updateFontButton() {
    const btn = document.getElementById("font-toggle");
    if (!btn) return;
    const isSans = root.getAttribute("data-font") === "sans";
    const label = btn.querySelector(".btn-label");
    if (label) label.textContent = isSans ? "衬线体" : "无衬线";
  }

  const themeBtn = document.getElementById("theme-toggle");
  if (themeBtn) {
    updateThemeButton();
    themeBtn.addEventListener("click", () => {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      localStorage.setItem("blog_theme", next);
      updateThemeButton();
    });
  }

  const fontBtn = document.getElementById("font-toggle");
  if (fontBtn) {
    updateFontButton();
    fontBtn.addEventListener("click", () => {
      const next = root.getAttribute("data-font") === "sans" ? "serif" : "sans";
      root.setAttribute("data-font", next);
      localStorage.setItem("blog_font", next);
      updateFontButton();
    });
  }

  /* ------------------------------------------------------------------
     2. Home Feed Filtering: Language Tabs + Tags + Instant Search
     ------------------------------------------------------------------ */
  const cards = Array.from(document.querySelectorAll(".post-card"));
  if (cards.length > 0) {
    let activeLang = "all";
    let activeTag = "";
    let query = "";

    const tabBtns = Array.from(document.querySelectorAll(".tab-btn[data-lang]"));
    const tagBtns = Array.from(document.querySelectorAll("[data-filter-tag]"));
    const searchInput = document.getElementById("search-input");
    const emptyState = document.getElementById("empty-state");
    const activeTagIndicator = document.getElementById("active-tag-indicator");
    const activeTagName = document.getElementById("active-tag-name");
    const clearTagBtn = document.getElementById("clear-tag-btn");

    // Read ?tag= or ?lang= from URL if present
    const params = new URLSearchParams(window.location.search);
    if (params.get("lang")) activeLang = params.get("lang");
    if (params.get("tag")) activeTag = params.get("tag");

    function applyFilters() {
      let visibleCount = 0;
      const q = query.trim().toLowerCase();

      cards.forEach((card) => {
        const lang = card.dataset.lang || "zh";
        const tags = (card.dataset.tags || "").split(",").map((t) => t.trim());
        const searchBlob = (card.dataset.search || "").toLowerCase();

        const langMatch = activeLang === "all" || lang === activeLang;
        const tagMatch = !activeTag || tags.includes(activeTag);
        const queryMatch = !q || searchBlob.includes(q);

        const show = langMatch && tagMatch && queryMatch;
        card.hidden = !show;
        if (show) visibleCount += 1;
      });

      tabBtns.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.lang === activeLang);
      });

      tagBtns.forEach((btn) => {
        btn.classList.toggle("active", btn.dataset.filterTag === activeTag && activeTag !== "");
      });

      if (activeTagIndicator && activeTagName) {
        activeTagIndicator.classList.toggle("visible", Boolean(activeTag));
        activeTagName.textContent = activeTag ? `# ${activeTag}` : "";
      }

      if (emptyState) {
        emptyState.classList.toggle("visible", visibleCount === 0);
      }
    }

    tabBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        activeLang = btn.dataset.lang || "all";
        applyFilters();
      });
    });

    tagBtns.forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        const t = btn.dataset.filterTag || "";
        activeTag = activeTag === t ? "" : t;
        applyFilters();
      });
    });

    if (clearTagBtn) {
      clearTagBtn.addEventListener("click", () => {
        activeTag = "";
        applyFilters();
      });
    }

    if (searchInput) {
      searchInput.addEventListener("input", () => {
        query = searchInput.value;
        applyFilters();
      });
    }

    applyFilters();
  }

  /* ------------------------------------------------------------------
     3. Article Reading Progress Bar & Active TOC Highlight
     ------------------------------------------------------------------ */
  const progressBar = document.getElementById("reading-progress");
  const articleBody = document.querySelector(".article-body");
  if (progressBar && articleBody) {
    const updateProgress = () => {
      const scrollTop = window.scrollY;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const ratio = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
      progressBar.style.width = ratio + "%";
    };
    window.addEventListener("scroll", updateProgress, { passive: true });
    updateProgress();
  }

  const tocLinks = Array.from(document.querySelectorAll(".toc-list a"));
  if (tocLinks.length > 0) {
    const headings = tocLinks
      .map((a) => document.getElementById(a.getAttribute("href").slice(1)))
      .filter(Boolean);

    const onScrollToc = () => {
      const offset = window.scrollY + 110;
      let currentId = headings[0] ? headings[0].id : "";
      for (const h of headings) {
        if (h.offsetTop <= offset) currentId = h.id;
      }
      tocLinks.forEach((a) => {
        a.classList.toggle("active", a.getAttribute("href") === "#" + currentId);
      });
    };
    window.addEventListener("scroll", onScrollToc, { passive: true });
    onScrollToc();
  }

  /* ------------------------------------------------------------------
     4. Code Block Copy Button & Zero-Dependency Lightweight Highlighter
     ------------------------------------------------------------------ */
  document.querySelectorAll(".copy-code-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const block = btn.closest(".code-block");
      const codeEl = block ? block.querySelector("pre code") : null;
      if (!codeEl) return;
      try {
        await navigator.clipboard.writeText(codeEl.textContent || "");
        const prev = btn.textContent;
        btn.textContent = "Copied ✓";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1600);
      } catch {
        btn.textContent = "Copy failed";
      }
    });
  });

  // Minimal offline syntax highlighter for common languages
  const KEYWORDS = new Set([
    "async", "await", "break", "case", "class", "const", "continue", "def",
    "default", "del", "elif", "else", "export", "extends", "false", "finally",
    "fn", "for", "from", "func", "function", "go", "if", "import", "in",
    "interface", "let", "local", "map", "match", "new", "nil", "none", "None",
    "not", "null", "or", "package", "pass", "pub", "raise", "range", "return",
    "self", "server", "location", "proxy_pass", "struct", "switch", "this",
    "throw", "true", "True", "False", "try", "type", "var", "while", "with", "yield"
  ]);

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function highlightLine(raw) {
    // Simple tokenizer preserving strings, comments, numbers, keywords
    const tokenRe =
      /(#.*$|\/\/.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b)/gm;
    let out = "";
    let last = 0;
    let m;
    while ((m = tokenRe.exec(raw)) !== null) {
      if (m.index > last) out += escapeHtml(raw.slice(last, m.index));
      const tok = m[0];
      if (tok.startsWith("#") || tok.startsWith("//")) {
        out += `<span class="tok-com">${escapeHtml(tok)}</span>`;
      } else if (tok.startsWith('"') || tok.startsWith("'") || tok.startsWith("`")) {
        out += `<span class="tok-str">${escapeHtml(tok)}</span>`;
      } else if (/^\d/.test(tok)) {
        out += `<span class="tok-num">${escapeHtml(tok)}</span>`;
      } else if (KEYWORDS.has(tok)) {
        out += `<span class="tok-kw">${escapeHtml(tok)}</span>`;
      } else {
        out += escapeHtml(tok);
      }
      last = tokenRe.lastIndex;
    }
    if (last < raw.length) out += escapeHtml(raw.slice(last));
    return out;
  }

  document.querySelectorAll(".code-block pre code").forEach((codeEl) => {
    const lang = (codeEl.dataset.lang || "").toLowerCase();
    if (!lang || lang === "text" || lang === "plain" || lang === "mermaid") return;
    const raw = codeEl.textContent || "";
    const lines = raw.split("\n").map(highlightLine);
    codeEl.innerHTML = lines.join("\n");
  });
})();
