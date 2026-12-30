/** Shows the tender's real file. PDF pages are drawn here, so it works the same in every browser and on a phone. */
import { ChevronDown, ChevronUp, Download, ExternalLink, FileText, Minus, Plus } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useCallback, useEffect, useRef, useState } from "react";
import type { Tender } from "../lib/api";
import { t } from "../lib/i18n";
import { Loading, Problem } from "./ui";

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
  return <div ref={box} className="page" style={{ inlineSize: size.width * scale, blockSize: size.height * scale }} />;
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

export default function Viewer({ tender, page = 1, mark }: { tender: Tender; page?: number; mark?: string }) {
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
  const tool = (text: string, Icon: typeof Plus, press: () => void, off = false) => (
    <button className="tool" aria-label={text} title={text} disabled={off} onClick={press}>
      <Icon size={18} aria-hidden />
    </button>
  );

  return (
    <section className="viewer" aria-label={t("The tender document")}>
      <header>
        <FileText size={20} aria-hidden />
        <div className="filename">
          <b>
            <bdi>{name}</bdi>
          </b>
          <small>
            {isPdf ? `PDF · ${t("Pages: {n}", { n: pages })} · ` : ""}
            {Math.max(1, Math.round(size / 1024))} KB
          </small>
        </div>
        {isPdf && (
          <>
            <span className="group">
              {tool(t("Previous page"), ChevronUp, () => go(now - 1), now <= 1)}
              <span className="count" dir="ltr">
                {now} / {pages}
              </span>
              {tool(t("Next page"), ChevronDown, () => go(now + 1), now >= pages)}
            </span>
            <span className="group">
              {tool(t("Smaller"), Minus, () => setZoom(zoom / 1.2), zoom < 0.6)}
              <span className="count" dir="ltr">
                {Math.round(scale * 100)}%
              </span>
              {tool(t("Bigger"), Plus, () => setZoom(zoom * 1.2), zoom > 2)}
            </span>
          </>
        )}
        <span className="group end">
          <a
            className="tool"
            href={url}
            target="_blank"
            rel="noreferrer"
            aria-label={t("Open in a new tab")}
            title={t("Open in a new tab")}
          >
            <ExternalLink size={18} aria-hidden />
          </a>
          <a
            className="tool"
            href={`${url}?download=true`}
            download
            aria-label={t("Download the file")}
            title={t("Download the file")}
          >
            <Download size={18} aria-hidden />
          </a>
        </span>
      </header>
      <div className="body">
        {pdf && pages > 1 && (
          <nav className="rail" aria-label={t("Pages")}>
            {Array.from({ length: pages }, (_, i) => (
              <button
                key={i}
                aria-current={now === i + 1 ? "page" : undefined}
                aria-label={t("Page {n}", { n: i + 1 })}
                onClick={() => go(i + 1)}
              >
                <Page pdf={pdf} number={i + 1} size={sheet} scale={78 / sheet.width} words={false} />
                <span>{i + 1}</span>
              </button>
            ))}
          </nav>
        )}
        <div className="desk" ref={desk} tabIndex={0} onScroll={follow} dir="ltr">
          {error && <Problem text={error} />}
          {isPdf && !pdf && !error && <Loading />}
          {!isPdf && (
            <pre className="page plainpage" lang="en">
              {tender.document}
            </pre>
          )}
          {pdf &&
            room > 0 &&
            Array.from({ length: pages }, (_, i) => (
              <div key={i} data-page={i + 1} className="sheet">
                <Page pdf={pdf} number={i + 1} size={sheet} scale={scale} mark={page === i + 1 ? mark : undefined} />
              </div>
            ))}
        </div>
      </div>
    </section>
  );
}
