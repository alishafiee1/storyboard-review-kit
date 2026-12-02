---
schemaVersion: 2
title: "به‌روزرسانی از پنل و نسخه از برچسب گیت"
status: done
priority: high
workflow: standard
members: []
scope:
  allowed:
    - "engine/*"
    - "ENGINE.txt"
    - "AGENTS.md"
    - "README*.md"
    - "click-for-review.bat"
    - ".github/build_release.py"
  forbidden:
    - "ویرایش دستی VERSION یا engine/VERSION"
    - "افزودن آپدیت‌کنندهٔ تازه غیر از engine/tools/update.py"
    - "فراخوانی پولی یا Flow/Chrome زنده در آزمون‌ها"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "پوش کردن workflow بدون scope توکن"
---

آپدیت‌کننده و نسخه از برچسب (الف: `update.py`، shim ریشه، اسکریپت zip)، وضعیت و راه‌اندازی دوباره (ب۱)، دکمهٔ پنل و آزمون مرورگر (ب۲).

## Progress notes

- Updated: 2026-12-02
- Done: دکمه و زبانه، کش وضعیت، اعمال با --from-panel، ری‌استارت روی همان پورت، استایل دسکتاپ (بسته شدن `@media` و حذف `}` اضافه)، بازبینی Sonnet و اصلاح مخفی‌ماندن دکمه و waitBack.
- Remaining: ریلیز `v2.9.0` بعد از پوش؛ workflow ریلیز روی main نمی‌رود تا توکن `workflow` داشته باشد.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/032-self-update-tags/simple.md)
