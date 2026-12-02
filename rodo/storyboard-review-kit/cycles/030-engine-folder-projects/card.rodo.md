---
schemaVersion: 2
title: "پوشهٔ engine، پروژه‌ها و آپلود سناریو"
status: done
priority: high
workflow: standard
members: []
scope:
  allowed:
    - "engine/*"
    - "ENGINE.txt"
    - "click-for-review.bat"
    - "README*.md"
    - "WORKFLOW*.md"
    - "docs/index.html"
  forbidden:
    - "فراخوانی پولی یا Flow/Chrome زنده در آزمون‌ها"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "دست زدن به .env، کلید یا دادهٔ زندهٔ پروژه‌ها"
---

موتور به `engine/` رفت (الف)، `layout.py` (ب)، `projects.py` (ج)، آپلود سناریو (د)، برگهٔ پروژه‌ها (ه)، تشخیص آپدیت (و)، مستندها و آزمون‌ها و پاک‌سازی (ز).

## Progress notes

- Updated: 2026-12-02
- Done: مهاجرت روی کپی‌های جعبه امتحان شد (dry run، apply، serve، undo؛ دادهٔ برابر)، بررسی Playwright (پروژهٔ تازه، باز کردن، اخیرها، آپلود، دو پورت، تم‌ها، ۳۹۰px).
- Remaining: اجرای `apply_engine10.py` روی میمو (لپ‌تاپ).

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/030-engine-folder-projects/simple.md)
