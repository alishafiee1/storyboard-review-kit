<!-- RODO_ERROR: REF_PATH_INVALID: cycles/041-upgrade-old-projects/simple.md -->
---
schemaVersion: 2
title: "کارت ۲۰: قانون و ابزار تبدیل پروژهٔ قدیمی به قانون‌های تازه با پشتیبان"
status: todo
priority: medium
workflow: major
members: []
scope:
  allowed:
    - "engine/tools/upgrade.py"
    - "engine/skills/*"
    - "engine/tools/tests/*"
  forbidden:
    - "ویرایش دستی VERSION"
    - "مرج به main بدون تأیید علی"
    - "تست کامل tests/run.py"
---

ابزار engine/tools/upgrade.py با حالت پیش‌فرض فقط-گزارش (.kit/upgrade-report-*.md) و پرچم --backup برای کپی کامل scenario/ و prompts/ و skills/ پیش از هر تبدیلی. (کارت بزرگ — نیاز به تأیید علی قبل از کدزنی)

## Refs

- [simple.md](cycles/041-upgrade-old-projects/simple.md)
