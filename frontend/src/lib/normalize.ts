/**
 * Arabic text normalization — mirrors backend/core/utils.py exactly,
 * so `ٱلرَّحْمـٰنِ` typed in the UI matches `الرحمن` in search.
 */

// Same ranges as backend DIACRITICS_RE
const DIACRITICS_RE =
  /[\u0617-\u061A\u064B-\u0652\u0656-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E4\u06E7\u06E8\u06EA-\u06ED\u0640]/g;

export function stripDiacritics(s: string): string {
  if (!s) return "";
  return s.replace(DIACRITICS_RE, "");
}

export function normalizeAr(s: string): string {
  if (!s) return "";
  return stripDiacritics(s)
    .replaceAll("ٱ", "ا")
    .replaceAll("ـ", "")
    .replaceAll("آ", "ا")
    .replaceAll("أ", "ا")
    .replaceAll("إ", "ا")
    .replaceAll("ى", "ي")
    .trim();
}
