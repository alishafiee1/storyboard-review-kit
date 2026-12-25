قانون‌ها در `CLAUDE.md` بخش «Card work / low-token» هستند و اینجا تکرار نمی‌شوند. ناظر بخش‌های `<...>` را پر می‌کند و چیزی اضافه نمی‌کند.

```
# کارت <شماره>: <عنوان کوتاه>
هدف: <یک کار، یک جمله>
شاخه: <branch>   worktree: <repo>\.worktrees\<name>   کارت: .cards\<card>.md

## فایل‌ها (ناظر با graphify پیدا کرده؛ فقط همین‌ها)
- <path> خط <A>-<B>: <چه چیزی آنجاست>

## تکه‌کد فعلی (حداکثر ۴۰ خط)
<خطوط لازم با شماره خط>

## تغییر دقیق
1. <تغییر>

## تست (فقط این دستورها)
<python -m unittest ... -f>

## ملاک تمام شدن
- <نتیجه قابل بررسی>
- commit و push روی <branch>؛ گزارش حداکثر ۱۰ خط
```

اجرا، از داخل worktree (PowerShell):
```
claude -p "Read .cards\<card>.md and do exactly that task." --model sonnet --effort medium --max-turns 20 --output-format json --permission-mode acceptEdits
```

