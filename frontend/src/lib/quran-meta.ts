/**
 * Quran meta derived from local DB (surahs + ayat.page_number).
 * - 30 Juz: standard boundaries (public Quranic knowledge).
 * - 604 Pages: true Madina boundaries from ayat.page_number (Quran.com API v4).
 *   Virtual arithmetic kept as fallback when pages.generated.ts is absent.
 *   True boundaries live in ./pages.generated.ts (auto-generated from DB).
 */

// ---------------------------------------------------------------------------
// Surah meta — mirrors scripts/build_db.py:SURAH_INFO + DB surahs
// ---------------------------------------------------------------------------

export interface SurahMeta {
  id: number;
  name_ar: string;
  name_en: string;
  ayah_count: number;
  revelation_type: string; // مكية | مدنية
  juz_start: number;
}

export const SURAH_META: SurahMeta[] = [
  { id: 1, name_ar: "الفاتحة", name_en: "Al-Fatiha", ayah_count: 7, revelation_type: "مكية", juz_start: 1 },
  { id: 2, name_ar: "البقرة", name_en: "Al-Baqarah", ayah_count: 286, revelation_type: "مدنية", juz_start: 1 },
  { id: 3, name_ar: "آل عمران", name_en: "Aal-E-Imran", ayah_count: 200, revelation_type: "مدنية", juz_start: 3 },
  { id: 4, name_ar: "النساء", name_en: "An-Nisa", ayah_count: 176, revelation_type: "مدنية", juz_start: 4 },
  { id: 5, name_ar: "المائدة", name_en: "Al-Ma'idah", ayah_count: 120, revelation_type: "مدنية", juz_start: 6 },
  { id: 6, name_ar: "الأنعام", name_en: "Al-An'am", ayah_count: 165, revelation_type: "مكية", juz_start: 7 },
  { id: 7, name_ar: "الأعراف", name_en: "Al-A'raf", ayah_count: 206, revelation_type: "مكية", juz_start: 8 },
  { id: 8, name_ar: "الأنفال", name_en: "Al-Anfal", ayah_count: 75, revelation_type: "مدنية", juz_start: 10 },
  { id: 9, name_ar: "التوبة", name_en: "At-Tawbah", ayah_count: 129, revelation_type: "مدنية", juz_start: 10 },
  { id: 10, name_ar: "يونس", name_en: "Yunus", ayah_count: 109, revelation_type: "مكية", juz_start: 11 },
  { id: 11, name_ar: "هود", name_en: "Hud", ayah_count: 123, revelation_type: "مكية", juz_start: 11 },
  { id: 12, name_ar: "يوسف", name_en: "Yusuf", ayah_count: 111, revelation_type: "مكية", juz_start: 12 },
  { id: 13, name_ar: "الرعد", name_en: "Ar-Ra'd", ayah_count: 43, revelation_type: "مدنية", juz_start: 13 },
  { id: 14, name_ar: "إبراهيم", name_en: "Ibrahim", ayah_count: 52, revelation_type: "مكية", juz_start: 13 },
  { id: 15, name_ar: "الحجر", name_en: "Al-Hijr", ayah_count: 99, revelation_type: "مكية", juz_start: 14 },
  { id: 16, name_ar: "النحل", name_en: "An-Nahl", ayah_count: 128, revelation_type: "مكية", juz_start: 14 },
  { id: 17, name_ar: "الإسراء", name_en: "Al-Isra", ayah_count: 111, revelation_type: "مكية", juz_start: 15 },
  { id: 18, name_ar: "الكهف", name_en: "Al-Kahf", ayah_count: 110, revelation_type: "مكية", juz_start: 15 },
  { id: 19, name_ar: "مريم", name_en: "Maryam", ayah_count: 98, revelation_type: "مكية", juz_start: 16 },
  { id: 20, name_ar: "طه", name_en: "Taha", ayah_count: 135, revelation_type: "مكية", juz_start: 16 },
  { id: 21, name_ar: "الأنبياء", name_en: "Al-Anbiya", ayah_count: 112, revelation_type: "مكية", juz_start: 17 },
  { id: 22, name_ar: "الحج", name_en: "Al-Hajj", ayah_count: 78, revelation_type: "مدنية", juz_start: 17 },
  { id: 23, name_ar: "المؤمنون", name_en: "Al-Mu'minun", ayah_count: 118, revelation_type: "مكية", juz_start: 18 },
  { id: 24, name_ar: "النور", name_en: "An-Nur", ayah_count: 64, revelation_type: "مدنية", juz_start: 18 },
  { id: 25, name_ar: "الفرقان", name_en: "Al-Furqan", ayah_count: 77, revelation_type: "مكية", juz_start: 18 },
  { id: 26, name_ar: "الشعراء", name_en: "Ash-Shu'ara", ayah_count: 227, revelation_type: "مكية", juz_start: 19 },
  { id: 27, name_ar: "النمل", name_en: "An-Naml", ayah_count: 93, revelation_type: "مكية", juz_start: 20 },
  { id: 28, name_ar: "القصص", name_en: "Al-Qasas", ayah_count: 88, revelation_type: "مكية", juz_start: 20 },
  { id: 29, name_ar: "العنكبوت", name_en: "Al-Ankabut", ayah_count: 69, revelation_type: "مكية", juz_start: 20 },
  { id: 30, name_ar: "الروم", name_en: "Ar-Rum", ayah_count: 60, revelation_type: "مكية", juz_start: 21 },
  { id: 31, name_ar: "لقمان", name_en: "Luqman", ayah_count: 34, revelation_type: "مكية", juz_start: 21 },
  { id: 32, name_ar: "السجدة", name_en: "As-Sajdah", ayah_count: 30, revelation_type: "مكية", juz_start: 21 },
  { id: 33, name_ar: "الأحزاب", name_en: "Al-Ahzab", ayah_count: 73, revelation_type: "مدنية", juz_start: 21 },
  { id: 34, name_ar: "سبأ", name_en: "Saba", ayah_count: 54, revelation_type: "مكية", juz_start: 22 },
  { id: 35, name_ar: "فاطر", name_en: "Fatir", ayah_count: 45, revelation_type: "مكية", juz_start: 22 },
  { id: 36, name_ar: "يس", name_en: "Ya-Sin", ayah_count: 83, revelation_type: "مكية", juz_start: 22 },
  { id: 37, name_ar: "الصافات", name_en: "As-Saffat", ayah_count: 182, revelation_type: "مكية", juz_start: 23 },
  { id: 38, name_ar: "ص", name_en: "Sad", ayah_count: 88, revelation_type: "مكية", juz_start: 23 },
  { id: 39, name_ar: "الزمر", name_en: "Az-Zumar", ayah_count: 75, revelation_type: "مكية", juz_start: 23 },
  { id: 40, name_ar: "غافر", name_en: "Ghafir", ayah_count: 85, revelation_type: "مكية", juz_start: 24 },
  { id: 41, name_ar: "فصلت", name_en: "Fussilat", ayah_count: 54, revelation_type: "مكية", juz_start: 24 },
  { id: 42, name_ar: "الشورى", name_en: "Ash-Shura", ayah_count: 53, revelation_type: "مكية", juz_start: 25 },
  { id: 43, name_ar: "الزخرف", name_en: "Az-Zukhruf", ayah_count: 89, revelation_type: "مكية", juz_start: 25 },
  { id: 44, name_ar: "الدخان", name_en: "Ad-Dukhan", ayah_count: 59, revelation_type: "مكية", juz_start: 25 },
  { id: 45, name_ar: "الجاثية", name_en: "Al-Jathiyah", ayah_count: 37, revelation_type: "مكية", juz_start: 25 },
  { id: 46, name_ar: "الأحقاف", name_en: "Al-Ahqaf", ayah_count: 35, revelation_type: "مكية", juz_start: 26 },
  { id: 47, name_ar: "محمد", name_en: "Muhammad", ayah_count: 38, revelation_type: "مدنية", juz_start: 26 },
  { id: 48, name_ar: "الفتح", name_en: "Al-Fath", ayah_count: 29, revelation_type: "مدنية", juz_start: 26 },
  { id: 49, name_ar: "الحجرات", name_en: "Al-Hujurat", ayah_count: 18, revelation_type: "مدنية", juz_start: 26 },
  { id: 50, name_ar: "ق", name_en: "Qaf", ayah_count: 45, revelation_type: "مكية", juz_start: 26 },
  { id: 51, name_ar: "الذاريات", name_en: "Adh-Dhariyat", ayah_count: 60, revelation_type: "مكية", juz_start: 26 },
  { id: 52, name_ar: "الطور", name_en: "At-Tur", ayah_count: 49, revelation_type: "مكية", juz_start: 27 },
  { id: 53, name_ar: "النجم", name_en: "An-Najm", ayah_count: 62, revelation_type: "مكية", juz_start: 27 },
  { id: 54, name_ar: "القمر", name_en: "Al-Qamar", ayah_count: 55, revelation_type: "مكية", juz_start: 27 },
  { id: 55, name_ar: "الرحمن", name_en: "Ar-Rahman", ayah_count: 78, revelation_type: "مدنية", juz_start: 27 },
  { id: 56, name_ar: "الواقعة", name_en: "Al-Waqi'ah", ayah_count: 96, revelation_type: "مكية", juz_start: 27 },
  { id: 57, name_ar: "الحديد", name_en: "Al-Hadid", ayah_count: 29, revelation_type: "مدنية", juz_start: 27 },
  { id: 58, name_ar: "المجادلة", name_en: "Al-Mujadilah", ayah_count: 22, revelation_type: "مدنية", juz_start: 28 },
  { id: 59, name_ar: "الحشر", name_en: "Al-Hashr", ayah_count: 24, revelation_type: "مدنية", juz_start: 28 },
  { id: 60, name_ar: "الممتحنة", name_en: "Al-Mumtahanah", ayah_count: 13, revelation_type: "مدنية", juz_start: 28 },
  { id: 61, name_ar: "الصف", name_en: "As-Saff", ayah_count: 14, revelation_type: "مدنية", juz_start: 28 },
  { id: 62, name_ar: "الجمعة", name_en: "Al-Jumu'ah", ayah_count: 11, revelation_type: "مدنية", juz_start: 28 },
  { id: 63, name_ar: "المنافقون", name_en: "Al-Munafiqun", ayah_count: 11, revelation_type: "مدنية", juz_start: 28 },
  { id: 64, name_ar: "التغابن", name_en: "At-Taghabun", ayah_count: 18, revelation_type: "مدنية", juz_start: 28 },
  { id: 65, name_ar: "الطلاق", name_en: "At-Talaq", ayah_count: 12, revelation_type: "مدنية", juz_start: 28 },
  { id: 66, name_ar: "التحريم", name_en: "At-Tahrim", ayah_count: 12, revelation_type: "مدنية", juz_start: 28 },
  { id: 67, name_ar: "الملك", name_en: "Al-Mulk", ayah_count: 30, revelation_type: "مكية", juz_start: 29 },
  { id: 68, name_ar: "القلم", name_en: "Al-Qalam", ayah_count: 52, revelation_type: "مكية", juz_start: 29 },
  { id: 69, name_ar: "الحاقة", name_en: "Al-Haqqah", ayah_count: 52, revelation_type: "مكية", juz_start: 29 },
  { id: 70, name_ar: "المعارج", name_en: "Al-Ma'arij", ayah_count: 44, revelation_type: "مكية", juz_start: 29 },
  { id: 71, name_ar: "نوح", name_en: "Nuh", ayah_count: 28, revelation_type: "مكية", juz_start: 29 },
  { id: 72, name_ar: "الجن", name_en: "Al-Jinn", ayah_count: 28, revelation_type: "مكية", juz_start: 29 },
  { id: 73, name_ar: "المزمل", name_en: "Al-Muzzammil", ayah_count: 20, revelation_type: "مكية", juz_start: 29 },
  { id: 74, name_ar: "المدثر", name_en: "Al-Muddaththir", ayah_count: 56, revelation_type: "مكية", juz_start: 29 },
  { id: 75, name_ar: "القيامة", name_en: "Al-Qiyamah", ayah_count: 40, revelation_type: "مكية", juz_start: 29 },
  { id: 76, name_ar: "الإنسان", name_en: "Al-Insan", ayah_count: 31, revelation_type: "مدنية", juz_start: 29 },
  { id: 77, name_ar: "المرسلات", name_en: "Al-Mursalat", ayah_count: 50, revelation_type: "مكية", juz_start: 29 },
  { id: 78, name_ar: "النبأ", name_en: "An-Naba", ayah_count: 40, revelation_type: "مكية", juz_start: 30 },
  { id: 79, name_ar: "النازعات", name_en: "An-Nazi'at", ayah_count: 46, revelation_type: "مكية", juz_start: 30 },
  { id: 80, name_ar: "عبس", name_en: "Abasa", ayah_count: 42, revelation_type: "مكية", juz_start: 30 },
  { id: 81, name_ar: "التكوير", name_en: "At-Takwir", ayah_count: 29, revelation_type: "مكية", juz_start: 30 },
  { id: 82, name_ar: "الانفطار", name_en: "Al-Infitar", ayah_count: 19, revelation_type: "مكية", juz_start: 30 },
  { id: 83, name_ar: "المطففين", name_en: "Al-Mutaffifin", ayah_count: 36, revelation_type: "مكية", juz_start: 30 },
  { id: 84, name_ar: "الانشقاق", name_en: "Al-Inshiqaq", ayah_count: 25, revelation_type: "مكية", juz_start: 30 },
  { id: 85, name_ar: "البروج", name_en: "Al-Buruj", ayah_count: 22, revelation_type: "مكية", juz_start: 30 },
  { id: 86, name_ar: "الطارق", name_en: "At-Tariq", ayah_count: 17, revelation_type: "مكية", juz_start: 30 },
  { id: 87, name_ar: "الأعلى", name_en: "Al-A'la", ayah_count: 19, revelation_type: "مكية", juz_start: 30 },
  { id: 88, name_ar: "الغاشية", name_en: "Al-Ghashiyah", ayah_count: 26, revelation_type: "مكية", juz_start: 30 },
  { id: 89, name_ar: "الفجر", name_en: "Al-Fajr", ayah_count: 30, revelation_type: "مكية", juz_start: 30 },
  { id: 90, name_ar: "البلد", name_en: "Al-Balad", ayah_count: 20, revelation_type: "مكية", juz_start: 30 },
  { id: 91, name_ar: "الشمس", name_en: "Ash-Shams", ayah_count: 15, revelation_type: "مكية", juz_start: 30 },
  { id: 92, name_ar: "الليل", name_en: "Al-Layl", ayah_count: 21, revelation_type: "مكية", juz_start: 30 },
  { id: 93, name_ar: "الضحى", name_en: "Ad-Duha", ayah_count: 11, revelation_type: "مكية", juz_start: 30 },
  { id: 94, name_ar: "الشرح", name_en: "Ash-Sharh", ayah_count: 8, revelation_type: "مكية", juz_start: 30 },
  { id: 95, name_ar: "التين", name_en: "At-Tin", ayah_count: 8, revelation_type: "مكية", juz_start: 30 },
  { id: 96, name_ar: "العلق", name_en: "Al-Alaq", ayah_count: 19, revelation_type: "مكية", juz_start: 30 },
  { id: 97, name_ar: "القدر", name_en: "Al-Qadr", ayah_count: 5, revelation_type: "مكية", juz_start: 30 },
  { id: 98, name_ar: "البينة", name_en: "Al-Bayyinah", ayah_count: 8, revelation_type: "مدنية", juz_start: 30 },
  { id: 99, name_ar: "الزلزلة", name_en: "Az-Zalzalah", ayah_count: 8, revelation_type: "مدنية", juz_start: 30 },
  { id: 100, name_ar: "العاديات", name_en: "Al-Adiyat", ayah_count: 11, revelation_type: "مكية", juz_start: 30 },
  { id: 101, name_ar: "القارعة", name_en: "Al-Qari'ah", ayah_count: 11, revelation_type: "مكية", juz_start: 30 },
  { id: 102, name_ar: "التكاثر", name_en: "At-Takathur", ayah_count: 8, revelation_type: "مكية", juz_start: 30 },
  { id: 103, name_ar: "العصر", name_en: "Al-Asr", ayah_count: 3, revelation_type: "مكية", juz_start: 30 },
  { id: 104, name_ar: "الهمزة", name_en: "Al-Humazah", ayah_count: 9, revelation_type: "مكية", juz_start: 30 },
  { id: 105, name_ar: "الفيل", name_en: "Al-Fil", ayah_count: 5, revelation_type: "مكية", juz_start: 30 },
  { id: 106, name_ar: "قريش", name_en: "Quraysh", ayah_count: 4, revelation_type: "مكية", juz_start: 30 },
  { id: 107, name_ar: "الماعون", name_en: "Al-Ma'un", ayah_count: 7, revelation_type: "مكية", juz_start: 30 },
  { id: 108, name_ar: "الكوثر", name_en: "Al-Kawthar", ayah_count: 3, revelation_type: "مكية", juz_start: 30 },
  { id: 109, name_ar: "الكافرون", name_en: "Al-Kafirun", ayah_count: 6, revelation_type: "مكية", juz_start: 30 },
  { id: 110, name_ar: "النصر", name_en: "An-Nasr", ayah_count: 3, revelation_type: "مدنية", juz_start: 30 },
  { id: 111, name_ar: "المسد", name_en: "Al-Masad", ayah_count: 5, revelation_type: "مكية", juz_start: 30 },
  { id: 112, name_ar: "الإخلاص", name_en: "Al-Ikhlas", ayah_count: 4, revelation_type: "مكية", juz_start: 30 },
  { id: 113, name_ar: "الفلق", name_en: "Al-Falaq", ayah_count: 5, revelation_type: "مكية", juz_start: 30 },
  { id: 114, name_ar: "الناس", name_en: "An-Nas", ayah_count: 6, revelation_type: "مكية", juz_start: 30 },
];

