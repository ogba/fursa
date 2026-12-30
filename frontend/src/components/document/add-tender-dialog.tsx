/** Add your own tender: drop a file, choose one, or download an example first. */
import { Download, FileUp } from "lucide-react";
import { useState } from "react";
import { ErrorMessage } from "@/components/shared/feedback";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";
import { api, useAction, useData } from "@/lib/api";
import { t } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type Props = { isOpen: boolean; setIsOpen: (isOpen: boolean) => void };

export function AddTenderDialog({ isOpen, setIsOpen }: Props) {
  const { data: exampleFiles } = useData<string[]>("/example-files");
  const [isDragging, setIsDragging] = useState(false);
  const { busy, error, run } = useAction();

  function upload(file: File | undefined) {
    if (!file) return;
    run(async () => {
      const form = new FormData();
      form.append("file", file);
      const { id } = await api("/tenders", "POST", form);
      location.hash = `#/tenders/${id}`;
    });
  }

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("Add a tender")}</DialogTitle>
          <DialogDescription>
            {t("Use a PDF or text file in English. The agent finds the requirements by itself.")}
          </DialogDescription>
        </DialogHeader>
        <label
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setIsDragging(false);
            upload(event.dataTransfer.files[0]);
          }}
          className={cn(
            "flex cursor-pointer flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-10 text-center transition-colors hover:bg-muted/50 has-focus-visible:border-ring has-focus-visible:ring-3 has-focus-visible:ring-ring/40",
            isDragging && "border-brand bg-brand/5",
          )}
        >
          {busy ? (
            <Spinner className="size-6 text-brand" />
          ) : (
            <FileUp className="size-6 text-muted-foreground" strokeWidth={1.5} aria-hidden />
          )}
          <span className="font-medium">
            {busy ? t("Reading the document…") : t("Drop a file here, or choose one")}
          </span>
          <input
            type="file"
            accept=".pdf,.txt,.md"
            className="sr-only"
            disabled={busy}
            onChange={(event) => {
              upload(event.target.files?.[0]);
              event.target.value = ""; // so the same file can be chosen again
            }}
          />
        </label>
        <ErrorMessage text={error} />
        {exampleFiles && exampleFiles.length > 0 && (
          <div>
            <p className="mb-1 text-sm text-muted-foreground">{t("No file at hand? Download a real tender first:")}</p>
            <ul data-testid="example-files">
              {exampleFiles.map((fileName) => (
                <li key={fileName}>
                  <Button variant="ghost" className="-mx-2.5 h-auto w-full justify-start py-1.5 font-normal" asChild>
                    <a href={`/api/example-files/${fileName}`} download>
                      <Download className="text-muted-foreground" aria-hidden />
                      <bdi className="truncate">{fileName.replace(/\.pdf$/, "").replaceAll("-", " ")}</bdi>
                    </a>
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
