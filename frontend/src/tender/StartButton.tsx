import { api, useAction, type Mode } from "../api";
import { t, type Text } from "../i18n";
import type { App } from "../main";
import { Problem } from "../ui";

/** Starts an analysis. With an OpenAI key it uses the AI model. Without one it uses the built-in rules. */
export default function StartButton({ body, app, label = "Analyze this tender", again = false, ready = () => true }: { body: object; app: App; label?: Text; again?: boolean; ready?: () => boolean }) {
  const { busy, error, run } = useAction();
  const start = (mode: Mode) => ready() && run(async () => {
    const { id } = await api("/assessments", "POST", { ...body, mode });
    location.hash = `/tenders/${(body as { ref: string }).ref}/summary?v=${id}`;
  });
  if (app.role !== "analyst") return <p className="quiet">{t("Only the analyst can start an analysis.")} <button className="link" onClick={() => app.setRole("analyst")}>{t("Switch to the analyst view")}</button></p>;
  return <div className="start">
    <button type="button" className={again ? "" : "main"} disabled={busy} onClick={() => start(app.live ? "live" : "offline")}>{busy ? t("Starting…") : t(label)}</button>
    {app.live && <button type="button" className="link" disabled={busy} onClick={() => start("offline")}>{t("Use the built-in rules instead")}</button>}
    <Problem text={error} />
  </div>;
}