// ---------------------------------------------------------------------------
// Helpers: cumulative ayah index (global 1..6236)
// ---------------------------------------------------------------------------

const TOTAL_AYAT = SURAH_META.reduce((s, x) => s + x.ayah_count, 0); // 6236

// prefix sum: start index for each surah (1-indexed global)
const SURAH_START_INDEX: Record<number, number> = (() => {
  const m: Record<number, number> = {};
  let acc = 1;
  for (const s of SURAH_META) {
    m[s.id] = acc;
    acc += s.ayah_count;
  }
  return m;
})();

export function getGlobalAyahIndex(surah: number, ayah: number): number {
  const start = SURAH_START_INDEX[surah];
  if (!start) return 1;
  return start + ayah - 1;
}

export function getSurahAyahFromGlobal(index: number): { surah: number; ayah: number } {
  if (index < 1) index = 1;
  if (index > TOTAL_AYAT) index = TOTAL_AYAT;
  for (const s of SURAH_META) {
    const start = SURAH_START_INDEX[s.id];
    const end = start + s.ayah_count - 1;
    if (index >= start && index <= end) {
      return { surah: s.id, ayah: index - start + 1 };
    }
  }
  return { surah: 114, ayah: 6 };
}

// ---------------------------------------------------------------------------
// Juz — 30 (standard boundaries: public Quranic knowledge)
// We provide both:
//   - juz_start grouping (from DB) for quick surah-level filtering
//   - precise start verse for each juz (to show "يبدأ عند ...")
// ---------------------------------------------------------------------------

