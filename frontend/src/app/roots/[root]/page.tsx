import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import type { RootItem } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MasdarList, DerivativeGrid, MeaningList } from "@/components/masdar-list";
import { PaginationControls } from "@/components/pagination-controls";
import { ReportIssueCard } from "@/components/report-issue-button";
import { RootAyahList } from "@/components/root-ayah-list";
import { AiMetaLine, AiSummaryDetail } from "@/components/ai-summary-card";
import { api } from "@/lib/api";

interface RootPageProps {
  params: Promise<{ root: string }>;
  searchParams: Promise<{ page?: string; ayahPage?: string; tab?: string }>;
}

export async function generateMetadata({
  params,
}: RootPageProps): Promise<Metadata> {
  const { root } = await params;
  return { title: `الجذر ${decodeURIComponent(root)}` };
}

export default async function RootPage({ params, searchParams }: RootPageProps) {
  const { root: rawRoot } = await params;
  const { page: pageParam, ayahPage: ayahPageParam, tab: tabParam } = await searchParams;
  const page = Math.max(1, parseInt(pageParam ?? "1", 10) || 1);
  const ayahPage = Math.max(1, parseInt(ayahPageParam ?? "1", 10) || 1);
  const rootText = decodeURIComponent(rawRoot).trim();

  // Resolve the root id by exact text match first
  const found = await api.roots({ q: rootText });
  const hit =
    found.results.find((r: RootItem) => r.root === rootText) ?? found.results[0];

  if (!hit) notFound();

  // الجذر الواحد بالتفصيل — يحمل ai_summary الكامل (الأقسام الثلاثة + المراجع)
  const match = await api.root(hit.id);

  const [meanings, masadir, derivatives, words, ayat] = await Promise.all([
    api.meanings({ root_id: match.id }),
    api.masadir({ root: rootText }),
    api.derivatives({ root: rootText }),
    api.words({ root: rootText, page }),
    api.ayahWords({ root: rootText, page: ayahPage, page_size: 20 }),
  ]);

  const quranicCount = derivatives.results.filter((d) => d.is_quranic).length;

  return (
    <div className="space-y-8" dir="rtl">
      <header className="space-y-4">
        <div className="flex items-baseline gap-3">
          <h1 className="font-quran text-5xl font-bold">{match.root}</h1>
          <Badge variant="secondary">جذر</Badge>
        </div>
        <ReportIssueCard rootText={rootText} rootId={match.id} />
        <p className="text-sm text-muted-foreground tabular-nums">
          {words.count.toLocaleString("ar-EG")} كلمة ·{" "}
          {masadir.count.toLocaleString("ar-EG")} مصدر ·{" "}
          {derivatives.count.toLocaleString("ar-EG")} مشتق (
          {quranicCount.toLocaleString("ar-EG")} قرآني)
        </p>
      </header>

      <Tabs dir="rtl" defaultValue={tabParam ?? "summary"} className="gap-4">
        <TabsList dir="rtl" className="justify-start">
          <TabsTrigger value="summary">
            الأقسام الدلالية
          </TabsTrigger>
          <TabsTrigger value="meanings">
            المعاني{" "}
            <span className="tabular-nums text-muted-foreground">
              {meanings.count}
            </span>
          </TabsTrigger>
          <TabsTrigger value="masadir">
            المصادر{" "}
            <span className="tabular-nums text-muted-foreground">
              {masadir.count}
            </span>
          </TabsTrigger>
          <TabsTrigger value="derivatives">
            المشتقات{" "}
            <span className="tabular-nums text-muted-foreground">
              {derivatives.count}
            </span>
          </TabsTrigger>
          <TabsTrigger value="words">
            الكلمات{" "}
            <span className="tabular-nums text-muted-foreground">
              {words.count}
            </span>
          </TabsTrigger>
          <TabsTrigger value="ayat">
            الآيات{" "}
            <span className="tabular-nums text-muted-foreground">
              {ayat.count}
            </span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="summary" dir="rtl" className="text-right">
          <div className="max-w-4xl mx-auto">
            {match.ai_summary ? (
              <>
                <AiMetaLine
                  model={match.ai_summary.model ?? match.ai_summary_model}
                  generatedAt={
                    match.ai_summary.generated_at ?? match.ai_summary_generated_at
                  }
                  className="mb-3"
                />
                <AiSummaryDetail summary={match.ai_summary} />
              </>
            ) : (
              <p className="rounded-xl border bg-muted/30 px-6 py-5 text-sm text-muted-foreground/70 italic leading-relaxed">
                الأقسام الدلالية لهذا الجذر غير متوفرة حالياً — قاعدة البيانات قيد التحديث وستُضاف قريباً.
              </p>
            )}
          </div>
        </TabsContent>

        <TabsContent value="meanings" dir="rtl" className="space-y-3 text-right">
          <MeaningList meanings={meanings.results} />
        </TabsContent>

        <TabsContent value="masadir" dir="rtl" className="space-y-3 text-right">
          <MasdarList masadir={masadir.results} />
        </TabsContent>

        <TabsContent value="derivatives" dir="rtl" className="space-y-3 text-right">
          <DerivativeGrid derivatives={derivatives.results} />
        </TabsContent>

        <TabsContent value="words" dir="rtl" className="space-y-4 text-right">
          <WordsTable
            words={words.results.map((w) => ({
              id: w.id,
              text: w.text,
              translation: w.translation,
              transliteration: w.transliteration,
            }))}
          />
          <PaginationControls
            page={page}
            count={words.count}
            pageSize={20}
            basePath={`/roots/${encodeURIComponent(rootText)}`}
            pageParam="page"
            extraParams={{
              ...(ayahPage > 1 ? { ayahPage: String(ayahPage) } : {}),
              ...(tabParam ? { tab: tabParam } : { tab: "words" }),
            }}
          />
        </TabsContent>

        <TabsContent value="ayat" dir="rtl" className="space-y-4 text-right">
          <RootAyahList ayat={ayat.results} rootText={rootText} />
          <PaginationControls
            page={ayahPage}
            count={ayat.count}
            pageSize={20}
            basePath={`/roots/${encodeURIComponent(rootText)}`}
            pageParam="ayahPage"
            extraParams={{
              ...(page > 1 ? { page: String(page) } : {}),
              tab: "ayat",
            }}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function WordsTable({
  words,
}: {
  words: {
    id: number;
    text: string;
    translation: string | null;
    transliteration: string | null;
  }[];
}) {
  if (!words.length) {
    return <p className="text-sm text-muted-foreground">لا توجد كلمات.</p>;
  }
  return (
    <ol className="divide-y rounded-xl border">
      {words.map((w, i) => (
        <li key={w.id}>
          <Link
            href={`/words/${w.id}`}
            className="flex items-center gap-4 px-4 py-3 hover:bg-accent/40 transition-colors"
          >
            <span className="text-xs text-muted-foreground tabular-nums w-6">
              {(i + 1).toLocaleString("ar-EG")}
            </span>
            <span className="font-quran text-2xl">{w.text}</span>
            {w.transliteration && (
              <span dir="ltr" className="text-xs text-muted-foreground italic hidden sm:inline">
                {w.transliteration}
              </span>
            )}
            <span className="ms-auto text-xs text-muted-foreground truncate max-w-[45%]">
              {w.translation}
            </span>
          </Link>
        </li>
      ))}
    </ol>
  );
}
