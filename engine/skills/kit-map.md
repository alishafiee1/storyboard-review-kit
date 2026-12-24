# نقشهٔ کیت برای هوش مصنوعی

این فایل فقط می‌گوید هر چیز را از کجا بخوانی. جزئیات داخل خود فایل‌هاست.

## ۱) کدام فایل چه چیزی را توضیح می‌دهد
- `engine/skills/how-to-write-prompts-for-flow.md`: قانون‌های سناریو، قالب `story.txt`، پرامپت تصویر و حلقهٔ بازبینی.
- `engine/fx/SKILL.md`: روش ادیت `scene.json` یک نما (داده است؛ برای نما پایتون نمی‌نویسی).
- `engine/fx/catalog.json`: فهرست افکت‌ها با پارامتر و بازه (تولیدشده؛ فقط بخوان).
- `engine/audio/SKILL.md` و `engine/audio/catalog.json`: راهنما و فهرست دسته‌بندی‌شدهٔ موسیقی و افکت صوتی پیش‌فرض.
- `engine/fx/styles/`: سبک‌های آمادهٔ ادیت (پیش‌فرض افکت‌ها و ترنزیشن).
- `engine/skills/ai/*.md`: دستور هر کار هوش مصنوعی داخل صفحهٔ ریویو (مثل `engine/skills/ai/fx.md` برای افکت).
- `engine/fx/render.md`: رندر افکت‌ها و خروجی ویدیو.

## ۲) مراحل کار به ترتیب
1. سناریو در `story.txt`
2. پرامپت تصویر
3. تصویر
4. خط `fx:` زیر هر نما (حرف خود کاربر؛ فقط‌خواندنی)
5. `scenario/fx/IMG###.scene.json`
6. پیش‌نمایش
7. رندر یا خروجی `Premiere`

بدون `scene.json` رندر نکن؛ اول آن را بساز.

## ۳) سه دستهٔ افکت
| دسته | افکت‌ها | قاعده |
|---|---|---|
| **عمومی** | `bubbles_up`، `color_grade`، `dust`، `film_grain`، `fog`، `heat_haze`، `kenburns`، `leaves_fall`، `rotate_drift`، `shake`، `shimmer`، `title`، `vignette` | روی کل قاب؛ نقطه نمی‌خواهد |
| **جای‌دار** | `blur_focus`، `callout`، `checklist`، `fire_sparks`، `glow_pulse`، `numbered`، `papers_fly`، `photo_drop`، `smoke`، `wind_streaks` | جایش با `x` و `y` تعیین می‌شود (متنی‌ها: `callout`، `checklist` و `numbered`) |
| **ترنزیشن** | `dip_to_white`، `dissolve`، `drawer`، `wipe` | ترنزیشن شروع همین نما: `transition_in` (`transition_out` فقط برای پروژه‌های قدیمی خوانده می‌شود) |

## ۴) هر دسته در خروجی Premiere
طبق توضیح بالای `engine/tools/fx/export.py`:
- افکت «پخته» (`blur_focus`، `color_grade`، `film_grain`، `heat_haze`، `vignette`): فقط اگر نما داشته باشد، کلیپ پایه با افکت رندر می‌شود.
- حرکت (`kenburns`، `rotate_drift`، `shake`): کی‌فریم Basic Motion؛ سرعت: Time Remap.
- ذرات و متن (بقیهٔ عمومی‌ها و جای‌دارها): کلیپ شفاف (آلفا) روی ترک‌های بالاتر.
- `dissolve` و `dip_to_white`: Cross Dissolve خود Premiere؛ `drawer` و `wipe`: کلیپ کوچک رندرشده روی ترک جدا.
