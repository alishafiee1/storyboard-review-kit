---
schemaVersion: 2
title: "چند پروژه با هم"
status: done
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "انتخاب پورت آزاد 8765 تا 8799 و قفل .kit/server.json"
    - "/api/whoami و باز کردن صفحهٔ سرور موجود"
    - "--open و عنوان کنسول ویندوز"
    - "click-for-review.bat بدون بستن پروسه"
    - "عنوان صفحه با اسم پروژه"
  forbidden:
    - "فراخوانی پولی یا Flow/Chrome زنده در آزمون‌ها"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "دست زدن به دادهٔ زندهٔ پروژه‌ها"
---

RK-14: اجرای هم‌زمان چند پروژهٔ بازبینی بدون بستن سرور دیگران.

## Progress notes

- Updated: 2026-12-01
- Done: RK-14 کامل؛ test_multiserve (۳ پروژهٔ هم‌زمان، اجرای دوباره، خاموشی بیکاری، فایل کهنه) پاس.
- Remaining: هیچ.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/024-multi-project-servers/simple.md)
