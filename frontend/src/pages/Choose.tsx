/** Page 1: choose a tender from the list, or bring your own file. */
import { ChevronRight, FileText, Upload } from "lucide-react";
import { useState } from "react";
import { api, useAction, useData, type Tender } from "../lib/api";
import { both, day, sar, t } from "../lib/i18n";
import { Left, Loading, Logo, Problem, Steps, Title, Verdict } from "../parts/ui";

export default function Choose() {
  const { data, error } = useData<Tender[]>("/tenders");
  const { data: examples } = useData<string[]>("/example-files");
  const [over, setOver] = useState(false);
  const upload = useAction();
  const send = (file?: File) =>
    file &&
    upload.run(async () => {
      const form = new FormData();
      form.append("file", file);
      location.hash = `#/tenders/${(await api("/tenders", "POST", form)).id}`;
    });

  return (
    <>
      <div className="band">
        <Steps now={1} />
        <Title
          note={t(
            "Choose a tender. The agent reads the document, checks our company, and gives you a clear answer. You see every step.",
          )}
        >
          {t("Which tender should we bid for?")}
        </Title>
      </div>
      <Problem text={error} />
      {!data && !error && <Loading />}
      {data && (
        <div className="tenders">
          <div className="heads" aria-hidden>
            <span>{t("Tender")}</span>
            <span>{t("Value")}</span>
            <span>{t("Closes")}</span>
            <span>{t("Last result")}</span>
          </div>
          <ul>
            {data
              .filter((x) => !x.practice)
              .map((x) => (
                <Row key={x.id} of={x} />
              ))}
          </ul>
          <div
            className={`drop ${over ? "over" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(true);
            }}
            onDragLeave={() => setOver(false)}
            onDrop={(e) => {
              e.preventDefault();
              setOver(false);
              send(e.dataTransfer.files[0]);
            }}
          >
            <Upload size={24} aria-hidden />
            <div>
              <b>{t("Use your own file")}</b>
              <p>{t("PDF or text, in English. Drop it here, or choose it.")}</p>
            </div>
            <label className="button">
              {upload.busy ? t("Reading…") : t("Choose a file")}
              <input
                className="sr"
                type="file"
                accept=".pdf,.txt,.md"
                disabled={upload.busy}
                onChange={(e) => {
                  send(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </label>
            {examples && examples.length > 0 && (
              <div className="tries">
                <span>{t("Nothing at hand? Download a real tender, then choose it here:")}</span>
                {examples.map((name) => (
                  <a key={name} href={`/api/example-files/${name}`} download>
                    <FileText size={16} aria-hidden /> <bdi>{name.replace(/\.pdf$/, "").replaceAll("-", " ")}</bdi>
                  </a>
                ))}
              </div>
            )}
          </div>
          <Problem text={upload.error} />
          <details className="practice">
            <summary>
              <ChevronRight size={18} aria-hidden className="turn" /> {t("Practice tenders")}{" "}
              <small>{t("Invented examples, one for each kind of answer")}</small>
            </summary>
            <ul>
              {data
                .filter((x) => x.practice)
                .map((x) => (
                  <Row key={x.id} of={x} />
                ))}
            </ul>
          </details>
        </div>
      )}
    </>
  );
}

function Row({ of: x }: { of: Tender }) {
  const last = x.runs.find((r) => r.decision);
  return (
    <li>
      <a className="pick" href={`#/tenders/${x.id}`}>
        <Logo of={x} />
        <span className="name">
          <b>{both(x, "title")}</b>
          <span>
            {both(x, "agency")}
            {x.reference && (
              <>
                {" "}
                · <bdi>{x.reference}</bdi>
              </>
            )}
          </span>
        </span>
        <span data-label={t("Value")}>
          {x.value ? <b>{sar(x.value)}</b> : <span className="quiet">{t("We name the price")}</span>}
        </span>
        <span data-label={t("Closes")}>
          {x.closing ? (
            <>
              <b>{day(x.closing)}</b>
              <Left until={x.closing} />
            </>
          ) : (
            <span className="quiet">{t("Not written")}</span>
          )}
        </span>
        <span data-label={t("Last result")}>
          {last?.decision ? <Verdict is={last.decision} /> : <span className="quiet">{t("Not checked yet")}</span>}
        </span>
        <ChevronRight size={20} aria-hidden className="turn go" />
      </a>
    </li>
  );
}
