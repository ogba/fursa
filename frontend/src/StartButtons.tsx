import { api, useAction, type Mode, type Role } from "./api";
import { Problem } from "./parts";

/** The two ways to run: with the OpenAI model, or with the offline rules. */
export default function StartButtons({ body, role, live, label = "Assess" }: { body: object; role: Role; live: boolean; label?: string }) {
  const { busy, error, run } = useAction();
  const start = (mode: Mode) => run(async () => {
    const { id } = await api("/assessments", "POST", { ...body, mode });
    location.hash = `/assessments/${id}`;
  });
  if (role !== "analyst") return <p className="quiet">Switch to Analyst to start an assessment.</p>;
  return <div>
    <div className="buttons">
      {live && <button className="main" disabled={busy} onClick={() => start("live")}>{label} with OpenAI</button>}
      <button className={live ? "" : "main"} disabled={busy} onClick={() => start("offline")}>{label} with offline rules</button>
    </div>
    <Problem text={error} />
  </div>;
}
