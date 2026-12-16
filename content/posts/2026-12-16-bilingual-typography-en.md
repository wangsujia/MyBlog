---
title: "Designing a Bilingual Technical Blog: Medium-Inspired Typography Meets Zero-CDN Simplicity"
subtitle: "From Charter serif and a 680px reading measure to dual-target builds that work seamlessly on both intranet and public web."
slug: "medium-style-bilingual-blog-en"
date: "2026-12-16"
lang: "en"
visibility: "public"
translation_key: "medium-bilingual-blog"
tags: [Typography, Architecture, Writing]
draft: false
---

Writing technical essays is fundamentally an exercise in clarity. A personal engineering blog should never compete with its own prose through noisy widgets, heavy JavaScript bundles, or harsh high-contrast layouts. Instead, it should borrow the quiet confidence of the **Medium APP**: warm charcoal ink, generous whitespace, and a reading rhythm that invites deep focus.

In this note, I outline the three design principles behind this bilingual blog: **editorial color and typography**, **harmonized Chinese–English reading rhythm**, and **a zero-dependency static architecture built for both internal and public networks**.

## 1. Deconstructing the Medium Reading Aesthetic

What makes Medium feel effortless on both desktop and mobile is not decorative complexity, but disciplined restraint:

- **Warm charcoal ink (`#242424`) on crisp white (`#FFFFFF`)**: Avoiding pure `#000000` reduces eye strain during long engineering deep dives.
- **Layered metadata (`#6B6B6B`)**: Subtitles, timestamps, and reading time stay calm and legible without needing heavy divider boxes.
- **A single signature accent (`#1A8917`)**: Medium's deep editorial green appears sparingly—on the hairline reading progress bar, hover states, and text selection.
- **The 680px optimal measure**: Keeping line lengths near 65–75 characters ensures smooth eye tracking across laptop screens and ultrawide monitors alike.

> Good typography is invisible. Readers shouldn't stop to admire your stylesheet—they should simply reach the final paragraph without realizing how long the essay was.

## 2. Harmonizing English and Chinese Prose

Many English-first themes break down the moment you publish a Chinese technical post. Tight line heights feel cramped for CJK characters, and italic blockquotes turn slanted and hard to read.

To support both languages natively within one unified aesthetic, this theme adapts automatically via `data-lang`:

```css
/* English editorial measure */
.article-body {
  font-family: var(--font-body);
  font-size: 20px;
  line-height: 1.72;
}

/* Chinese-tuned vertical rhythm */
.article-body[data-lang="zh"] {
  font-size: 19px;
  line-height: 1.90;
  letter-spacing: 0.015em;
}
```

Readers can also toggle between **Serif** and **Sans-serif** reading modes and **Light / Dark** themes right from the top bar, with preferences stored locally in `localStorage`.

## 3. Built for Both Intranet and Public Internet

External CDNs like Google Fonts or third-party highlighters look harmless on open Wi-Fi—until you open your blog inside a corporate intranet or air-gapped environment where blocked requests stall page loads.

By using pure Python standard library tooling, system-native font stacks, relative asset URLs, and a dual-target build (`dist/public` vs. `dist/internal`), the exact same repository serves both public technical writing and private internal engineering notes without leaking a single internal draft.

---

Every detail here—from code block copying to sticky table-of-contents navigation—works offline out of the box. Happy writing.
