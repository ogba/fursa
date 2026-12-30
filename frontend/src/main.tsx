import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import { Languages } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { useData, type Settings } from "./lib/api";
import Choose from "./pages/Choose";
import Company from "./pages/Company";
import History from "./pages/History";
import How from "./pages/How";
import { getLang, setLang, t } from "./lib/i18n";
import RunPage from "./pages/RunPage";
import TenderPage from "./pages/TenderPage";
import { Title } from "./parts/ui";
import "./style.css";

function Root() {
  const [hash, setHash] = useState(location.hash);
  const [lang, changeLang] = useState(getLang());
  const { data: settings } = useData<Settings>("/settings");
  const main = useRef<HTMLElement>(null),
    opened = useRef(false);
  const [page = "", id = "", tab = ""] = hash.replace(/^#\/?/, "").split("/");

  useEffect(() => {
    const move = () => setHash(location.hash);
    addEventListener("hashchange", move);
    return () => removeEventListener("hashchange", move);
  }, []);
  useEffect(() => {
    // a new page starts at the top, and screen readers hear it
    if (opened.current) {
      scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    }
    opened.current = true;
  }, [page, id, tab]);

  const pages: Record<string, () => ReactNode> = {
    "": () => <Choose />,
    tenders: () => <TenderPage key={id} id={id} settings={settings} />,
    runs: () => <RunPage key={id} id={id} tab={tab} settings={settings} />,
    history: () => <History settings={settings} />,
    company: () => <Company />,
    how: () => <How settings={settings} />,
  };
  const here = { tenders: "", runs: "none" }[page] ?? page;
  const link = (key: string, name: string) => (
    <a href={`#/${key}`} aria-current={here === key ? "page" : undefined}>
      {name}
    </a>
  );
  const other = lang === "en" ? "ar" : "en";

  return (
    <>
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          main.current?.focus();
        }}
      >
        {t("Skip to the content")}
      </a>
      <header className="bar">
        <a className="logo" href="#/">
          <span lang="en">Fursa</span> <span lang="ar">فرصة</span>
        </a>
        <nav aria-label={t("Main menu")}>
          {link("", t("Tenders"))}
          {link("history", t("History"))}
          {link("company", t("Our company"))}
          {link("how", t("How it works"))}
        </nav>
        <button
          className="plain"
          lang={other}
          onClick={() => {
            setLang(other);
            changeLang(other);
          }}
        >
          <Languages size={17} aria-hidden /> {other === "ar" ? "العربية" : "English"}
        </button>
      </header>
      <main id="main" ref={main} tabIndex={-1}>
        {pages[page] ? (
          pages[page]()
        ) : (
          <>
            <Title note={t("This link does not lead anywhere.")}>{t("Page not found")}</Title>
            <a className="button main" href="#/">
              {t("Go to the tenders")}
            </a>
          </>
        )}
        <footer>
          {t(
            "The real tenders are public documents. Our company, the rules, the partners and the past bids are invented.",
          )}
        </footer>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<Root />);
