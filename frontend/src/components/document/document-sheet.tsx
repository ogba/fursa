/** The document in a panel at the side, open at the right page.
 *  The viewer loads only when someone opens a document, so the other pages stay fast. */
import { lazy, Suspense } from "react";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import type { Tender } from "@/lib/api";
import { both, getLang, t } from "@/lib/i18n";

const LazyViewer = lazy(() => import("./document-viewer"));

export type DocumentPlace = { page?: number; mark?: string };

export const TenderDocument = (props: { tender: Tender } & DocumentPlace) => (
  <Suspense fallback={<Skeleton className="h-full rounded-xl" />}>
    <LazyViewer {...props} />
  </Suspense>
);

type SheetProps = { tender: Tender; place: DocumentPlace | null; close: () => void };

export const DocumentSheet = ({ tender, place, close }: SheetProps) => (
  <Sheet open={place !== null} onOpenChange={(isOpen) => !isOpen && close()}>
    <SheetContent
      side={getLang() === "ar" ? "left" : "right"}
      className="w-full gap-0 data-[side=left]:w-full data-[side=right]:w-full data-[side=left]:sm:max-w-3xl data-[side=right]:sm:max-w-3xl"
    >
      <SheetHeader className="pe-12">
        <SheetTitle>{t("The tender document")}</SheetTitle>
        <SheetDescription>{both(tender, "title")}</SheetDescription>
      </SheetHeader>
      <div className="min-h-0 flex-1 px-4 pb-4">{place && <TenderDocument tender={tender} {...place} />}</div>
    </SheetContent>
  </Sheet>
);
