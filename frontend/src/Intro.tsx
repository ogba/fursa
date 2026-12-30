import { Calculator, ClipboardCheck, FileSearch, Scale, UserCheck } from "lucide-react";
import { t } from "./i18n";
import { Dialog } from "./ui";

/** The five steps. The overview, the help page and the welcome message all show them. */
export function FiveSteps() {
  const steps = [
    [FileSearch, t("Choose a tender"), t("Fursa shows real government tenders that match our work.")],
    [ClipboardCheck, t("Compare with our company"), t("It checks our certificates, team and past projects.")],
    [Scale, t("Check the law"), t("It finds the articles that apply, with the exact words.")],
    [Calculator, t("Check the profit"), t("It adds up the costs and compares the margin with our policy.")],
    [UserCheck, t("A manager decides"), t("You get a clear recommendation. A person always decides.")],
  ] as const;
  return <ol className="five">{steps.map(([Icon, name, text]) => <li key={name}><span className="round"><Icon size={20} aria-hidden /></span><div><b>{name}</b><p>{text}</p></div></li>)}</ol>;
}

export default function Intro({ close }: { close: () => void }) {
  return <Dialog title={t("Welcome to Fursa")} close={close}>
    <h2>{t("Welcome to Fursa")}</h2>
    <p>{t("Fursa helps you find the right government tenders and decide whether to bid.")}</p>
    <FiveSteps />
    <div className="buttons">
      <a className="button main" href="#/demo" onClick={close}>{t("Show me an example")}</a>
      <button onClick={close}>{t("Skip and start")}</button>
    </div>
    <p className="quiet">{t("You can open this again from “How it works”.")}</p>
  </Dialog>;
}
