import { useData } from "../api";
import { t } from "../i18n";
import type { App } from "../main";
import { Badge, Title } from "../ui";

export default function Settings({ app }: { app: App }) {
  const { data: health } = useData("/health?ask_openai=true");
  const ready = health?.openai === "ok";
  return <>
    <Title note={t("These choices are saved in this browser.")}>{t("Settings")}</Title>
    <section className="card"><h2>{t("Language")}</h2><div className="chips" role="group" aria-label={t("Language")}>
      <button lang="en" aria-pressed={app.lang === "en"} onClick={() => app.setLang("en")}>English</button><button lang="ar" aria-pressed={app.lang === "ar"} onClick={() => app.setLang("ar")}>العربية</button></div></section>
    <section className="card"><h2>{t("Working as")}</h2><p>{t("The analyst starts an analysis and sends it. The manager decides.")}</p><div className="chips" role="group" aria-label={t("Working as")}>
      <button aria-pressed={app.role === "analyst"} onClick={() => app.setRole("analyst")}>{t("Analyst")}</button><button aria-pressed={app.role === "manager"} onClick={() => app.setRole("manager")}>{t("Manager")}</button></div></section>
    <section className="card"><h2>{t("AI model")}</h2>
      <p>{!health ? t("Loading…") : <Badge state={ready ? "done" : "attention"}>{ready ? t("Connected: {model}", { model: app.model }) : app.live ? t("There is a key, but the model does not answer") : t("Not connected")}</Badge>}</p>
      {!app.live && <p>{t("Fursa works with its built-in rules. To use the AI model, ask your technical team to connect it.")}</p>}
      <p className="quiet">{t("For the technical team: the key, prices, limits and the model name are in the .env file.")}</p></section>
    <section className="card"><h2>{t("System monitoring")}</h2><p>{t("For the technical team: is the app healthy, is the sector model still accurate, and what does it cost?")}</p><p><a href="#/monitoring">{t("Open system monitoring")}</a></p></section>
  </>;
}
