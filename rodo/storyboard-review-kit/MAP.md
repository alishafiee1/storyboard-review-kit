# نقشهٔ پروژه: Storyboard Review Kit

> هر کارت و سندهایش در `rodo/<project>/cycles/NNN-slug/` می‌ماند. این فایل وقتی یک کارت تمام یا لغو می‌شود به‌روز می‌شود (نه وسط کدنویسی)، تا چند نفر هم‌زمان کار کنند و Git تداخل نگیرد. وضعیت کار جاری در کارت‌هاست.
> کوتاه بماند (حدود ۴۰ خط). اول از همه همین را بخوانید.

## این پروژه چیست

یک ابزار رایگان و تک‌صفحه‌ای برای بررسی استوری‌بورد ویدیوهای ساخته‌شده با هوش مصنوعی. سناریو، پرامپت، تصویر و صدا در فایل‌های متنی ساده می‌مانند و روی یک صفحه ویرایش و انتخاب می‌شوند.

## الان کجاییم

نسخهٔ جاری کیت `2.8.0` است. بازطراحی صفحه، حالت مرجع‌ها (`refs`)، کنترل سرعت، نوار ابزار تصویر، جابه‌جایی خط، عملیات گروهی گالری و پذیرش rodo-spec به‌عنوان منبع حقیقت توسعه تا این نسخه آمده‌اند. اتوماسیون ساخت تصویر در Google Flow در پنج فاز تدریجی (A اسکلت و dry-run، B ارسال دسته‌ای و مراجع با نام، C دانلود و بازآزمایی، D پنل UI و خودترمیمی، و ارتقای نهایی ۲K) طراحی شده است.

## انجام‌شده

