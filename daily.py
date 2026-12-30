"""One local search and encrypted publication per calendar day."""

import argparse
import base64
import json
import os
import plistlib
import secrets
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from filelock import FileLock

import app

ROOT = Path(__file__).resolve().parent
P = ROOT / "private"
CONFIG = P / "daily.json"
KEYS = P / "worker-secrets.json"
WRANGLER = "wrangler@4.176.0"


def init():
    if not CONFIG.exists():
        CONFIG.write_text(
            json.dumps(
                {
                    "worker": "search-desk-" + secrets.token_hex(5),
                    "country": "United States",
                    "daily_results": 10,
                    "share_resumes": False,
                    "days_ago": 7,
                },
                indent=2,
            )
        )
    if not KEYS.exists():
        KEYS.write_text(
            json.dumps(
                {
                    "KEY": base64.b64encode(AESGCM.generate_key(256)).decode(),
                    "OWNER": secrets.token_urlsafe(24),
                    "HELPER": secrets.token_urlsafe(24),
                },
                indent=2,
            )
        )
    print(
        "Ready. Check private/daily.json and keep private/worker-secrets.json secret."
    )


def plan(data, cfg):
    titles = [v.strip() for v in data["targets"].split(",") if v.strip()]
    places = [v.strip() for v in data["location"].split(",") if v.strip()]
    cities = [v for v in places if v.casefold() != "remote"]
    country = cfg["country"].strip()
    if not titles or not country:
        raise SystemExit("Save title keywords and set a country first.")
    queries = []
    if cities or not places:
        queries.append(
            {
                "geo_locations": [{"city": c, "country": country} for c in cities]
                or [{"country": country}]
            }
        )
    if len(cities) < len(places):
        queries.append(
            {"geo_locations": [{"country": country}], "location_types": ["Remote"]}
        )
    limit = cfg["daily_results"]
    if (
        type(limit) != int
        or not len(queries) <= limit <= 100
        or type(cfg["days_ago"]) != int
        or cfg["days_ago"] < 1
    ):
        raise SystemExit(
            "Set daily_results between the query count and 100, and days_ago above zero."
        )
    return [
        dict(
            job_titles=titles,
            job_board=["ashby", "greenhouse"],
            days_ago=cfg["days_ago"],
            sort_by="date_posted",
            sort_order="desc",
            limit=limit // len(queries) + (i < limit % len(queries)),
            **q,
        )
        for i, q in enumerate(queries)
    ]


def fetch(query):
    result = subprocess.run(
        [
            "treg",
            "call",
            "hirebase.jobs.search",
            "--method",
            "POST",
            "--data",
            json.dumps(query),
        ],
        capture_output=True,
        check=True,
        timeout=90,
    )
    jobs = json.loads(result.stdout)["jobs"]
    if not isinstance(jobs, list):
        raise TypeError("Unexpected Treg response")
    return jobs


def merge(data, rows):
    seen = {j["url"].split("#")[0] for j in data["jobs"].values()}
    count = 0
    for row in rows:
        url = (row.get("application_link") or "").split("#")[0]
        if (
            not app.valid_link(url)
            or url in seen
            or not row.get("company_name")
            or not row.get("job_title")
        ):
            continue
        salary = row.get("salary_range") or {}
        pay = " to ".join(str(salary[k]) for k in ("min", "max") if salary.get(k))
        data["jobs"][secrets.token_hex(8)] = {
            "company": row["company_name"],
            "title": row["job_title"],
            "url": url,
            "location": row.get("location_raw") or row.get("location_type") or "",
            "description": BeautifulSoup(
                row.get("description") or "", "html.parser"
            ).get_text(" ", strip=True),
            "stage": "Saved",
            "notes": "",
            "date": row.get("date_posted") or "",
            "pay": pay,
        }
        seen.add(url)
        count += 1
    return count


