/** The viewer loads only when someone opens a document, so the other pages stay fast. */
import { X } from "lucide-react";
import { lazy, Suspense, useEffect, useRef } from "react";
import type { Tender } from "../lib/api";
import { t } from "../lib/i18n";
import { Loading } from "./ui";

const Viewer = lazy(() => import("./Viewer"));
export const Paper = (props: { tender: Tender; page?: number; mark?: string }) => (
  <Suspense
    fallback={
      <div className="viewer">
        <Loading />
      </div>
    }
  >
    <Viewer {...props} />
  </Suspense>
);

/** The document in a panel at the side, open at the right page. */
export function PaperPanel({ close, ...props }: { tender: Tender; page?: number; mark?: string; close: () => void }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    box.current?.showModal();
  }, []);
  return (
    <dialog
      ref={box}
      className="panel"
      onClose={close}
      onClick={(e) => e.target === box.current && box.current.close()}
      aria-label={t("The tender document")}
    >
      <button className="tool shut" aria-label={t("Close")} onClick={() => box.current?.close()}>
        <X size={20} aria-hidden />
      </button>
      <Paper {...props} />
    </dialog>
  );
}
