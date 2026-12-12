/**
 * مصيّر Markdown كامل (CommonMark + GFM) لأقسام `root_ai_summary` النشطة.
 * مبني على react-markdown (نسخة متزامنة بلا hooks ⇒ يعمل في Server Components بلا JS للعميل)
 * + remark-gfm (جداول، شطب، روابط تلقائية، قوائم مهام).
 *
 * كل بلوك تحصل على هوامش رأسية صريحة لأن التخطيط العربي يحتاج إيقاعاً واضحاً بين الفقرات.
 */
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

const components: Components = {
  p: ({ children }) => <p className="mb-3 last:mb-0 leading-[inherit]">{children}</p>,

  ul: ({ children }) => (
    <ul className="mb-4 last:mb-0 list-disc ps-5 space-y-2 leading-[inherit] marker:text-muted-foreground/60">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="mb-4 last:mb-0 list-decimal ps-5 space-y-2 leading-[inherit] marker:text-muted-foreground/60">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="leading-[inherit] [&>p]:mb-2 [&>p:last-child]:mb-0 [&>ul]:mt-2 [&>ol]:mt-2">
      {children}
    </li>
  ),

  h1: ({ children }) => (
    <h1 className="mt-6 mb-3 first:mt-0 text-xl font-bold leading-[inherit]">{children}</h1>
  ),
  h2: ({ children }) => (
    <h2 className="mt-6 mb-3 first:mt-0 text-lg font-bold leading-[inherit]">{children}</h2>
  ),
  h3: ({ children }) => (
    <h3 className="mt-5 mb-2 first:mt-0 text-base font-semibold leading-[inherit]">{children}</h3>
  ),
  h4: ({ children }) => (
    <h4 className="mt-4 mb-2 first:mt-0 text-sm font-semibold leading-[inherit]">{children}</h4>
  ),
  h5: ({ children }) => (
    <h5 className="mt-4 mb-2 first:mt-0 text-sm font-semibold leading-[inherit]">{children}</h5>
  ),
  h6: ({ children }) => (
    <h6 className="mt-4 mb-2 first:mt-0 text-sm font-semibold leading-[inherit]">{children}</h6>
  ),

  blockquote: ({ children }) => (
    <blockquote className="mb-4 last:mb-0 border-s-2 border-border ps-4 text-muted-foreground">
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-6 border-t border-border" />,

  pre: ({ children }) => (
    <pre className="mb-4 last:mb-0 overflow-x-auto rounded-lg bg-muted p-3 text-sm leading-6">
      {children}
    </pre>
  ),
  code: ({ className, children, ...props }) => {
    const isBlock = Boolean(className && /language-(\w+)/.test(className));
    if (isBlock) {
      return (
        <code className={`${className} font-mono`} {...props}>
          {children}
        </code>
      );
    }
    return (
      <code
        className="rounded bg-muted px-1.5 py-0.5 font-mono text-[0.85em] text-foreground/90"
        {...props}
      >
        {children}
      </code>
    );
  },

  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="underline underline-offset-2 hover:text-foreground"
    >
      {children}
    </a>
  ),

  table: ({ children }) => (
    <div className="mb-4 last:mb-0 overflow-x-auto">
      <table className="w-full border-collapse text-sm">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="border-b bg-muted/40">{children}</thead>,
  tbody: ({ children }) => <tbody>{children}</tbody>,
  tr: ({ children }) => <tr className="border-b last:border-0">{children}</tr>,
  th: ({ children }) => <th className="px-3 py-2 text-start font-semibold">{children}</th>,
  td: ({ children }) => <td className="px-3 py-2 align-top">{children}</td>,

  strong: ({ children }) => (
    <strong className="font-semibold text-foreground">{children}</strong>
  ),
  em: ({ children }) => <em className="italic">{children}</em>,
  del: ({ children }) => <del className="line-through opacity-80">{children}</del>,
  input: (props) => (
    <input
      {...props}
      disabled
      readOnly
      className="size-3.5 accent-foreground align-middle ms-1"
    />
  ),
};

export function Markdown({
  text,
  className,
}: {
  text?: string | null;
  className?: string;
}) {
  if (!text?.trim()) return null;
  return (
    <div className={className}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {text}
      </ReactMarkdown>
    </div>
  );
}

/** النص بصيغة Markdown مدموجة (للتحليل لا للعرض) */
export { stripMarkdown, firstBulletText, firstParagraphText } from "./markdown-text";
