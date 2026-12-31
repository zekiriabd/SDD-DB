<div dir="rtl">

# تطوير SDD-DB

[English](developper.md) · [Français](developper.fr.md) · **العربية** · [العودة إلى الصفحة الرئيسية](../README.ar.md)

## كيف بُنيت الأداة

وكيل واحد يغيّر دوره حسب المرحلة: محلّل، مصمّم نماذج، مراقب، مسؤول قواعد بيانات. ومحرّك مكتوب بلغة Python يقول له ماذا يفعل، ويتحقق من النموذج، ويحسب المخطط، ثم يقارن كل سكربت بما وافقت عليه.

| المجلد | المحتوى |
|---|---|
| &lrm;`.sddm/moteur/`&lrm; | المحرّك: الفحوص، المخطط، السكربتات، التجارب، السجلّ |
| &lrm;`.sddm/skills/`&lrm; | أدوار الوكيل |
| &lrm;`.sddm/commands/`&lrm; | الأوامر |
| &lrm;`.sddm/schemas/`&lrm; | صيغ ملفات المشروع |
| &lrm;`.sddm/reverse/`&lrm; | قراءة قاعدة موجودة |
| &lrm;`.sddm/hooks/`&lrm; | الحاجز الواقي |
| &lrm;`.claude/`&lrm;، &lrm;`.agents/`&lrm;، &lrm;`.gemini/`&lrm;، `CLAUDE.md`، `AGENTS.md`، `GEMINI.md` | يولّدها `bootstrap.py`، لا تعدّلها |
| &lrm;`projets/`&lrm; | مشاريعك، لا تُنشر أبدًا |

## تعديل الأداة

المجلد &lrm;`.sddm/`&lrm; هو المصدر الوحيد. بعد كل تغيير:

</div>

```
python bootstrap.py                    # Claude Code, Codex, Gemini CLI
python bootstrap.py --harness claude   # Claude Code
```

<div dir="rtl">

يرفض `bootstrap.py` التعليمات الطويلة جدًا: كل دور لا يتجاوز 4 كيلوبايت.

يمكن للذكاء الاصطناعي تعديل التطبيق عندما تطلب منه ذلك.

## الحاجز الواقي

يحمي كلمات مرورك وموافقاتك والملفات التي يحسبها المحرّك في &lrm;`projets/`&lrm;. وهو يساعد ضد الأخطاء العادية، وليس حاجزًا محكمًا.

يتحقق من إجابتك « Oui » في Claude Code. **أما في Codex و Gemini CLI فهذا التحقق غير موجود.**

</div>
