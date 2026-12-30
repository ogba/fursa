import { Upload } from "lucide-react";
import { api, useAction } from "../api";
import { t, tx } from "../i18n";
import { Own, Problem, Source } from "../ui";
import type { View } from "./Workspace";

/** The tender's own papers, in their own words. An evaluation keeps the papers it was based on. */
export default function Documents({ tender, run, app, setTender }: View & { setTender: (x: any) => void }) {
  const upload = useAction();
  const papers = run ? run.documents : tender.documents;
  function send(file?: File) {
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    upload.run(async () => setTender(await api(`/tenders/${tender.ref}/documents`, "POST", form)));
  }
  return <section className="card"><h2>{t("Tender documents")}</h2>
    {!papers.length && <p className="quiet">{t("No requirements document yet.")}</p>}
    {papers.map((d: any, i: number) => <details key={i} className="paper"><summary><Own>{tx(d.title)}</Own> <Source of={d.source} /></summary><pre dir="auto">{d.text}</pre></details>)}
    {app.role === "analyst" && <label className="upload button"><Upload size={18} aria-hidden /><span><b>{t("Add a document")}</b>{t("PDF or text, up to 5 MB. Each line becomes one requirement.")}</span>
      <span className="pick">{t("Choose a file")}</span>
      <input className="sr" type="file" accept=".pdf,.txt,.md" disabled={upload.busy} onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }} /></label>}
    {run && tender.documents.length > run.documents.filter((d: any) => d.source !== "what-if").length && <p className="notice info">{t("There is a newer document. Run a new analysis to use it.")}</p>}
    <Problem text={upload.error} />
  </section>;
}