- [003-foundation-plain-text](cycles/003-foundation-plain-text/card.rodo.md) — پایهٔ کیت محلی بازبینی مبتنی بر متن ساده
- [004-versions-voices-intake](cycles/004-versions-voices-intake/card.rodo.md) — نسخه‌ها، برداشت‌های صوتی و دریافت فایل‌های Flow
- [005-sketchbook-redesign](cycles/005-sketchbook-redesign/card.rodo.md) — پوستهٔ دفتر نقاشی، گالری و بهبودهای موبایل تا نسخهٔ 2.7.0
- [006-dead-code-cleanup](cycles/006-dead-code-cleanup/card.rodo.md) — مرحلهٔ ۱: پاکسازی کدهای مرده، رد افزودن به scene-00 و هماهنگی تست‌ها
- [007-speed-control](cycles/007-speed-control/card.rodo.md) — مرحلهٔ ۲: کنترل سرعت یکپارچه کنار نوار پخش
- [008-picture-toolbar-scene-menu](cycles/008-picture-toolbar-scene-menu/card.rodo.md) — مرحلهٔ ۳: نوار ابزار روی هر تصویر و منوی صحنه
- [009-line-move-and-insert-bar](cycles/009-line-move-and-insert-bar/card.rodo.md) — مرحلهٔ ۴: جابه‌جایی خط با /api/moveline و نوار افزودن دیالوگ
- [010-undo-consistency](cycles/010-undo-consistency/card.rodo.md) — مرحلهٔ ۵: برگشت‌پذیری کنار گذاشتن تصویر و عملیات گروهی گالری (/api/imagebulk)
- [011-scene-grouped-gallery](cycles/011-scene-grouped-gallery/card.rodo.md) — مرحلهٔ ۶: گروه‌بندی گالری با هدر صحنه و انتخاب‌گر بندانگشتی
- [012-references-mode](cycles/012-references-mode/card.rodo.md) — مرحلهٔ ۷: حالت مرجع‌ها (refs) با قوانین متمرکز، گوینده‌های مشترک و تاریخچهٔ جدا
- [013-rodo-spec-migration](cycles/013-rodo-spec-migration/card.rodo.md) — مرحلهٔ ۸: پذیرش rodo-spec به‌عنوان تنها منبع حقیقت توسعه و حذف اسناد قدیمی
- [001-flow-sync-skeleton-dryrun](cycles/001-flow-sync-skeleton-dryrun/card.rodo.md) — فاز A: اسکلت همگام‌ساز Flow و اجرای آزمایشی (dry-run)
- [014-flow-batch-submit-refs](cycles/014-flow-batch-submit-refs/card.rodo.md) — فاز B: ارسال دسته‌ای پرامپت‌ها و اتصال مراجع با نام
- [016-flow-ui-panel-selfheal](cycles/016-flow-ui-panel-selfheal/card.rodo.md) — فاز D: پنل کاربری در بازبینی و خودترمیمی خطاها
- [017-tts-reliability](cycles/017-tts-reliability/card.rodo.md) — پایداری و تاب‌آوری ساخت گفتار و تبدیل متن به صدا (TTS)
- [015-flow-download-naming-retries](cycles/015-flow-download-naming-retries/card.rodo.md) — Phase C: Intercepted downloads, output naming, and resilient retries
- [019-small-fixes](cycles/019-small-fixes/card.rodo.md) — رفع ایرادهای کوچک
- [020-mobile-bidi-polish](cycles/020-mobile-bidi-polish/card.rodo.md) — صیقل موبایل و راست‌به‌چپ
- [021-premiere-parity](cycles/021-premiere-parity/card.rodo.md) — خروجی پریمیر نزدیک به پروژهٔ واقعی
- [022-cleaner-menus-selection](cycles/022-cleaner-menus-selection/card.rodo.md) — منوی تمیزتر، انتخاب چندتایی و inbox
- [023-image-providers](cycles/023-image-providers/card.rodo.md) — ساخت تصویر برای انتخاب‌ها و لایهٔ سرویس تصویر
- [024-multi-project-servers](cycles/024-multi-project-servers/card.rodo.md) — چند پروژه با هم
- [025-inline-edit-themes](cycles/025-inline-edit-themes/card.rodo.md) — ویرایش درجا، اندازهٔ نوشته و پوسته‌ها
- [026-voice-check-dialog-design](cycles/026-voice-check-dialog-design/card.rodo.md) — آزمون ساخت صدا و طرح پنجرهٔ صداها
- [027-voices-dialog](cycles/027-voices-dialog/card.rodo.md) — پنجرهٔ صداها و گوینده‌ها
- [028-selection-inbox-help-more](cycles/028-selection-inbox-help-more/card.rodo.md) — نوار انتخاب یکی، راهنمای ساده‌تر، منوی بیشتر و پاکسازی
- [029-tools-dialog](cycles/029-tools-dialog/card.rodo.md) — دیالوگ جدا برای ابزارها
- [030-engine-folder-projects](cycles/030-engine-folder-projects/card.rodo.md) — پوشهٔ engine، پروژه‌ها و آپلود سناریو
- [031-ai-services](cycles/031-ai-services/card.rodo.md) — سرویس‌های هوش مصنوعی: تنظیم هر کار، مهارت‌ها، پیشنهاد و برگرد، گفت‌وگو، دوباره بساز
- [032-self-update-tags](cycles/032-self-update-tags/card.rodo.md) — به‌روزرسانی از پنل و نسخه از برچسب گیت
- [033-hands-on-polish](cycles/033-hands-on-polish/card.rodo.md) — بازبینی دستی و صیقل امکانات تازه
- [034-premiere-fx-p1](cycles/034-premiere-fx-p1/card.rodo.md) — افکت‌های هر نما، پیش‌نمایش و خروجی پریمیر با افکت
- [035-ai-suggest-image](cycles/035-ai-suggest-image/card.rodo.md) — کارت ۱۴: دیدن تصویر نما موقع پیشنهاد افکت
- [036-click-fx-position](cycles/036-click-fx-position/card.rodo.md) — کارت ۱۵: جای افکت با کلیک روی تصویر
- [037-scene-fx-defaults](cycles/037-scene-fx-defaults/card.rodo.md) — کارت ۱۶: پیش‌فرض سبک ادیت و fx صحنه
- [047-srt-ticks](cycles/047-srt-ticks/card.rodo.md) — کارت ۲۶: تیک جدای fa.srt و en.srt

## لغوشده

> قالب هر خط: لینک چرخه، بعد « — »، بعد دلیل لغو.

## بعدی

- [002 ارتقا و جایگزینی کیفیت ۲K تصاویر تاییدشده و مدیریت خودکار زیپ در Flow (وابسته به 016)](cycles/002-flow-2k-final-and-zip/simple.md)
