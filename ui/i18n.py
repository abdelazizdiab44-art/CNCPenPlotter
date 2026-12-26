"""English source strings with an Arabic translation table."""
_lang = "en"

_ROWS = """Dashboard|لوحة القيادة
Manual control|التحكم اليدوي
Text writing|كتابة النصوص
Drawing area|مساحة الرسم
Run jobs|تنفيذ المهام
Job history|سجل المهام
Settings|الإعدادات
About|حول المشروع
Simulation: on|المحاكاة: مفعلة
Simulation: off|المحاكاة: متوقفة
Connect Arduino|اتصال بـ Arduino
Disconnect|قطع الاتصال
Connecting…|جاري الاتصال…
Emergency stop|إيقاف فوري
Arduino Uno|Arduino Uno
Connected|متصل
Disconnected|غير متصل
Machine|الماكينة
Ready|جاهزة
Not ready|غير جاهزة
Current job|الشغل الحالي
Progress|التقدم
None|لا يوجد
3D view|منظور ثلاثي
Top|علوي
Front|أمامي
Reset view|إعادة ضبط
Rotate|دوران
Zoom|زووم
Pen up|رفع القلم
Pen down|خفض القلم
PenBot model|مجسم PenBot
Step (mm)|الخطوة (mm)
Center|المنتصف
Go|انتقال
Home|تصفير
New job|مهمة جديدة
Type the text to draw…|اكتب النص المطلوب…
Run|تنفيذ
Upload image|رفع صورة
Upload .txt file|رفع ملف نصي
Generating path…|جاري توليد المسار…
Path generation failed. Check MATLAB and the input.|فشل توليد المسار. راجع MATLAB والمدخلات.
Job started.|بدأ التنفيذ.
Job finished.|اكتمل التنفيذ.
Job stopped.|تم إيقاف المهمة.
A job is already running.|توجد مهمة قيد التنفيذ.
Connect the Arduino or turn simulation on.|وصّل Arduino أو فعّل المحاكاة.
The Arduino did not respond.|لم يستجب Arduino.
Could not connect. Check the port in Settings.|تعذر الاتصال. راجع المنفذ في الإعدادات.
Font size (mm)|حجم الخط (mm)
Font style|نوع الخط
Alignment|المحاذاة
Left|يسار
Right|يمين
Freehand|رسم حر
Line|خط
Rectangle|مستطيل
Ellipse|دائرة
Undo|تراجع
Clear|مسح
Pause|إيقاف مؤقت
Resume|استئناف
Stop|إيقاف
Run again|إعادة التنفيذ
Replay drawing|إعادة العرض
Delete history|مسح السجل
Time|الوقت
Job|المهمة
Points|النقاط
Status|الحالة
Finished|مكتملة
Stopped|متوقفة
Serial port|منفذ COM
Automatic|تلقائي
Baud rate|سرعة البود
MATLAB command|أمر MATLAB
Save|حفظ
Saved.|تم الحفظ.
A4 pen plotter controller by The Outliers. Built with Python, PySide6, MATLAB and Arduino Uno.|برنامج تحكم في راسمة A4 من فريق The Outliers، مبني بـ Python و PySide6 و MATLAB و Arduino Uno."""
_AR = dict(row.split("|", 1) for row in _ROWS.splitlines())


def tr(text: str) -> str:
    return _AR.get(text, text) if _lang == "ar" else text


def set_language(lang: str) -> None:
    global _lang
    _lang = lang


def language() -> str:
    return _lang
