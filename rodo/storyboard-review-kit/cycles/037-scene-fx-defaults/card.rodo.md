<!-- RODO_ERROR: REF_PATH_INVALID: rodo/storyboard-review-kit/cycles/037-scene-fx-defaults/simple.md -->
---
schemaVersion: 2
title: "کارت ۱۶: اعمال پیش‌فرض سبک ادیت و خط fx صحنه روی همهٔ نماها"
status: todo
priority: medium
workflow: standard
members: []
scope:
  allowed:
    - "engine/tools/fx/*"
    - "engine/tools/fxapi.py"
    - "engine/tools/story.py"
    - "engine/tools/ui/fxpane.js"
    - "engine/tools/tests/test_fx_scene.py"
    - "engine/tools/tests/test_fx_api.py"
  forbidden:
    - "ویرایش دستی VERSION"
    - "مرج به main بدون تأیید علی"
    - "تست کامل tests/run.py"
---

دکمه و تابع apply_scene_defaults برای پر کردن scene.json نماهای خالی یک صحنه از سبک انتخاب‌شده و خط fx: صحنه؛ نماهای دارای فایل دستی دست نمی‌خورند و در skipped برمی‌گردند.

## Refs

- [simple.md](rodo/storyboard-review-kit/cycles/037-scene-fx-defaults/simple.md)
