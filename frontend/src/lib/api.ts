/**
 * Typed API client for the quran-words Django backend.
 * Server Components use these helpers (cached); the client only navigates routes.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

// ------------------------------------------------------------------ //
// Types — mirror backend serializers exactly
// ------------------------------------------------------------------ //

export interface Surah {
  id: number;
  name_ar: string;
  name_en: string;
  ayah_count: number;
  revelation_type: string;
  juz_start: number;
}

export interface Ayah {
  id: number;
  surah: number;
  surah_name: string;
  ayah: number;
  text_uthmani: string | null;
  text_imlaei: string | null;
  word_count: number | null;
  juz: number | null;
  hizb: number | null;
  rub_el_hizb: number | null;
  page_number: number | null;
  manzil_number: number | null;
  ruku_number: number | null;
  sajdah_number: number | null;
}

export interface Word {
  id: number;
  text: string;
  text_clean: string | null;
  translation: string | null;
  transliteration: string | null;
  position_in_ayah: number | null;
}

export interface Morphology {
  word_ayah: number;
  pos: string | null;
  form: string | null;
  aspect: string | null;
  mood: string | null;
  voice: string | null;
  person: string | null;
  gender: string | null;
  number: string | null;
  grammatical_case: string | null;
  state: string | null;
  derivation: string | null;
  special: string | null;
  root: number | null;
  root_text: string | null;
  /** المعنى السريع للجذر — متوفر في استجابة ayah-words فقط (للتوافق) */
  root_gloss?: string | null;
  /** المعنى الحسي للجذر (أول أقسام الملخص الذكي، بـMarkdown) — متوفر في استجابة ayah-words */
  root_ai_hissi?: string | null;
  lemma: number | null;
  lemma_text: string | null;
  segments: string | null;
}

export interface RootItem {
  id: number;
  root: string;
  meanings_count: number;
  masadir_count: number;
  derivatives_count: number;
  /** عدد المعاني المنظَّمة (يُبنى بـ scripts/build_senses.py) */
  senses_count: number;
  /** عدد المشتقات القرآنية ذات المعنى */
  lemma_count: number;
  /** يرد في الجذر مزيدٌ على الباب الرابع (ليس جذراً رباعياً) */
  is_quadriliteral: boolean;
  /** المعنى السريع المختصر (يُبنى بـ scripts/build_senses.py) — للتوافق */
  gloss_ar?: string | null;
  gloss_en?: string | null;
  gloss_source?: string | null;
  /** الملخص الذكي للجذر (يُبنى بـ scripts/build_senses.py) — للتوافق */
  ai_summary_ar?: string | null;
  ai_summary_model?: string | null;
  ai_summary_generated_at?: string | null;
  /** الملخص الذكي الكامل: الأقسام الثلاثة بـMarkdown + المراجع + البيانات الوصفية */
  ai_summary?: AiSummary | null;
}

/** أقسام الملخص الذكي — محتوى Markdown (غامق/نقاط/فقرات)، وrefs مصفوفات مراجع */
export interface AiSummary {
  hissi: string | null;
  tatawwur: string | null;
  furuq: string | null;
  hissi_refs: string[];
  tatawwur_refs: string[];
  furuq_refs: string[];
  model: string | null;
  generated_at: string | null;
}

export interface Masdar {
  id: number;
  root_ref: number;
  root_text: string;
  form: string | null;
  lemma: number | null;
  masdar_ar: string;
  masdar_plain: string;
  pattern: string | null;
  is_attested: boolean | null;
  source: string | null;
  confidence: number | null;
}

export interface Derivative {
  id: number;
  root_ref: number;
  root_text: string;
  pattern: string;
  derivative_type: string;
  form_ar: string;
  form_plain: string;
  pos: string | null;
  is_quranic: boolean | null;
  camel_valid: boolean | null;
  example_word: number | null;
  example_word_text: string | null;
  source: string | null;
}

export interface Meaning {
  id: number;
  root: number;
  root_text: string;
  definition: string | null;
  book_name: string | null;
  source_url: string | null;
}

export type SenseType = "core" | "literal" | "figurative" | "derivative" | "quranic";

/** معنى مشتقّ قرآني في سياقه — root_lemma_senses */
export interface LemmaSense {
  id: number;
  lemma_ar: string;
  pos: string | null;
  pos_label: string;
  verb_form: string | null;
  is_quad: boolean;
  ayah_count: number | null;
  occurrences: number | null;
  word_forms: string[];
  sense_rank: number | null;
  sense_type: SenseType;
  sense_ar: string;
  detail_ar: string | null;
  parent_sense_ar: string | null;
  quran_examples: SenseExample[];
  support_books: string[];
  support_quote: string | null;
  sparse_context: boolean;
  confidence: number | null;
}

export interface SenseExample {
  surah: number;
  ayah: number;
  word: string;
}

/** معنى واحد منظَّم للجذر — بديل حزمة المعاجم الخام (scripts/build_senses.py) */
export interface Sense {
  id: number;
  root: number;
  root_text: string;
  sense_rank: number;
  sense_type: SenseType;
  sense_type_label: string;
  sense_ar: string;
  detail_ar: string | null;
  support_books: string[];
  support_quote: string | null;
  quran_lemma: string | null;
  quran_occurrences: number | null;
  quran_examples: SenseExample[];
  confidence: number | null;
}

export interface AyahWordEntry {
  word_ayah_id: number;
  position: number;
  location: string | null;
  word: Word;
  morphology: Morphology | null;
}

export interface AyahWithWords extends Omit<Ayah, "text_imlaei"> {
  surah_name_en: string;
  words: AyahWordEntry[];
}

export interface SearchResult {
  query: string;
  normalized: string;
  roots: RootItem[];
  masadir: Masdar[];
  derivatives: Derivative[];
  words: Word[];
  ayat: Ayah[];
}