export interface JuzBoundary {
  juz: number;
  startSurah: number;
  startAyah: number;
  // surahs wholly or partially in this juz (derived from DB juz_start is insufficient,
  // so we list by standard boundaries)
}

export const JUZ_BOUNDARIES: JuzBoundary[] = [
  { juz: 1, startSurah: 1, startAyah: 1 },
  { juz: 2, startSurah: 2, startAyah: 142 },
  { juz: 3, startSurah: 2, startAyah: 253 },
  { juz: 4, startSurah: 3, startAyah: 93 },
  { juz: 5, startSurah: 4, startAyah: 24 },
  { juz: 6, startSurah: 4, startAyah: 148 },
  { juz: 7, startSurah: 5, startAyah: 82 },
  { juz: 8, startSurah: 6, startAyah: 111 },
  { juz: 9, startSurah: 7, startAyah: 88 },
  { juz: 10, startSurah: 8, startAyah: 41 },
  { juz: 11, startSurah: 9, startAyah: 93 },
  { juz: 12, startSurah: 11, startAyah: 6 },
  { juz: 13, startSurah: 12, startAyah: 53 },
  { juz: 14, startSurah: 15, startAyah: 1 },
  { juz: 15, startSurah: 17, startAyah: 1 },
  { juz: 16, startSurah: 18, startAyah: 75 },
  { juz: 17, startSurah: 21, startAyah: 1 },
  { juz: 18, startSurah: 23, startAyah: 1 },
  { juz: 19, startSurah: 25, startAyah: 21 },
  { juz: 20, startSurah: 27, startAyah: 56 },
  { juz: 21, startSurah: 29, startAyah: 46 },
  { juz: 22, startSurah: 33, startAyah: 31 },
  { juz: 23, startSurah: 36, startAyah: 28 },
  { juz: 24, startSurah: 39, startAyah: 32 },
  { juz: 25, startSurah: 41, startAyah: 47 },
  { juz: 26, startSurah: 46, startAyah: 1 },
  { juz: 27, startSurah: 51, startAyah: 31 },
  { juz: 28, startSurah: 58, startAyah: 1 },
  { juz: 29, startSurah: 67, startAyah: 1 },
  { juz: 30, startSurah: 78, startAyah: 1 },
];

