# چک‌لیست ناظر برای اجرای کارت Claude Code

قبل از اجرا:
1. فقط یک اجرای Claude هم‌زمان: در PowerShell با `tasklist | findstr claude` ببین. اگر `claude.exe` در حال کار روی کارتی است، کارت بعدی را شروع نکن.
2. کارت حداکثر ۳۰ خط و طبق `docs/claude-card-template.md`؛ قانون‌های تکراری در کارت نیاید.
3. فهرست فایل‌ها و شماره خط‌ها را ناظر با `graphify query` / `graphify path` پیدا کند و تکه‌کد لازم را داخل کارت بگذارد.
4. دستور تست فقط برای بخش تغییرکرده؛ `tests/run.py` فقط اگر کارت صریحاً اسمش را بیاورد.
5. کارت داخل خود worktree در `.cards\<card>.md` باشد (در `.gitignore` هست). worktree زیر `<repo>\.worktrees\<name>`؛ هرگز `D:\_tmp_*`.
6. دستور اجرا همان خط استاندارد قالب، با `--effort medium --max-turns 20` و از داخل worktree.

بعد از اجرا:
7. از خروجی `json` این‌ها را بخوان: `num_turns`، `permission_denials`، `total_cost_usd` و توکن‌ها (`modelUsage`).
8. اگر `permission_denials` بیشتر از صفر بود یا `num_turns` به سقف ۲۰ رسید، کارت بعدی را شروع نکن و اول علت را گزارش بده.
9. فقط `git diff --stat`، جمع تست و گزارش کوتاه را ببین؛ کل diff را نخوان.
10. مصرف هر کارت را برای علی گزارش کن.