export interface Stats {
  surahs: number;
  ayat: number;
  words: number;
  roots: number;
  masadir: number;
  derivatives: number;
  word_occurrences: number;
}

export interface WordDetail {
  word: Word;
  root: {
    id: number;
    root: string;
    ai_summary_ar?: string | null;
    ai_summary_model?: string | null;
    ai_summary_generated_at?: string | null;
    ai_summary?: AiSummary | null;
  } | null;
  occurrences: {
    word_ayah_id: number;
    ayah: Ayah;
    position: number;
    location: string | null;
    morphology: Morphology | null;
  }[];
  occurrences_count: number;
  masadir: Masdar[];
  derivatives: Derivative[];
  meanings: Meaning[];
}

export interface Source {
  id: number;
  name: string;
  description: string | null;
  url: string | null;
}

export interface MushafPageBoundary {
  page_number: number;
  start_surah: number;
  start_ayah: number;
  end_surah: number;
  end_ayah: number;
  ayah_count: number;
  juz?: number;
  hizb?: number;
}

export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// ------------------------------------------------------------------ //
// Fetch helpers
// ------------------------------------------------------------------ //

type Params = Record<string, string | number | boolean | undefined>;

function buildUrl(path: string, params?: Params): string {
  const url = new URL(path.replace(/^\//, ""), API_URL.endsWith("/") ? API_URL : API_URL + "/");
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== "") url.searchParams.set(k, String(v));
    }
  }
  return url.toString();
}

async function get<T>(
  path: string,
  params?: Params,
  revalidate = 3600,
  init?: RequestInit
): Promise<T> {
  const fetchInit: RequestInit =
    revalidate === 0
      ? { cache: 'no-store', ...init }
      : { next: { revalidate }, ...init };
  // Allow caller to override next.revalidate via init
  if (init?.next && revalidate !== 0) {
    (fetchInit as RequestInit & { next?: { revalidate?: number } }).next = {
      revalidate,
      ...(init.next as object),
    };
  }
  const res = await fetch(buildUrl(path, params), fetchInit);
  if (!res.ok) {
    throw new Error(`API ${res.status} for ${path}`);
  }
  return res.json() as Promise<T>;
}

// ------------------------------------------------------------------ //
// Endpoint helpers
// ------------------------------------------------------------------ //

export const api = {
  stats: () => get<Stats>("/stats/", undefined, 600),

  surahs: () => get<Surah[]>("/surahs/"),

  roots: (params?: { q?: string; page?: number }) =>
    get<Paginated<RootItem>>("/roots/", params),

  /** جذر واحد بالتفصيل — يحمل ai_summary الكامل (الأقسام الخمسة + المراجع) */
  root: (id: number) => get<RootItem>(`/roots/${id}/`, undefined, 3600),

  search: (q: string, type = "all") =>
    get<SearchResult>("/search/", { q, type }, 300),

  masadir: (params?: { root?: string; q?: string; page?: number; page_size?: number }) =>
    get<Paginated<Masdar>>("/masadir/", params),

  derivatives: (params?: {
    root?: string;
    q?: string;
    is_quranic?: boolean;
    page?: number;
    page_size?: number;
  }) => get<Paginated<Derivative>>("/derivatives/", params),

  meanings: (params?: { root?: string; root_id?: number; q?: string }) =>
    get<Paginated<Meaning>>("/meanings/", params),

  senses: (params?: { root?: string; root_id?: number; sense_type?: string }) =>
    get<Paginated<Sense>>("/senses/", params),

  lemmaSenses: (params?: { root?: string; root_id?: number; is_quad?: boolean }) =>
    get<Paginated<LemmaSense>>("/lemma-senses/", params),

  words: (params?: {
    q?: string;
    root?: string;
    masdar?: string;
    surah?: number;
    page?: number;
    page_size?: number;
  }) => get<Paginated<Word>>("/words/", params),

  ayat: (params?: {
    q?: string;
    search?: string;
    surah?: number;
    page?: number;
    page_size?: number;
    page_number?: number;
    juz?: number;
    hizb?: number;
    rub_el_hizb?: number;
    manzil_number?: number;
    ruku_number?: number;
  }) => get<Paginated<Ayah>>("/ayat/", params, 300),

  wordDetail: (id: number) => get<WordDetail>(`/words/${id}/detail/`, undefined, 3600),

  pages: () =>
    get<MushafPageBoundary[]>("/pages/", undefined, 86400),

  mushafPage: (page_number: number) =>
    get<{ page: MushafPageBoundary; ayat: Ayah[] }>(`/pages/${page_number}/`, undefined, 3600),

  mushafAyahWords: (params: { page_number: number; surah?: number }) => {
    // Direct ORM: backend bypasses pagination when page_number is present and returns AyahWithWords[]
    return get<AyahWithWords[]>(
      "/ayah-words/",
      { page_number: params.page_number, surah: params.surah },
      3600
    );
  },

  ayahWords: (params?: {
    surah?: number;
    root?: string;
    juz?: number;
    hizb?: number;
    rub_el_hizb?: number;
    page_number?: number;
    manzil_number?: number;
    ruku_number?: number;
    page?: number;
    page_size?: number;
  }) => {
    // Next.js Data Cache rejects entries >2MB. 50 ayat with morphology (surah view)
    // is ~2.2MB, so bypass cache for large page_size. Root view (20) stays cached.
    const shouldBypassCache = (params?.page_size ?? 20) > 30;
    return get<Paginated<AyahWithWords>>(
      "/ayah-words/",
      params,
      shouldBypassCache ? 0 : 3600
    );
  },

  sources: () => get<Source[]>("/sources/", undefined, 86400),
};
