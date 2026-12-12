/**
 * Helper to build a prefilled GitHub issue URL for reporting incorrect / incomplete meanings.
 * Uses the `issues/new?title=&body=&labels=` query params supported by GitHub.
 *
 * - Bilingual (Arabic + English) title/body as requested
 * - No meanings sent in body (only root + page URL + technical info)
 * - All values are URI-encoded via URLSearchParams
 */

const GITHUB_REPO = "AhmedSaadi0/quran-words";
const GITHUB_ISSUE_LABEL = "تقرير-معنى";
const GITHUB_NEW_ISSUE_BASE = `https://github.com/${GITHUB_REPO}/issues/new`;

export interface BuildIssueUrlOptions {
  /** Arabic root text, e.g. "شكو" */
  rootText: string;
  /** Optional numeric root id from DB */
  rootId?: number | null;
  /** Current page URL — pass `window.location.href` on client */
  pageUrl?: string | null;
}

export function buildGithubIssueUrl(opts: BuildIssueUrlOptions): string {
  const { rootText, rootId, pageUrl } = opts;

  // Bilingual title
  const title = `[تقرير معنى] الجذر: ${rootText} / [Meaning Report] Root: ${rootText}`;

  // Fallback URL when window is not available (SSR) — will be replaced on client with window.location.href
  const safePageUrl = pageUrl?.trim() || `/roots/${encodeURIComponent(rootText)}`;
  // For display inside body we keep it readable; URLSearchParams will encode it.

  const bodyLines: string[] = [
    `**الجذر / Root:** ${rootText}`,
    `**الرابط / URL:** ${safePageUrl}`,
    ``,
    `**نوع البلاغ / Report type:** معنى غير صحيح أو ناقص / Incorrect or incomplete meaning`,
    ``,
    `**التفاصيل / Details:**`,
    `[اكتب هنا وصف المشكلة والاقتراح / Describe the issue and your suggestion here]`,
    ``,
    `---`,
    `**بيانات تقنية / Technical info (لا تحذف — do not delete):**`,
    rootId != null ? `- root_id: ${rootId}` : null,
    `- root: ${rootText}`,
    `- page: ${safePageUrl}`,
  ].filter((l): l is string => l !== null);

  const body = bodyLines.join("\n");

  const params = new URLSearchParams({
    title,
    body,
    labels: GITHUB_ISSUE_LABEL,
  });

  return `${GITHUB_NEW_ISSUE_BASE}?${params.toString()}`;
}

export const GITHUB_ISSUES_URL = `https://github.com/${GITHUB_REPO}/issues`;
export const GITHUB_REPO_URL = `https://github.com/${GITHUB_REPO}`;
