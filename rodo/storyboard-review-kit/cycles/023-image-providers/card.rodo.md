---
schemaVersion: 2
title: "ساخت تصویر برای انتخاب‌ها و لایهٔ سرویس تصویر"
status: done
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "لایهٔ tools/imagegen با Flow و سرویس آزمایشی"
    - "/api/imagegen/providers، start (count_only)، status"
    - "دکمهٔ «ساخت تصویر» در نوار انتخاب"
    - "پنل «سرویس‌ها و کلیدها» و settings.save {service, image_provider}"
    - "force در compute_queue برای انتخاب کاربر"
  forbidden:
    - "فراخوانی پولی یا Flow/Chrome زنده در آزمون‌ها"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "دست زدن به دادهٔ زندهٔ پروژه‌ها"
---

RK-16: ساخت تصویر از نوار انتخاب با سرویس قابل تعویض و پنل کلیدها.

## Progress notes

- Updated: 2026-12-01
- Done: RK-16 کامل؛ آزمون واحد ۳۷۷ (۱ شکست شناخته‌شدهٔ استارتر) و مرورگر مرتبط پاس.
- Remaining: هیچ.

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/023-image-providers/simple.md)
