---
schemaVersion: 2
title: "رفع ایرادهای کوچک"
status: done
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "ابزار به‌روزرسانی tools/update.py برای --help/-h و آرگومان ناشناخته بدون اجرای آپدیت"
    - "favicon در review.html و پاسخ /favicon.ico در tools/serve.py"
    - "راهنما بدون 404: اندپوینت /api/help و نمایش متن جایگزین فارسی"
    - "یکسان‌سازی مسیر پیش‌فرض خروجی پریمیر با premiere/premiere_<lang>.xml"
    - "شمارش تأیید فقط برای تصاویری که فایل دارند"
    - "بازخورد اجرای کروم، پاک‌شدن خطای قبلی، غیرفعال بودن شروع وقتی کروم قطع است"
    - "ارقام فارسی یکدست در پنل Flow"
    - "آزمون واحد و مرورگر برای همین موارد"
  forbidden:
    - "فراخوانی شبکه یا اجرای واقعی tools/update.py"
    - "تغییر شاخهٔ گیت یا commit/push"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "ثبت rodo/ یا AGENTS.md یا CLAUDE.md یا .agents/ در ENGINE.txt"
    - "خرج OpenRouter"
---

رفع ایرادهای کوچک کیت: راهنمای آپدیت، favicon، راهنمای بدون 404، مسیر خروجی پریمیر، شمارش تأیید، بازخورد کروم در پنل Flow، و ارقام فارسی.

## Progress notes

- Updated: 2026-11-29
- Done: پیاده‌سازی R1 تا R7، آزمون واحد ۳۳۷ پاس (۱ شکست شناخته‌شدهٔ استارتر) و مرورگر ۷۵ پاس.
- Remaining: هیچ.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/019-small-fixes/simple.md)
- [سند فنی](/rodo/storyboard-review-kit/cycles/019-small-fixes/spec.md)
