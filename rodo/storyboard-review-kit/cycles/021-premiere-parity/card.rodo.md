---
schemaVersion: 2
title: "خروجی پریمیر نزدیک به پروژهٔ واقعی"
status: done
priority: high
workflow: standard
members: []
scope:
  allowed:
    - "گسترش tools/premiere_export.py برای نام سکانس، مارکر صحنه و fx، و ترک صدای جدا برای هر گوینده"
    - "آزمون واحد در فایل جدید برای همین موارد"
    - "به‌روزرسانی آزمون‌های موجود فقط اگر انتظار قدیمی‌شان بشکند"
  forbidden:
    - "ادغام با main یا fix/kit-audit"
    - "کپی کورکورانهٔ ترک‌های موزیک/افکت فایل مرجع"
    - "اجرای tools/update.py یا خرج OpenRouter"
    - "افزایش پایتون بالای ۶۰۰ خط یا JS بالای ۷۰۰"
    - "commit/push (مجری خودش انجام می‌دهد)"
---

خروجی پریمیر مارکر صحنه و fx داشته باشد، برای هر گوینده ترک صدا جدا بسازد، و نام سکانس را از عنوان قسمت بگیرد.

## Progress notes

- Updated: 2026-11-29
- Done: پیاده‌سازی R1 تا R3. آزمون واحد ۳۴۰ پاس (۱ شکست شناخته‌شدهٔ استارتر).
- Remaining: هیچ. شاخه merge نشده است.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/021-premiere-parity/simple.md)
- [سند فنی](/rodo/storyboard-review-kit/cycles/021-premiere-parity/spec.md)
