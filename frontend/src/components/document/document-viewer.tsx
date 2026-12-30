/** Shows the tender's real file. PDF pages are drawn here, so it works the same in every browser and on a phone. */
import { ChevronDown, ChevronUp, Download, ExternalLink, Minus, Plus, type LucideIcon } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useCallback, useEffect, useRef, useState } from "react";
import { ErrorMessage } from "@/components/shared/feedback";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Tender } from "@/lib/api";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

pdfjs.GlobalWorkerOptions.workerSrc = worker;
type Pdf = pdfjs.PDFDocumentProxy;
type Size = { width: number; height: number };

/** One page. It is drawn when it comes near the screen. "mark" is a passage to highlight. */
function Page({
  pdf,
  number,
  size,
  scale,
  mark,
  words = true,
}: {
  pdf: Pdf;
  number: number;
  size: Size;
  scale: number;
  mark?: string;
  words?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);
  useEffect(() => {
    const watch = new IntersectionObserver(([entry]) => entry.isIntersecting && setNear(true), { rootMargin: "500px" });
    watch.observe(box.current!);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    if (!near) return;
    let stop = () => {};
    let gone = false;
    pdf
      .getPage(number)
      .then(async (page) => {
        if (gone) return;
        const sharp = Math.min(devicePixelRatio || 1, 2),
          view = page.getViewport({ scale });
        const canvas = document.createElement("canvas"),
          real = page.getViewport({ scale: scale * sharp });
        canvas.width = Math.floor(real.width);
        canvas.height = Math.floor(real.height);
        const drawing = page.render({ canvas, viewport: real });
        stop = () => drawing.cancel();
        await drawing.promise;
        if (gone) return;
        box.current!.replaceChildren(canvas);
        if (!words) return;
        const layer = document.createElement("div"); // real text on top, so people can select it and screen readers can read it
        layer.className = "textLayer";
        layer.style.setProperty("--total-scale-factor", String(scale));
        box.current!.append(layer);
        const text = new pdfjs.TextLayer({
          textContentSource: page.streamTextContent(),
          container: layer,
          viewport: view,
        });
        await text.render();
        if (mark) highlight(text.textDivs, mark);
      })
      .catch((e) => {
        if (e?.name !== "RenderingCancelledException") console.warn(e);
      });
    return () => {
      gone = true;
      stop();
    };
  }, [near, pdf, number, scale, mark, words]);
  return (
    <div
      ref={box}
      className="pdf-page relative bg-white shadow-sm ring-1 ring-black/8"
      style={{ inlineSize: size.width * scale, blockSize: size.height * scale }}
    />
  );
}

/** Mark one passage. We compare without spaces, because a PDF breaks lines anywhere. */
function highlight(parts: HTMLElement[], mark: string) {
  const squash = (text: string) => text.replace(/\s+/g, "").toLowerCase(),
    wanted = squash(mark);
  const start = parts
      .map((p) => squash(p.textContent ?? ""))
      .join("")
      .indexOf(wanted.slice(0, 40)),
    end = start + wanted.length;
  if (start < 0) return;
  let at = 0,
    first: HTMLElement | undefined;
  for (const part of parts) {
    const length = squash(part.textContent ?? "").length;
    if (length && at < end && at + length > start) {
      part.classList.add("marked");
      first ??= part;
    }
    at += length;
  }
  first?.scrollIntoView({ block: "center" });
}

