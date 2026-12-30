"""Prepare everything the app needs. Run it again any time: finished steps are skipped.

    python -m app.setup           prepare everything
    python -m app.setup --reset   put the demo back to its starting point
"""

import json
import sys
import time
import urllib.request
from datetime import timedelta
from functools import cache
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, func, insert, select, update

from . import agent, company, ml, rag, runs
from .company import Changes
from .config import settings
from .db import Activity, Assessment, Base, CompanyRecord, Event, Tender, TenderDocument, engine, now, session

COLUMNS = {"ref", "title", "agency", "branch", "activity_label", "ttype", "sector", "kind", "publish_date"}


def say(text: str) -> None:
    print(f"  {text}", flush=True)


# ---- Real data ----------------------------------------------------------------

def fetch(url: str, file: Path) -> None:
    """Download one file. Try again a few times, because networks fail."""
    for attempt in range(1, settings().download_tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                file.write_bytes(response.read())
            return
        except OSError as error:
            say(f"The download failed ({error}). Try {attempt} of {settings().download_tries}")
            time.sleep(attempt * 2)
    raise SystemExit("  I can't download the tenders. Check the internet and run make setup again. Finished files are kept.")


def download() -> dict[str, pd.DataFrame]:
    """Get the public tender files once, and check each one before keeping it."""
    folder = settings().state_dir / "tenders"
    folder.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name in settings().dataset_files.split(","):
        file = folder / f"{Path(name).name}.csv"
        if not file.exists():
            say(f"Downloading {name}")
            part = file.with_suffix(".part")
            fetch(f"{settings().dataset_url}/{name}.csv", part)
            frame = pd.read_csv(part, dtype=str)
            if missing := COLUMNS - set(frame.columns):
                raise SystemExit(f"{name} has changed. These columns are missing: {missing}")
            part.rename(file)
        frames[file.stem] = pd.read_csv(file, dtype=str).fillna("")
    return frames


def load_tenders(frames: dict[str, pd.DataFrame]) -> None:
    rows = pd.concat(frames.values()).drop_duplicates("ref")
    sectors = company_file()["profile"]["sectors"]
    chances = ml.predict(list(rows["title"]), list(rows["agency"]))
    records = []
    for row, chance in zip(rows.to_dict("records"), chances):
        records.append({
            "ref": row["ref"], "title": row["title"], "agency": row["agency"], "branch": row["branch"],
            "activity": row["activity_label"], "type": row["ttype"], "sector": row["sector"], "kind": row["kind"],
            "published": pd.to_datetime(row["publish_date"]).date(),
            "ml_sectors": ml.top(chance), "ml_fit": ml.fit(chance, sectors),
        })
    with session() as s:
        known = set(s.scalars(select(Tender.ref)))
        new = [r for r in records if r["ref"] not in known]
        if new:
            s.execute(insert(Tender), new)
        s.execute(update(Tender), records)  # refresh the scores, in case the company or the model changed
    say(f"{len(records):,} real tenders are ready ({len(new):,} new)")


# ---- Simulated data -------------------------------------------------------------

@cache
def _read(name: str) -> dict:
    return json.loads((settings().data_dir / "demo" / name).read_text())


def company_file() -> dict:
    return _read("company.json")


def scenarios() -> list[dict]:
    return _read("scenarios.json")["scenarios"]


@cache
def english() -> dict[str, dict]:
    """English names for the few tenders in our demo. The public list is Arabic only."""
    demo = _read("scenarios.json")
    return {x["ref"]: {"title_en": x["title_en"], "agency_en": x["agency_en"]} for x in demo["scenarios"] + demo["samples"]}


def load_company() -> None:
    with session() as s:
        s.execute(delete(CompanyRecord))
        for kind, value in company_file().items():
            for record in value if isinstance(value, list) else [value]:
                clean = company.KINDS[kind](**record).model_dump(mode="json")
                s.add(CompanyRecord(kind=kind, id=record.get("id", kind), data=clean))


def load_documents() -> None:
    with session() as s:
        s.execute(delete(TenderDocument))
        for item in scenarios() + _read("scenarios.json")["samples"]:
            if item["document"]:
                s.add(TenderDocument(tender_ref=item["ref"], source="simulated", title="Requirements (simulated)", text=item["document"]))


def load_samples() -> None:
    """Fill the history with finished runs. They use the offline rules and are labelled as samples."""
    for days_ago, sample in enumerate(_read("scenarios.json")["samples"], 1):
        run_id = runs.create(sample["ref"], Changes(), "offline", sample=True)
        runs.begin(run_id, wait=True)
        with session() as s:
            if s.get(Assessment, run_id).status != "draft":
                raise SystemExit(f"The sample for {sample['ref']} did not finish: {s.get(Assessment, run_id).error}")
        runs.submit(run_id)
        action = {"approved": "approve", "rejected": "reject"}.get(sample["decision"])
        if action:
            runs.decide(run_id, action, sample["note"])
        with session() as s:
            s.get(Assessment, run_id).created_at = now() - timedelta(days=days_ago)
    with session() as s:
        for row in s.scalars(select(Activity)):
            row.simulated = True


def reset() -> None:
    """Back to the starting point. Real tenders, the model, the index and recordings stay."""
    if runs.busy():
        raise RuntimeError("An assessment is still running. Wait for it to finish.")
    with session() as s:
        ids = list(s.scalars(select(Assessment.id)))
        s.execute(delete(Event))
        s.execute(delete(Assessment))
        s.execute(delete(Activity))
    for run_id in ids:
        agent.graph().checkpointer.delete_thread(run_id)
    load_company()
    load_documents()
    load_samples()


def main() -> None:
    Base.metadata.create_all(engine())
    if "--reset" in sys.argv:
        reset()
        return say("The demo is back to its starting point")
    frames = download()
    if ml.model_path().exists():
        say("The model is already trained")
    else:
        say("Training the model. This takes about a minute")
        say(f"Accuracy on tenders it never saw: {ml.train(frames)['held_out']['accuracy']:.0%}")
    load_tenders(frames)
    if rag.count():
        say(f"The law search is ready ({rag.count()} passages)")
    else:
        say("Reading the law into the search index")
        say(f"Indexed {rag.build_index()} passages")
    with session() as s:
        first_time = not s.scalar(select(func.count()).select_from(CompanyRecord))
    if first_time:
        reset()
        say("Loaded the fictional company, the scenarios and the sample history")
    else:
        say("The company and the history are already there")
    say("Everything is ready")


if __name__ == "__main__":
    main()
