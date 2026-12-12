/**
 * أدوات نصية للمحتوى Markdown — بدون React ولا اعتماديات، آمنة للاستيراد من
 * Client Components (لا تسحب حزمة react-markdown إلى حزمة المتصفح).
 */

/** نص مدمج جاهز للعرض: يزيل ** و` وعلامات القوائم ويدمج الأسطر */
export function stripMarkdown(text?: string | null): string {
  if (!text) return "";
  return text
    .replace(/\r\n/g, "\n")
    .replace(/^\s*-\s+/gm, "")
    .replace(/\*\*/g, "")
    .replace(/`/g, "")
    .replace(/\n+/g, " ")
    .trim();
}

/** أول عنصر نقطي (غالباً "الأصل المادي العام") — نص مدمج جاهز للعرض */
export function firstBulletText(text?: string | null): string {
  if (!text) return "";
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const target = lines.find((l) => /^\s*-\s+/.test(l)) ?? lines[0] ?? "";
  return stripMarkdown(target);
}

/** أول فقرة (بدون قوائم) — بديل للمعاينات الطويلة */
export function firstParagraphText(text?: string | null): string {
  if (!text) return "";
  const lines = text.replace(/\r\n/g, "\n").split("\n");
  const buf: string[] = [];
  for (const line of lines) {
    if (!line.trim()) {
      if (buf.length) break;
      continue;
    }
    if (/^\s*-\s+/.test(line)) break;
    buf.push(line.trim());
  }
  return stripMarkdown(buf.join(" "));
}
