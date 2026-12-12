import json

from rest_framework import serializers

from .models import Root, RootMeaning


def parse_refs(raw: str | None) -> list[str]:
    """يفكّ مصفوفة مراجع مخزَّنة كنص JSON (مثل '["المقاييس"]') بأمان."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return (
            parsed
            if isinstance(parsed, list) and all(isinstance(x, str) for x in parsed)
            else []
        )
    except (ValueError, TypeError):
        return []


def first_markdown_bullet(raw: str | None) -> str | None:
    """أول عنصر نقطي في Markdown — للمعاينات المختصرة."""
    fallback = None
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("- "):
            return line[2:].strip()
        fallback = fallback or line
    return fallback


def ai_summary_preview(s) -> str | None:
    """معاينة قصيرة للجذر من أول بند في القسم الحسي."""
    return first_markdown_bullet(getattr(s, "hissi", None)) if s else None


def ai_summary_payload(s) -> dict | None:
    """الأقسام النشطة الثلاثة + المراجع + البيانات الوصفية."""
    if s is None:
        return None
    return {
        "hissi": s.hissi,
        "tatawwur": s.tatawwur,
        "furuq": s.furuq,
        "hissi_refs": parse_refs(getattr(s, "hissi_refs", None)),
        "tatawwur_refs": parse_refs(getattr(s, "tatawwur_refs", None)),
        "furuq_refs": parse_refs(getattr(s, "furuq_refs", None)),
        "model": s.model,
        "generated_at": s.generated_at,
    }


class RootSerializer(serializers.ModelSerializer):
    meanings_count = serializers.SerializerMethodField()
    masadir_count = serializers.SerializerMethodField()
    derivatives_count = serializers.SerializerMethodField()
    gloss_ar = serializers.SerializerMethodField()
    gloss_en = serializers.SerializerMethodField()
    gloss_source = serializers.SerializerMethodField()
    ai_summary_ar = serializers.SerializerMethodField()
    ai_summary_model = serializers.SerializerMethodField()
    ai_summary_generated_at = serializers.SerializerMethodField()
    ai_summary = serializers.SerializerMethodField()

    class Meta:
        model = Root
        fields = [
            "id",
            "root",
            "meanings_count",
            "masadir_count",
            "derivatives_count",
            "gloss_ar",
            "gloss_en",
            "gloss_source",
            "ai_summary_ar",
            "ai_summary_model",
            "ai_summary_generated_at",
            "ai_summary",
        ]

    def get_meanings_count(self, obj):
        return getattr(obj, "meanings_count", 0)

    def get_masadir_count(self, obj):
        return getattr(obj, "masadir_count", 0)

    def get_derivatives_count(self, obj):
        return getattr(obj, "derivatives_count", 0)

    def get_gloss_ar(self, obj):
        g = getattr(obj, "_gloss", None)
        return g.gloss_ar if g else None

    def get_gloss_en(self, obj):
        g = getattr(obj, "_gloss", None)
        return g.gloss_en if g else None

    def get_gloss_source(self, obj):
        g = getattr(obj, "_gloss", None)
        return g.ar_source if g else None

    def get_ai_summary_ar(self, obj):
        return ai_summary_preview(getattr(obj, "_ai_summary", None))

    def get_ai_summary_model(self, obj):
        s = getattr(obj, "_ai_summary", None)
        return s.model if s else None

    def get_ai_summary_generated_at(self, obj):
        s = getattr(obj, "_ai_summary", None)
        return s.generated_at if s else None

    def get_ai_summary(self, obj):
        """الأقسام الثلاثة + المراجع — في استجابة الجذر الواحد فقط."""
        view = self.context.get("view")
        if getattr(view, "action", None) != "retrieve":
            return None
        return ai_summary_payload(getattr(obj, "_ai_summary", None))


class RootMeaningSerializer(serializers.ModelSerializer):
    root_text = serializers.CharField(source="root.root", read_only=True)

    class Meta:
        model = RootMeaning
        fields = ["id", "root", "root_text", "definition", "book_name", "source_url"]
