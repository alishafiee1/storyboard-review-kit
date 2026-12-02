---
schemaVersion: 2
title: "سرویس‌های هوش مصنوعی: تنظیم هر کار، مهارت‌ها، پیشنهاد و برگرد، گفت‌وگو، دوباره بساز"
status: done
priority: high
workflow: standard
members: []
scope:
  allowed:
    - "engine/*"
    - "ENGINE.txt"
  forbidden:
    - "فراخوانی پولی در آزمون‌ها (همه با STORYBOARD_AI_MOCK=1)"
    - "نوشتن هوش مصنوعی بدون تأیید کاربر یا بیرون از پوشهٔ پروژه"
    - "افزایش JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا شاخهٔ تازه"
    - "کلید روی لپ‌تاپ یا در گیت"
---

هسته و پیشنهادها (الف: `aiguard.py`، `aicore.py`، `aijobs.py`، `aiapi.py`، `engine/skills/ai/`)، سرویس تصویر OpenRouter و «دوباره بساز» (ب)، زبانهٔ «هوش مصنوعی» و نوار زبانهٔ گوشی (ج)، گفت‌وگو، پیش‌نمایش، اعمال، برگرد و inbox (د)، رفع‌های آزمون زنده و چرخه (ه).

## Progress notes

- Updated: 2026-12-02
- Done: آزمون‌های واحد و مرورگر با mock؛ آزمون زندهٔ ارزان روی کپی جعبه (تبدیل، پرسش با زمینه، ترجمه، بررسی تصویر، چیدن inbox، یک تصویر)؛ بررسی Playwright در روشن، تیره و ۳۹۰px.
- Remaining: اجرای `apply_engine11.py` روی میمو (لپ‌تاپ).

## Refs

- [توضیح ساده](/rodo/storyboard-review-kit/cycles/031-ai-services/simple.md)
