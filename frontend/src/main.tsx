import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import { BookOpen, Building2, ClipboardList, FileText, House, Languages, Menu, PlayCircle, Search, Settings2, Stamp, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { getRole, useData, type Role } from "./api";
import { getLang, setLang, t, type Lang } from "./i18n";
import Intro from "./Intro";
import Company from "./pages/Company";
import Demo from "./pages/Demo";
import Evaluations from "./pages/Evaluations";
import Explore from "./pages/Explore";
import Help from "./pages/Help";
import Monitoring from "./pages/Monitoring";
import Overview from "./pages/Overview";
import Pending from "./pages/Pending";
import Replay from "./pages/Replay";
import Report, { Reports } from "./pages/Report";
import Settings from "./pages/Settings";
import Workspace, { OldLink } from "./tender/Workspace";
import { NotFound } from "./ui";
import "./style.css";

/** What every page may need to know. */
export type App = { role: Role; setRole: (r: Role) => void; lang: Lang; setLang: (l: Lang) => void; live: boolean; model: string; goodFit: number; showIntro: () => void };

function Root() {
  const [hash, setHash] = useState(location.hash);
  const [visit, setVisit] = useState(0);  // the same menu link twice starts that page again
  const [role, setRole] = useState<Role>(getRole());
  const [lang, changeLang] = useState<Lang>(getLang());
  const [intro, setIntro] = useState(!localStorage.getItem("intro"));
  const [menu, setMenu] = useState(false);
  const { data: settings } = useData("/settings");
  const { data: pending, reload } = useData<any[]>("/assessments?status=pending");
  const main = useRef<HTMLElement>(null), menuButton = useRef<HTMLButtonElement>(null);

  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const [page = "", id = "", tab = ""] = path.split("/");

  useEffect(() => {
    const move = () => { setHash(location.hash); setVisit((n) => n + 1); setMenu(false); };
    addEventListener("hashchange", move);
    return () => removeEventListener("hashchange", move);
  }, []);
  useEffect(() => {
    if (!menu) return;
    const leave = (e: KeyboardEvent) => { if (e.key === "Escape") { setMenu(false); menuButton.current?.focus(); } };
    addEventListener("keydown", leave);
    return () => removeEventListener("keydown", leave);
  }, [menu]);
  const opened = useRef(false);
  useEffect(() => {  // a new page starts at the top, and screen readers hear it
    reload();
    if (opened.current) { scrollTo(0, 0); main.current?.focus({ preventScroll: true }); }
    opened.current = true;
  }, [page, id, reload]);

  const app: App = {
    role, lang, live: Boolean(settings?.live_ready), model: settings?.model ?? "", goodFit: settings?.good_fit ?? 0.5, showIntro: () => setIntro(true),
    setRole: (next) => { localStorage.setItem("role", next); setRole(next); },
    setLang: (next) => { setLang(next); changeLang(next); },
  };

  const pages: Record<string, () => ReactNode> = {
    "": () => <Overview app={app} />,
    tenders: () => id ? <Workspace key={id} id={id} tab={tab} query={query} app={app} changed={reload} /> : <Explore key={visit} start={query} app={app} />,
    evaluations: () => <Evaluations key={query} />,
    pending: () => <Pending app={app} />,
    reports: () => id ? <Report key={id} id={id} app={app} /> : <Reports />,
    company: () => <Company app={app} />,
    demo: () => <Demo app={app} />,
    replay: () => <Replay key={id} id={id} app={app} />,
    monitoring: () => <Monitoring app={app} />,
    help: () => <Help app={app} />,
    settings: () => <Settings app={app} />,
    assessments: () => <OldLink key={id} id={id} />,
  };
  const here = { replay: "demo", assessments: "evaluations", monitoring: "settings" }[page] ?? page;
  const link = (key: string, name: string, Icon: LucideIcon, count = 0) =>
    <a key={key} href={`#/${key}`} onClick={() => setMenu(false)} aria-current={here === key ? "page" : undefined}><Icon size={18} aria-hidden /><span>{name}</span>{count > 0 && <b className="count">{count}</b>}</a>;

  return <>
    <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}>{t("Skip to the content")}</a>
    <header className="bar">
      <button ref={menuButton} className="icon menubutton" aria-label={t("Menu")} aria-expanded={menu} aria-controls="menu" onClick={() => setMenu(!menu)}><Menu size={20} aria-hidden /></button>
      <a className="logo" href="#/"><span lang="en">Fursa</span> <span lang="ar">فرصة</span></a>
      <div className="tools">
        <button className="plain" lang={lang === "en" ? "ar" : "en"} onClick={() => app.setLang(lang === "en" ? "ar" : "en")}><Languages size={17} aria-hidden /> {lang === "en" ? "العربية" : "English"}</button>
        <div className="switch" role="group" aria-label={t("Working as")}>
          {(["analyst", "manager"] as Role[]).map((r) => <button key={r} aria-pressed={role === r} onClick={() => app.setRole(r)}>{r === "analyst" ? t("Analyst") : t("Manager")}</button>)}
        </div>
      </div>
    </header>
    <div className={`shell ${menu ? "open" : ""}`}>
      <nav id="menu" className="menu" aria-label={t("Main menu")}>
        {link("", t("Overview"), House)}
        {link("tenders", t("Explore tenders"), Search)}
        {link("evaluations", t("My evaluations"), ClipboardList)}
        {link("pending", t("Pending decisions"), Stamp, pending?.length)}
        {link("reports", t("Reports"), FileText)}
        {link("company", t("Company profile"), Building2)}
        <hr />
        {link("demo", t("Guided demo"), PlayCircle)}
        {link("help", t("How it works"), BookOpen)}
        {link("settings", t("Settings"), Settings2)}
      </nav>
      <div className="shade" onClick={() => setMenu(false)} />
      <main id="main" ref={main} tabIndex={-1} inert={menu}>
        {pages[page] ? pages[page]() : <NotFound text={t("This link does not lead anywhere.")} />}
        <footer>{t("Tender listings and laws are real public data. The company, its people, its costs and the requirement documents are fictional.")}</footer>
      </main>
    </div>
    {intro && <Intro close={() => { localStorage.setItem("intro", "seen"); setIntro(false); }} />}
  </>;
}

createRoot(document.getElementById("root")!).render(<Root />);
