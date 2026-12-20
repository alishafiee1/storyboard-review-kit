<!-- RODO_ERROR: REF_PATH_INVALID: rodo/storyboard-review-kit/cycles/040-premiere-layers/simple.md -->
---
schemaVersion: 2
title: "کارت ۱۹: چک لایه‌های جدا و ترنزیشن‌ها در خروجی Premiere"
status: todo
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "engine/tools/fx/export.py"
    - "engine/tools/premiere_export.py"
    - "engine/tools/tests/*"
  forbidden:
    - "ویرایش دستی VERSION"
    - "مرج به main بدون تأیید علی"
    - "تست کامل tests/run.py"
---

تست‌های واحد برای اطمینان از اینکه افکت‌های جای‌دار و متنی (از جمله کارت شیشه‌ای و checklist) روی لایهٔ جداگانه ProRes 4444 (V2 به بالا) می‌روند، افکت عمومی داخل کلیپ یا Basic Motion است و ترنزیشن‌های in/out درست صادر می‌شوند.

## Refs

- [simple.md](rodo/storyboard-review-kit/cycles/040-premiere-layers/simple.md)
