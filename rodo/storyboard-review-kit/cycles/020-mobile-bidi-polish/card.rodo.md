---
schemaVersion: 2
title: "صیقل موبایل و راست‌به‌چپ"
status: done
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "اصلاح CSS موبایل برای شمارنده، کنترل سرعت، ردیف دستهٔ گالری و برچسب صدای کهنه"
    - "جداسازی دوجهتهٔ بازهٔ زمان صحنه در ستون متن، گالری و فهرست صحنه‌ها"
    - "غنی‌سازی منوی سه‌نقطهٔ تصویر با اعمال موجود، بدون تکرار منطق"
    - "ماژول UI کوچک جدید و ثبت در ENGINE.txt در صورت نزدیک شدن versions.js به سقف ۷۰۰ خط"
    - "آزمون مرورگر و در صورت نیاز واحد برای همین موارد"
  forbidden:
    - "تغییر شاخهٔ گیت یا commit/push"
    - "گرفتن اسکرین‌شات یا مقایسه با ماکاپ"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "ثبت rodo/ یا AGENTS.md یا CLAUDE.md یا .agents/ در ENGINE.txt"
    - "خرج OpenRouter یا اجرای tools/update.py"
---

صیقل ظاهر موبایل و راست‌به‌چپ: شمارنده در یک خط، کنترل سرعت روی متن ننشیند، بازهٔ زمان جدا شود، برچسب صدای کهنه خوانا باشد، ردیف دسته در گالری اسکرول افقی داشته باشد، و منوی تصویر کاربردی شود.

## Progress notes

- Updated: 2026-11-29
- Done: پیاده‌سازی R1 تا R6. آزمون واحد ۳۳۸ پاس (۱ شکست شناخته‌شدهٔ استارتر) و مرورگر ۷۶ پاس.
- Remaining: هیچ.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/020-mobile-bidi-polish/simple.md)
- [سند فنی](/rodo/storyboard-review-kit/cycles/020-mobile-bidi-polish/spec.md)
