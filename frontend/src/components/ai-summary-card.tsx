import type { AiSummary } from "@/lib/api";
import { Markdown } from "@/lib/markdown";
import { Badge } from "@/components/ui/badge";
import { ChevronDown } from "lucide-react";
import { formatAiDate } from "@/lib/utils";

/** شرائح المراجع (المعاجم/النفائس) المستندة إليها القسم/الملخص */
/** سطر بيانات التوليد: مولّد بالذكاء الاصطناعي · النموذج · التاريخ */
export function AiMetaLine({
  model,
  generatedAt,
  className = "",
}: {
  model?: string | null;
  generatedAt?: string | null;
  className?: string;
}) {
  const date = formatAiDate(generatedAt);
  if (!model && !date) return null;
  return (
    <p className={`text-[11px] text-muted-foreground/70 flex flex-wrap items-center gap-x-2 gap-y-1 ${className}`}>
      <span>مولّد بالذكاء الاصطناعي</span>
      {model && (
        <>
          <span>·</span>
          <span>{model}</span>
        </>
      )}
      {date && (
        <>
          <span>·</span>
          <span className="tabular-nums">{date}</span>
        </>
      )}
    </p>
  );
}

export function RefsChips({
  refs,
  className = "",
}: {
  refs?: string[] | null;
  className?: string;
}) {
  if (!refs?.length) return null;
  return (
    <div className={`flex flex-wrap gap-1.5 ${className}`}>
      {refs.map((r, i) => (
        <Badge
          key={`${i}-${r}`}
          variant="outline"
          className="text-[10px] px-1.5 py-0 font-normal text-muted-foreground/80"
        >
          {r}
        </Badge>
      ))}
    </div>
  );
}

const SECTIONS: { key: keyof AiSummary; refsKey: keyof AiSummary; title: string }[] = [
  { key: "hissi", refsKey: "hissi_refs", title: "المعنى" },
  { key: "tatawwur", refsKey: "tatawwur_refs", title: "التطور القرآني" },
  { key: "furuq", refsKey: "furuq_refs", title: "الفروق الدقيقة" },
];

/** القسم الواحد من التفصيل الدلالي: عنوان + محتوى Markdown + مراجعه */
export function AiSummarySection({
  title,
  content,
  refs,
}: {
  title: string;
  content?: string | null;
  refs?: string[] | null;
}) {
  if (!content?.trim()) return null;
  return (
    <details open className="group rounded-xl border bg-muted/30 px-6 py-5">
      <summary className="flex cursor-pointer items-center gap-2 list-none [&::-webkit-details-marker]:hidden">
        <span aria-hidden className="h-4 w-1 shrink-0 rounded-full bg-foreground/30" />
        <h3 className="text-sm font-semibold text-foreground/90">{title}</h3>
        <ChevronDown
          aria-hidden
          className="ms-auto h-4 w-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
        />
      </summary>
      <div className="mt-3 space-y-3">
        <div className="text-foreground/90 font-quran text-base leading-8">
          <Markdown text={content} />
        </div>
        <RefsChips refs={refs} />
      </div>
    </details>
  );
}

/** التفصيل الدلالي: الأقسام الثلاثة مرصوصة عمودياً */
export function AiSummaryDetail({ summary }: { summary: AiSummary }) {
  const sections = SECTIONS.map(({ key, refsKey, title }) => (
    <AiSummarySection
      key={key}
      title={title}
      content={summary[key] as string | null}
      refs={summary[refsKey] as string[] | null}
    />
  )).filter(Boolean);

  if (!sections.length) {
    return (
      <p className="text-sm text-muted-foreground/70 italic leading-relaxed">
        الأقسام الدلالية لهذا الجذر غير متوفرة حالياً — قاعدة البيانات قيد التحديث وستُضاف قريباً.
      </p>
    );
  }

  return <div className="space-y-4">{sections}</div>;
}
