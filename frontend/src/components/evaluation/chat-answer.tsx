/** The answer of the agent in the chat. The AI model writes Markdown, and we give each part our own look:
 *  bold numbers, lists, tables, quoted rules, and texts that are ready to copy, such as an email.
 *  HTML and pictures in the answer are never shown, because the text can repeat words from an uploaded file. */
import { Check, Copy } from "lucide-react";
import { isValidElement, useState, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/** isNew: the answer has just arrived, so its parts appear one after the other. */
export const ChatAnswer = ({ text, isNew }: { text: string; isNew: boolean }) => (
  <div
    data-testid="chat-answer"
    className={cn("grid grid-cols-1 gap-3 text-sm leading-[1.65] break-words", isNew && "chat-reveal")}
  >
    <Markdown remarkPlugins={[remarkGfm]} components={PARTS} disallowedElements={["img"]} skipHtml>
      {text}
    </Markdown>
  </div>
);

/** Each part finds its own direction (dir="auto"), so Arabic and English can stand in one answer. */
const PARTS: Components = {
  p: ({ children }) => (
    <p dir="auto" className="text-pretty whitespace-pre-line">
      {children}
    </p>
  ),
  strong: ({ children }) => <strong className="font-semibold text-foreground">{children}</strong>,
  h1: ({ children }) => <Heading>{children}</Heading>,
  h2: ({ children }) => <Heading>{children}</Heading>,
  h3: ({ children }) => <Heading>{children}</Heading>,
  h4: ({ children }) => <Heading>{children}</Heading>,
  ul: ({ children }) => (
    <ul dir="auto" className="grid list-disc gap-1.5 ps-5 marker:text-brand">
      {children}
    </ul>
  ),
  ol: ({ children, start }) => (
    <ol
      dir="auto"
      start={start}
      className="grid list-decimal gap-1.5 ps-5 marker:text-xs marker:font-medium marker:text-brand marker:tabular-nums"
    >
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="ps-0.5 [&>ol]:mt-1.5 [&>p+p]:mt-1.5 [&>ul]:mt-1.5">{children}</li>,
  blockquote: ({ children }) => (
    <blockquote
      dir="auto"
      className="grid gap-2 rounded-e-lg border-s-2 border-brand bg-brand/6 px-3.5 py-2.5 text-muted-foreground"
    >
      {children}
    </blockquote>
  ),
  hr: () => <hr className="my-1" />,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer" className="font-medium text-brand underline underline-offset-4">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className="overflow-x-auto rounded-xl border" tabIndex={0}>
      <table dir="auto" className="w-full text-[0.8125rem] leading-5 tabular-nums">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-muted/70 text-xs text-muted-foreground">{children}</thead>,
  tr: ({ children }) => <tr className="border-b last:border-0 [thead_&]:border-b">{children}</tr>,
  th: ({ children, style }) => (
    <th style={style} className="px-3 py-2 text-start font-medium">
      {children}
    </th>
  ),
  td: ({ children, style }) => (
    <td style={style} className="px-3 py-2 text-start align-top first:font-medium">
      {children}
    </td>
  ),
  code: ({ children }) => (
    <code dir="auto" className="rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.8125em]">
      {children}
    </code>
  ),
  pre: ({ children }) => <ReadyText>{readText(children).trim()}</ReadyText>,
};

const Heading = ({ children }: { children: ReactNode }) => (
  <h4 dir="auto" className="mt-1 font-semibold tracking-[-0.01em] first:mt-0">
    {children}
  </h4>
);

/** A text that you can use as it is, such as an email to the agency. */
function ReadyText({ children }: { children: string }) {
  return (
    <figure className="overflow-hidden rounded-xl border shadow-xs">
      <figcaption className="flex items-center justify-between border-b bg-muted/70 py-1 ps-3.5 pe-1.5 text-xs text-muted-foreground">
        {t("Text to copy")}
        <CopyButton text={children} />
      </figcaption>
      <p
        dir="auto"
        className="max-h-96 overflow-y-auto px-3.5 py-3 text-[0.8125rem] leading-relaxed whitespace-pre-wrap"
      >
        {children}
      </p>
    </figure>
  );
}

export function CopyButton({ text }: { text: string }) {
  const [isCopied, setIsCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard.writeText(text);
    setIsCopied(true);
    setTimeout(() => setIsCopied(false), 1500);
  };
  return (
    <Button variant="ghost" size="xs" className="font-normal text-muted-foreground" onClick={copy}>
      {isCopied ? <Check className="text-success" aria-hidden /> : <Copy aria-hidden />}{" "}
      {isCopied ? t("Copied") : t("Copy")}
    </Button>
  );
}

/** The plain words inside a part of the answer. */
function readText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(readText).join("");
  return isValidElement<{ children?: ReactNode }>(node) ? readText(node.props.children) : "";
}
