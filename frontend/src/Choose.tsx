/** Page 1: choose a tender from the list, or bring your own file. */
import { ChevronRight, Upload } from "lucide-react";
import { api, useAction, useData, type Tender } from "./api";
import { both, day, sar, t } from "./i18n";
import { Loading, Problem, Steps, Title, Verdict } from "./ui";

export default function Choose() {
  const { data, error } = useData<Tender[]>("/tenders");
  const upload = useAction();
  const send = (file?: File) => file && upload.run(async () => {
    const form = new FormData();
    form.append("file", file);
    location.hash = `#/tenders/${(await api("/tenders", "POST", form)).id}`;
  });

  return <>
    <Steps now={1} />
    <Title note={t("Choose one. The AI agent reads it, checks our company, and tells you if we should bid. You see every step.")}>{t("Which tender should the agent check?")}</Title>
    <Problem text={error} />
    {!data && !error && <Loading />}
    <ul className="cards">{data?.map((x) => { const last = x.runs.find((r) => r.decision); return <li key={x.id}>
      <a className="card pick" href={`#/tenders/${x.id}`}>
        <small>{both(x, "agency")}</small>
        <h2>{both(x, "title")}</h2>
        <p>{both(x, "short")}</p>
        <dl><div><dt>{t("Value")}</dt><dd>{x.value ? sar(x.value) : t("Not written")}</dd></div><div><dt>{t("Closes")}</dt><dd>{x.closing ? day(x.closing) : t("Not written")}</dd></div></dl>
        <span className="foot">{last?.decision ? <span>{t("Last result:")} <Verdict is={last.decision} /></span> : <span className="quiet">{t("Not checked yet")}</span>}<ChevronRight size={18} aria-hidden className="turn" /></span>
      </a></li>; })}
      {data && <li><div className="card own">
        <Upload size={26} aria-hidden /><h2>{t("Use your own file")}</h2>
        <p>{t("A text or PDF file, in English. The agent reads it the same way.")}</p>
        <label className="button">{upload.busy ? t("Reading…") : t("Choose a file")}<input className="sr" type="file" accept=".txt,.md,.pdf" disabled={upload.busy} onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }} /></label>
        <a href="/api/example-file" download>{t("Download an example file to try")}</a>
        <Problem text={upload.error} />
      </div></li>}
    </ul>
  </>;
}