export default function DocumentViewer({ tender, page = 1, mark }: { tender: Tender; page?: number; mark?: string }) {
  const { name, size, pdf: isPdf, pages } = tender.file,
    url = `/api/tenders/${tender.id}/file`;
  const [pdf, setPdf] = useState<Pdf | null>(null);
  const [sheet, setSheet] = useState<Size>({ width: 595, height: 842 });
  const [error, setError] = useState("");
  const [zoom, setZoom] = useState(1); // 1 = as wide as the space allows
  const [room, setRoom] = useState(0);
  const [now, setNow] = useState(page);
  const desk = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isPdf) return;
    const task = pdfjs.getDocument({ url });
    task.promise
      .then(async (doc) => {
        const v = (await doc.getPage(1)).getViewport({ scale: 1 });
        setSheet({ width: v.width, height: v.height });
        setPdf(doc);
      })
      .catch(() => setError(t("The file can't be shown here. You can still download it.")));
    return () => {
      task.destroy();
    };
  }, [url, isPdf]);
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setRoom(entry.contentRect.width));
    watch.observe(desk.current!);
    return () => watch.disconnect();
  }, []);

  const fit = Math.min(Math.max(room, 200) / sheet.width, 1.35),
    scale = fit * zoom;
  const go = useCallback((n: number, smooth = true) => {
    const target = desk.current?.querySelector<HTMLElement>(`[data-page="${n}"]`);
    if (target) desk.current!.scrollTo({ top: target.offsetTop - 16, behavior: smooth ? "smooth" : "instant" });
  }, []);
  const ready = Boolean(pdf && room);
  useEffect(() => {
    if (ready && page > 1) go(page, false);
  }, [ready, page, go]);
  const follow = () => {
    // the page in the middle of the space is the current one
    const middle = desk.current!.scrollTop + desk.current!.clientHeight / 2;
    const all = [...desk.current!.querySelectorAll<HTMLElement>("[data-page]")];
    setNow(Number(all.findLast((p) => p.offsetTop <= middle)?.dataset.page ?? 1));
  };

  return (
    <section
      data-testid="document-viewer"
      className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border bg-background"
      aria-label={t("The tender document")}
    >
      <header className="flex h-12 shrink-0 items-center gap-1 border-b ps-4 pe-2">
        <p className="min-w-0 flex-1 truncate text-sm font-medium">
          <bdi>{name}</bdi>
          <span className="ms-2 font-normal text-muted-foreground max-sm:hidden">
            {Math.max(1, Math.round(size / 1024))} KB
          </span>
        </p>
        {isPdf && (
          <>
            <ToolButton name={t("Previous page")} Icon={ChevronUp} onClick={() => go(now - 1)} disabled={now <= 1} />
            <span data-testid="page-count" className="text-xs text-muted-foreground tabular-nums" dir="ltr">
              {now} / {pages}
            </span>
            <ToolButton name={t("Next page")} Icon={ChevronDown} onClick={() => go(now + 1)} disabled={now >= pages} />
            <span className="mx-1 h-4 w-px bg-border max-sm:hidden" />
            <span className="flex items-center gap-1 max-sm:hidden">
              <ToolButton name={t("Smaller")} Icon={Minus} onClick={() => setZoom(zoom / 1.2)} disabled={zoom < 0.6} />
              <span data-testid="zoom" className="w-9 text-center text-xs text-muted-foreground tabular-nums" dir="ltr">
                {Math.round(scale * 100)}%
              </span>
              <ToolButton name={t("Bigger")} Icon={Plus} onClick={() => setZoom(zoom * 1.2)} disabled={zoom > 2} />
            </span>
            <span className="mx-1 h-4 w-px bg-border" />
          </>
        )}
        <ToolLink name={t("Open in a new tab")} Icon={ExternalLink} href={url} target="_blank" rel="noreferrer" />
        <ToolLink name={t("Download the file")} Icon={Download} href={`${url}?download=true`} download />
      </header>
      <div className="flex min-h-0 flex-1">
        {pdf && pages > 1 && (
          <nav
            className="hidden w-28 shrink-0 flex-col items-center gap-3 overflow-y-auto border-e py-4 xl:flex"
            aria-label={t("Pages")}
          >
            {Array.from({ length: pages }, (_, i) => (
              <button
                key={i}
                aria-current={now === i + 1 ? "page" : undefined}
                aria-label={t("Page {n}", { n: i + 1 })}
                onClick={() => go(i + 1)}
                className={cn(
                  "grid shrink-0 justify-items-center gap-1.5 rounded-md p-1.5 text-xs text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  now === i + 1 && "bg-accent text-foreground",
                )}
              >
                <Page pdf={pdf} number={i + 1} size={sheet} scale={66 / sheet.width} words={false} />
                {i + 1}
              </button>
            ))}
          </nav>
        )}
        <div
          className="relative min-w-0 flex-1 overflow-auto bg-muted/60 p-3 outline-none focus-visible:inset-ring-2 focus-visible:inset-ring-ring sm:p-5"
          ref={desk}
          tabIndex={0}
          onScroll={follow}
          dir="ltr"
        >
          <ErrorMessage text={error} />
          {isPdf && !pdf && !error && <Spinner className="mx-auto mt-16 size-5 text-muted-foreground" />}
          {!isPdf && (
            <pre
              className="mx-auto max-w-2xl bg-white p-8 font-sans text-sm leading-relaxed whitespace-pre-wrap text-neutral-900 shadow-sm ring-1 ring-black/8 sm:p-12"
              lang="en"
            >
              {tender.document}
            </pre>
          )}
          {pdf &&
            room > 0 &&
            Array.from({ length: pages }, (_, i) => (
              <div key={i} data-page={i + 1} className="mx-auto mb-4 w-max last:mb-0">
                <Page pdf={pdf} number={i + 1} size={sheet} scale={scale} mark={page === i + 1 ? mark : undefined} />
              </div>
            ))}
        </div>
      </div>
    </section>
  );
}

type ToolButtonProps = { name: string; Icon: LucideIcon; onClick: () => void; disabled: boolean };

const ToolButton = ({ name, Icon, onClick, disabled }: ToolButtonProps) => (
  <Tooltip>
    <TooltipTrigger asChild>
      <Button variant="ghost" size="icon-sm" aria-label={name} onClick={onClick} disabled={disabled}>
        <Icon aria-hidden />
      </Button>
    </TooltipTrigger>
    <TooltipContent>{name}</TooltipContent>
  </Tooltip>
);

const ToolLink = ({ name, Icon, ...link }: { name: string; Icon: LucideIcon } & React.ComponentProps<"a">) => (
  <Tooltip>
    <TooltipTrigger asChild>
      <Button variant="ghost" size="icon-sm" aria-label={name} asChild>
        <a {...link}>
          <Icon aria-hidden />
        </a>
      </Button>
    </TooltipTrigger>
    <TooltipContent>{name}</TooltipContent>
  </Tooltip>
);
