Feature: افکت‌های هر نما و خروجی پریمیر

  @R6
  Scenario: دکمهٔ پخش تا وقتی خروجی نباشد پنهان است
    Given نمایی که نه خروجی ساخته‌شده دارد و نه ویدیو
    When بخش افکت‌ها را در منو باز می‌کنم
    Then دکمهٔ ساخت دیده می‌شود و دکمهٔ پخش پنهان است و تصویر ثابت سر جایش است

  @R6
  Scenario: نمایی که ویدیو دارد دکمهٔ پخش دارد
    Given ویدیویی به نام نما در videos/clips
    When بخش افکت‌ها را باز می‌کنم
    Then دکمهٔ پخش دیده می‌شود و پخش‌کننده همان ویدیو را باز می‌کند

  @R5
  Scenario: ساخت پیش‌نمایش و پخش
    When ساخت پیش‌نمایش را می‌زنم
    Then بعد از پیشرفت، پیام آماده و دکمهٔ پخش ظاهر می‌شود

  @R7
  Scenario: خروجی با افکت زنده کلیدفریم دارد
    Given نمایی با kenburns
    When premiere_export.py --fx اجرا می‌شود
    Then کلیپ V1 همان تصویر اصلی با کلیدفریم Basic Motion است و چیزی پخته نشده

  @R7
  Scenario: افکت پخته کلیپ رندرشده می‌گیرد
    Given نمایی با heat_haze
    When خروجی ساخته می‌شود
    Then کلیپ V1 به فایل BAKED در media اشاره می‌کند و آن فایل وجود دارد

  @R7
  Scenario: ذرات روی تراک بالاتر با آلفا
    Given نمایی با dust
    When خروجی ساخته می‌شود
    Then یک کلیپ mov روی V2 با alphatype straight و کیفریم Opacity هست

  @R7
  Scenario Outline: premiere_check هر ایراد ساختار را رد می‌کند
    Given یک XML خروجی با ایرادِ <ایراد>
    When premiere_check.py اجرا می‌شود
    Then خروج ۱ است
    Examples:
      | ایراد              |
      | masterclipid نیست  |
      | timecode فایل نیست |
      | alphatype نیست     |
      | enabled و locked   |
      | کیفریم بیرون کلیپ  |
      | هم‌پوشانی تراک     |
      | رسانهٔ گمشده       |
