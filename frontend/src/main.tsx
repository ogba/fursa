import "@fontsource/ibm-plex-sans-arabic/400.css";
import "@fontsource/ibm-plex-sans-arabic/500.css";
import "@fontsource/ibm-plex-sans-arabic/600.css";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { getRole, useData, type Role } from "./api";
import Assessment from "./pages/Assessment";
import Assessments from "./pages/Assessments";
import Company from "./pages/Company";
import Dashboard from "./pages/Dashboard";
import Demo from "./pages/Demo";
import Monitoring from "./pages/Monitoring";
import Replay from "./pages/Replay";
import Tender from "./pages/Tender";
import Tenders from "./pages/Tenders";
import "./style.css";

const MENU = [["", "Dashboard"], ["tenders", "Tenders"], ["assessments", "Assessments"], ["demo", "Demo"], ["company", "Company"], ["monitoring", "Monitoring"]];

function App() {
  const [hash, setHash] = useState(location.hash);
  const [role, setRole] = useState<Role>(getRole());
  const { data: settings } = useData("/settings");
  useEffect(() => {
    const move = () => { setHash(location.hash); scrollTo(0, 0); };
    addEventListener("hashchange", move);
    return () => removeEventListener("hashchange", move);
  }, []);
  const [page = "", id = ""] = hash.replace(/^#\/?/, "").split("?")[0].split("/");
  const live = Boolean(settings?.live_ready);

  function choose(next: Role) {
    localStorage.setItem("role", next);
    setRole(next);
  }

  const pages: Record<string, () => React.ReactNode> = {
    "": () => <Dashboard role={role} />,
    tenders: () => id ? <Tender key={id} id={id} role={role} live={live} /> : <Tenders key={hash} />,
    assessments: () => id ? <Assessment key={id} id={id} role={role} live={live} /> : <Assessments role={role} />,
    demo: () => <Demo role={role} live={live} model={settings?.model} />,
    replay: () => <Replay key={id} id={id} />,
    company: () => <Company role={role} />,
    monitoring: () => <Monitoring />,
  };
  const menuPage = page === "replay" ? "demo" : page;

  return <>
    <nav className="bar">
      <a className="logo" href="#/">Fursa <span lang="ar">فرصة</span></a>
      <div className="menu">{MENU.map(([key, name]) => <a key={key} href={`#/${key}`} aria-current={menuPage === key ? "page" : undefined}>{name}</a>)}</div>
      <div className="roles" role="group" aria-label="Working as">
        {(["analyst", "manager"] as Role[]).map((r) => <button key={r} aria-pressed={role === r} onClick={() => choose(r)}>{r === "analyst" ? "Analyst" : "Manager"}</button>)}
      </div>
    </nav>
    <main>{(pages[page] ?? pages[""])()}</main>
    <footer>Tender listings and laws are real public data. The company, its people, its costs and the requirement documents are fictional.</footer>
  </>;
}

createRoot(document.getElementById("root")!).render(<App />);
