<!-- RODO_ERROR: REF_PATH_INVALID: rodo/storyboard-review-kit/cycles/038-transition-in/simple.md -->
---
schemaVersion: 2
title: "کارت ۱۷: انتخاب ترنزیشن شروع و پایان برای هر تصویر"
status: todo
priority: high
workflow: major
members: []
scope:
  allowed:
    - "engine/tools/fx/*"
    - "engine/tools/fxapi.py"
    - "engine/tools/premiere_export.py"
    - "engine/tools/ui/fxpane.js"
    - "engine/tools/tests/*"
  forbidden:
    - "ویرایش دستی VERSION"
    - "مرج به main بدون تأیید علی"
    - "تست کامل tests/run.py"
---

افزودن کلید transition_in به scene.json، تابع واحد cut_transition در scene.py برای پیش‌نمایش، رندر، پریمیر و audioplan، و دو انتخابگر ترنزیشن شروع/پایان در کشوی افکت‌ها. (کارت بزرگ — نیاز به تأیید علی قبل از کدزنی)

## Refs

- [simple.md](rodo/storyboard-review-kit/cycles/038-transition-in/simple.md)