export function getJuzForSurahAyah(surah: number, ayah: number): number {
  const idx = getGlobalAyahIndex(surah, ayah);
  // find greatest juz start <= idx
  let juz = 1;
  for (let i = JUZ_BOUNDARIES.length - 1; i >= 0; i--) {
    const b = JUZ_BOUNDARIES[i];
    const sIdx = getGlobalAyahIndex(b.startSurah, b.startAyah);
    if (idx >= sIdx) {
      juz = b.juz;
      break;
    }
  }
  return juz;
}

export function getSurahsForJuz(juz: number): SurahMeta[] {
  const b = JUZ_BOUNDARIES.find((x) => x.juz === juz);
  const nb = JUZ_BOUNDARIES.find((x) => x.juz === juz + 1);
  if (!b) return [];
  const startIdx = getGlobalAyahIndex(b.startSurah, b.startAyah);
  const endIdx = nb ? getGlobalAyahIndex(nb.startSurah, nb.startAyah) - 1 : TOTAL_AYAT;
  const startSurah = getSurahAyahFromGlobal(startIdx).surah;
  const endSurah = getSurahAyahFromGlobal(endIdx).surah;
  return SURAH_META.filter((s) => s.id >= startSurah && s.id <= endSurah);
}

// ---------------------------------------------------------------------------
// Pages — true Madina 604 from ./pages.generated.ts (fallback virtual)
// ---------------------------------------------------------------------------

