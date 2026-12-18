#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""غلاف توافق خلفي لمنهجية 3.0: apply_pilot_payload.py <payload.json> <root_id> [options]

كان هذا السكربت مخصّصًا لحمولة 2.4 ذات الاثني عشر مفتاحًا. وفي 3.0 صار
غلافًا رقيقًا يحيل إلى `apply_audited_payload.py` نفسه، فلا تتفرّع حراسات
البوابة ولا تختلف الأعمدة المكتوبة:

    python3 scripts/apply_pilot_payload.py card.json 42 \
        --model v3-methodology/3.0 --date 2026-11-14 --note "تدقيق §10"

يقبل المفاتيح النشطة الستة وحدها: hissi/tatawwur/furuq مع *_refs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_audited_payload as _target  # noqa: E402


def main() -> int:
    if len(sys.argv) < 3:
        print(
            "Usage: apply_pilot_payload.py <payload.json> <root_id> "
            "[--model M] [--date D] [--note N] [--scope S]",
            flush=True,
        )
        return 2
    return _target.main()


if __name__ == "__main__":
    sys.exit(main())
