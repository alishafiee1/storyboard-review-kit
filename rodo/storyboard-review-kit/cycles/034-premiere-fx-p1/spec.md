# spec: افکت‌های پریمیر، فاز ۱

## قواعد
- R1 کتابخانهٔ افکت: هر افکت یک فایل `engine/tools/fx/eff_<id>.py` با META کامل (نوع baked یا live، دسته، پارامتر با min/max/default) و فقط یکی از `render`، `layer_rgba`، `keyframes`، `blend`.
- R2 `scenario/fx/IMG###.scene.json` فقط داده است (نه کد)؛ ذخیرهٔ اتمیک، LF، UTF-8؛ هش پایدار؛ فایل قدیمی `fx-layers.json` در حافظه تبدیل می‌شود و چیزی نمی‌نویسد.
- R3 کاتالوگ `engine/fx/catalog.json` از META ساخته می‌شود؛ سبک‌ها در `engine/fx/styles/`.
- R4 راهنمای هوش مصنوعی `engine/fx/SKILL.md` و `engine/skills/ai/fx.md`؛ پیشنهاد فقط اعتبارسنجی می‌شود و ذخیره نمی‌شود.
- R5 پیش‌نمایش یک نما با دسته‌های قبل و بعد (handles ۰ تا ۵)، کش در `.kit/fx-cache/<sha256>`؛ هیچ فایل دیگری عوض نمی‌شود.
- R6 رابط: بخش «افکت‌ها و پیش‌نمایش» در منو؛ `fx-compile`، `fx-play` (پنهان تا وجود خروجی یا ویدیو)، `fx-player`، `fx-msg`.
- R7 خروجی `premiere_export.py --fx`؛ بدون `--fx` خروجی بایت‌به‌بایت مثل قبل.
- R8 مستندات، چرخهٔ ۰۳۴ و ENGINE.txt.

## R7 قواعد ساخت XML (درس پروژهٔ میمو)
هر `clipitem` باید `masterclipid` و `<enabled>TRUE</enabled>` داشته باشد؛ هر `file` باید `timecode` (نرخ، 00:00:00:00، فریم ۰، NDF) داشته باشد؛ کلیپ `.mov` و `.png` باید `<alphatype>straight</alphatype>` داشته باشد؛ هر `track` با `<enabled>TRUE</enabled><locked>FALSE</locked>` تمام شود. بدون اینها پریمیر کلیپ‌های ویدیوی متحرک روی V2 به بالا را بی‌صدا حذف می‌کند.

## پذیرش
- `py -m unittest discover -s engine/tools/tests -p "test_*.py"` و `py engine/tools/tests/run.py` سبز.
- `test_fx_premiere.py` هر قاعدهٔ بالا و هر حالت منفی `premiere_check.py` را می‌سنجد.

## تصمیم‌ها
- افکتی که پریمیر نمی‌تواند بسازد پخته است؛ وقتی مطمئن نیستیم زنده.
- OpenCV اختیاری است؛ اول Pillow و numpy.
- مونتاژ نهایی با کیفیت کامل در فاز ۲.