def search(queries, day):
    marker = P / (day + ".started")
    if marker.exists():
        print("Already attempted today. Publishing saved jobs only.")
        return
    marker.touch(exist_ok=False)
    failed = added = 0
    for query in queries:
        try:
            rows = fetch(query)
            with FileLock(str(app.DATA) + ".lock"):
                data = app.load()
                added += merge(data, rows)
                app.save(data)
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ) as exc:
            print("Query failed:", type(exc).__name__)
            failed += 1
    status = f"{day}: {added} added, {failed} failed searches"
    (P / "status.txt").write_text(status)
    print(status)
    return failed


def build():
    keys = json.loads(KEYS.read_text())
    aes = AESGCM(base64.b64decode(keys["KEY"]))
    folder = P / "site"
    folder.mkdir(exist_ok=True)
    if any(f.name not in {"home.bin", "data.bin"} for f in folder.iterdir()):
        raise SystemExit(
            "Unexpected file in private/site. Only encrypted assets belong there."
        )
    jobs = []
    data = app.load()
    share = json.loads(CONFIG.read_text()).get("share_resumes") is True
    for j in app.ranked(data):
        fields = {
            k: j.get(k, "")
            for k in (
                "key",
                "title",
                "company",
                "url",
                "location",
                "stage",
                "date",
                "pay",
                "description",
            )
        }
        if share and data["resume"]:
            fields["draft"] = app.tailor(data["resume"], j)
        jobs.append(dict(fields, matches=len(j["common"]), notes=""))
    status = P / "status.txt"
    payload = {
        "jobs": jobs,
        "stages": app.STAGES,
        "updated": datetime.now().astimezone().isoformat(),
        "search": status.read_text() if status.exists() else "No search yet",
    }
    html = (
        (ROOT / "hosted.html")
        .read_text()
        .replace("/*THEME*/", (ROOT / "static/style.css").read_text())
    )
    for name, text in [
        ("home.bin", html),
        ("data.bin", json.dumps(payload, ensure_ascii=False)),
    ]:
        nonce = os.urandom(12)
        (folder / name).write_bytes(
            nonce + aes.encrypt(nonce, text.encode(), name.encode())
        )


def schedule(worker):
    label = "local." + worker
    target = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    target.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    target.write_bytes(
        plistlib.dumps(
            {
                "Label": label,
                "ProgramArguments": [sys.executable, str(ROOT / "daily.py"), "run"],
                "WorkingDirectory": str(ROOT),
                "EnvironmentVariables": {"PATH": os.environ["PATH"]},
                "StartCalendarInterval": {"Hour": 9, "Minute": 0},
                "StandardOutPath": str(P / "daily.log"),
                "StandardErrorPath": str(P / "daily.log"),
            }
        )
    )
    subprocess.run(
        ["launchctl", "bootout", domain + "/" + label], check=False, capture_output=True
    )
    subprocess.run(["launchctl", "bootstrap", domain, str(target)], check=True)
    print("Scheduled at 09:00 local time:", target)


def main():
    os.chdir(ROOT)
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["init", "preview", "run", "publish", "schedule", "build"]
    )
    action = parser.parse_args().action
    P.mkdir(exist_ok=True)
    if action == "init":
        return init()
    if not CONFIG.exists() or not KEYS.exists():
        raise SystemExit("Run daily.py init first.")
    cfg = json.loads(CONFIG.read_text())
    worker = cfg["worker"]
    import re

    if not re.fullmatch("search-desk-[a-z0-9-]{3,40}", worker):
        raise SystemExit("Invalid Worker name")
    if action == "schedule":
        return schedule(worker)
    if action == "preview":
        return print(json.dumps(plan(app.load(), cfg), indent=2))
    with FileLock(str(P / "daily.lock"), timeout=1):
        failed = 0
        if action == "run":
            if not shutil.which("treg"):
                raise SystemExit("Install Treg first.")
            failed = search(plan(app.load(), cfg), date.today().isoformat())
        build()
        if action != "build":
            subprocess.run(
                [
                    "npx",
                    "--yes",
                    WRANGLER,
                    "deploy",
                    "--name",
                    worker,
                    "--secrets-file",
                    str(KEYS),
                ],
                check=True,
            )
        if failed:
            raise SystemExit("Published saved jobs. Check Treg login and balance.")


if __name__ == "__main__":
    main()