export const TOTAL_PAGES = 604;
const AYAH_PER_PAGE_FALLBACK = TOTAL_AYAT / TOTAL_PAGES; // ~10.325 fallback

// True boundaries from pages.generated.ts (604 Madina)
import { MUSH_PAGE_BOUNDARIES as GEN_MUSH } from "./pages.generated";

let _mushPages: { page_number: number; start_surah: number; start_ayah: number; end_surah: number; end_ayah: number }[] | null = null;
let _mushMap: Map<number, { start_surah: number; start_ayah: number; end_surah: number; end_ayah: number }> | null = null;
if (GEN_MUSH?.length === 604) {
  _mushPages = GEN_MUSH as unknown as typeof _mushPages;
  _mushMap = new Map(_mushPages!.map((p) => [p.page_number, p]));
}

function getPageForGlobalAyahFallback(globalIndex: number): number {
  const p = Math.ceil(globalIndex / AYAH_PER_PAGE_FALLBACK);
  return Math.min(TOTAL_PAGES, Math.max(1, p));
}

export function getPageForGlobalAyah(globalIndex: number): number {
  if (_mushMap) {
    const { surah, ayah } = getSurahAyahFromGlobal(globalIndex);
    for (const p of _mushPages!) {
      const sS = getGlobalAyahIndex(p.start_surah, p.start_ayah);
      const sE = getGlobalAyahIndex(p.end_surah, p.end_ayah);
      if (globalIndex >= sS && globalIndex <= sE) return p.page_number;
    }
  }
  return getPageForGlobalAyahFallback(globalIndex);
}

