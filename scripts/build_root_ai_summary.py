#!/usr/bin/env python3
"""سكربت موروث (2.x) — أُوقف بعد حذف أعمدة summary_ar من قاعدة 3.0.

استعمل المسار النشط:
  python3 scripts/apply_audited_payload.py <payload.json> <root>
"""

import sys


def main():
    print("REFUSED: build_root_ai_summary.py موروث ولا يصلح لمنهجية 3.0.")
    print("استعمل scripts/apply_audited_payload.py للحمولات النشطة.")
    return 2


if __name__ == "__main__":
    sys.exit(main())
