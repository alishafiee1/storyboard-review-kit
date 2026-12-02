---
schemaVersion: 2
title: "دیالوگ جدا برای ابزارها"
status: done
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "tools/toolsapi.py"
    - "tools/api.py"
    - "tools/jobs.py"
    - "tools/ui/tabdlg.js"
    - "tools/ui/toolsdlg.js"
    - "tools/ui/exportpane.js"
    - "tools/ui/drawer.js"
    - "tools/ui/help_texts.js"
    - "tools/tests/*"
    - "ENGINE.txt"
    - "review.html"
  forbidden:
    - "فراخوانی پولی یا Flow/Chrome زنده در آزمون‌ها"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "دست زدن به دادهٔ زندهٔ پروژه‌ها"
---

پنجرهٔ ابزارها با پنج برگه، /api/open و /api/update، کمک‌کنندهٔ مشترک tabdlg.js، خروجی از drawer.js جدا شد.

## Progress notes

- Updated: 2026-12-01
- Done: یونیت ۳۹۸ (فقط شکست شناخته‌شدهٔ starter)، مرورگر ۱۳۱ تا؛ یک آزمون ناپایدار زیر بار هم‌زمان افتاد و تنها پاس شد. بررسی مرورگر واقعی ۲۷ مورد پاس (سه تم و عرض ۳۹۰).
- Remaining: هیچ.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/029-tools-dialog/simple.md)