export function getPageForSurahAyah(surah: number, ayah: number): number {
  if (_mushMap) {
    const idx = getGlobalAyahIndex(surah, ayah);
    for (const p of _mushPages!) {
      const sS = getGlobalAyahIndex(p.start_surah, p.start_ayah);
      const sE = getGlobalAyahIndex(p.end_surah, p.end_ayah);
      if (idx >= sS && idx <= sE) return p.page_number;
    }
  }
  return getPageForGlobalAyah(getGlobalAyahIndex(surah, ayah));
}

export function getPageRange(page: number): { start: { surah: number; ayah: number }; end: { surah: number; ayah: number } } {
  if (_mushMap) {
    const b = _mushMap.get(page);
    if (b) return { start: { surah: b.start_surah, ayah: b.start_ayah }, end: { surah: b.end_surah, ayah: b.end_ayah } };
  }
  const p = Math.min(TOTAL_PAGES, Math.max(1, page));
  const startIdx = Math.floor((p - 1) * AYAH_PER_PAGE_FALLBACK) + 1;
  const endIdx = Math.min(TOTAL_AYAT, Math.floor(p * AYAH_PER_PAGE_FALLBACK));
  return {
    start: getSurahAyahFromGlobal(startIdx),
    end: getSurahAyahFromGlobal(endIdx),
  };
}

export function getSurahsForPage(page: number): SurahMeta[] {
  const r = getPageRange(page);
  return SURAH_META.filter((s) => s.id >= r.start.surah && s.id <= r.end.surah);
}

export function isTrueMushafPages(): boolean {
  return _mushMap !== null;
}

// Group pages into chunks for UI (e.g., 20 pages per block)
export function getPageBlocks(blockSize = 20): { block: number; pages: number[] }[] {
  const blocks: { block: number; pages: number[] }[] = [];
  for (let b = 0; b < Math.ceil(TOTAL_PAGES / blockSize); b++) {
    const start = b * blockSize + 1;
    const end = Math.min(TOTAL_PAGES, (b + 1) * blockSize);
    const pages: number[] = [];
    for (let p = start; p <= end; p++) pages.push(p);
    blocks.push({ block: b + 1, pages });
  }
  return blocks;
}
