---
schemaVersion: 2
title: "افکت‌های سینمایی برای هر نما و خروجی پریمیر با افکت (فاز ۱)"
status: in_progress
priority: high
workflow: major
members: []
scope:
  allowed:
    - "engine/*"
    - "ENGINE.txt"
    - "rodo/storyboard-review-kit/*"
    - "README.md"
    - "README.fa.md"
  forbidden:
    - "ویرایش دستی VERSION"
    - "فراخوانی پولی، Flow یا Chrome زنده"
    - "JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "تغییر story.txt از مسیر افکت‌ها"
    - "force-push یا پوش کامیت workflow"
---

کتابخانهٔ ۲۲ افکت (پخته‌شده، حرکت، گذار، ذرات)، ذخیرهٔ `scene.json` هر نما، پیش‌نمایش یک نما با کش، دکمهٔ پخش در منو و خروجی Premiere با افکت زنده.

## Progress notes

- Updated: 2026-12-05
- Done: R1 تا R5 (کتابخانه، صحنه، کاتالوگ، سبک‌ها، API، کش پیش‌نمایش)، R6 بخش منو (ساخت و پخش)، R7 (`premiere_export.py --fx`، `premiere_check.py --structure`)، R8 مستندات.
- Not done: فهرست کامل افکت‌ها با تیک و ورودی پارامتر در رابط (fxpane)، دکمهٔ `export-fx-xml` در exportpane، سبک و پیشنهاد هوش مصنوعی در رابط (API آماده است)، آزمون‌های مرورگر موبایل ۳۹۰.
- Done (text-fx، شاخهٔ feat/text-fx): سه افکت متنی callout و numbered و title با شکل‌دهی فارسی، جایگاه نام‌دار و نقطه‌ای، فرم در منو، لایهٔ شفاف در خروجی پریمیر، آزمون‌ها.
- Not run: خود Premiere (فقط ساختار XML با آزمون بررسی شده).
