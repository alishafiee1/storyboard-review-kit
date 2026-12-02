---
schemaVersion: 2
title: "بازبینی دستی و صیقل امکانات تازه"
status: done
priority: high
workflow: standard
members: []
scope:
  allowed:
    - "engine/*"
    - "ENGINE.txt"
  forbidden:
    - "ویرایش دستی VERSION"
    - "فراخوانی پولی، Flow یا Chrome زنده"
    - "JS بالای ۷۰۰ خط یا پایتون بالای ۶۰۰ خط"
    - "force-push یا پوش کامیت workflow"
---

بازبینی دستی t106 (Playwright، 1280 و 390، پنج قالب) و رفع در چهار کارت Claude Sonnet با effort پیش‌فرض و یک بازبینی کوتاه برای هر کارت.

## Progress notes

- Updated: 2026-12-02
- Done: کارت الف (نوار انتخاب موبایل، دکمهٔ گالری، ترتیب «بیشتر»، شمارش تکراری، فاصلهٔ پایین فهرست)، ب (Undo برای /api/line، برچسب‌ها، پرچم replace آپلود)، ج (پیام باز شدن پروژه، دکمهٔ تبدیل inbox، راهنمای گفت‌وگو، دلیل در تأیید ساخت تصویر)، د (متن‌ها، مسیر پروژه، فوکوس).
- Tests: selbar_mobile_does_not_cover_header، gallery_button_returns_to_review، inline_edit_undo، test_line_undo، project_open_message_when_tab_opens، bulk_remake_confirm_names_missing_prompt.
- Skipped: bidi متن لاتین ته خط فارسی؛ قیمت صدا بدون کلید واقعی.
