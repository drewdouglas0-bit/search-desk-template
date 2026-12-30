"""Single-user Search Desk. Run with python app.py."""

import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

from docx import Document
from filelock import FileLock
from flask import Flask, abort, redirect, render_template, request
from pypdf import PdfReader

app = Flask(__name__)
app.config.update(
    TRUSTED_HOSTS=["127.0.0.1", "localhost"], MAX_CONTENT_LENGTH=8_000_000
)
DATA = Path(__file__).parent / "private" / "desk.json"
TOKEN = secrets.token_urlsafe()
STAGES = ("Saved", "Applied", "Interview", "Offer", "Closed")


def load():
    if DATA.exists():
        return json.loads(DATA.read_text(encoding="utf8"))
    return {"resume": "", "targets": "", "location": "", "jobs": {}}


def save(data):
    DATA.parent.mkdir(mode=0o700, exist_ok=True)
    tmp = DATA.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(DATA)
    return redirect("/")


@app.before_request
def protect():
    if request.method == "POST":
        DATA.parent.mkdir(mode=0o700, exist_ok=True)
        from flask import g

        g.lock = FileLock(str(DATA) + ".lock")
        g.lock.acquire()
    if request.method == "POST" and request.form.get("token") != TOKEN:
        abort(403, "Reload the page and try again.")


@app.teardown_request
def unlock(error):
    from flask import g

    if hasattr(g, "lock"):
        g.lock.release()


@app.after_request
def privacy(response):
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
        }
    )
    return response


def extract(upload):
    ext = Path(upload.filename).suffix.lower()
    try:
        if ext == ".pdf":
            text = "\n".join(
                p.extract_text() or "" for p in PdfReader(upload.stream).pages
            )
        elif ext == ".docx":
            doc = Document(upload.stream)
            text = "\n".join(p.text for p in doc.paragraphs)
        elif ext == ".txt":
            text = upload.read().decode("utf-8-sig")
        else:
            text = ""
    except Exception:  # noqa: BLE001 - file parsers raise varied errors on malformed uploads
        abort(400, "Could not read the file. Paste your résumé as text instead.")
    if not text.strip():
        abort(400, "No readable text. Paste your résumé instead.")
    return text.strip()


def terms(text):
    return set(re.findall(r"[\w][\w+#-]*", text.casefold())) - {
        "and",
        "the",
        "for",
        "with",
        "from",
        "this",
        "that",
        "will",
        "you",
        "your",
        "our",
        "are",
        "have",
        "work",
        "years",
        "experience",
        "to",
        "of",
        "in",
        "a",
        "an",
        "or",
        "on",
        "at",
        "as",
        "is",
        "be",
        "we",
    }


def tailor(resume, job):
    """Reorder adjacent bullet lines only, keeping facts under their original heading."""
    keywords = terms(job["title"] + " " + job["description"])
    lines, group = [], []
    for line in resume.splitlines() + [""]:
        if re.match(r"^\s*[-•*]\s+", line):
            group.append(line)
        else:
            lines.extend(sorted(group, key=lambda s: -len(terms(s) & keywords)))
            group.clear()
            lines.append(line)
    return "\n".join(lines).rstrip()


def valid_link(link):
    try:
        url = urlsplit(link)
        return url.scheme in ("https", "http") and bool(url.hostname)
    except ValueError:
        return False


def matches(options, text):
    return any(
        x.strip() and x.strip().casefold() in text.casefold()
        for x in options.split(",")
    )


def ranked(data):
    jobs = []
    for key, job in data["jobs"].items():
        common = terms(data["resume"]) & terms(job["title"] + " " + job["description"])
        jobs.append(
            dict(
                job,
                key=key,
                common=sorted(common),
                target=matches(data["targets"], job["title"]),
                nearby=matches(data["location"], job["location"]),
            )
        )
    jobs.sort(
        key=lambda j: (
            j["stage"] == "Closed",
            -j["target"],
            -j["nearby"],
            -len(j["common"]),
        )
    )
    return jobs


@app.get("/")
def home():
    data = load()
    jobs = ranked(data)
    return render_template(
        "index.html", data=data, jobs=jobs, stages=STAGES, token=TOKEN
    )


@app.post("/profile")
def profile():
    data = load()
    upload = request.files.get("file")
    if upload:
        return render_template(
            "review.html",
            draft=extract(upload),
            token=TOKEN,
            targets=request.form["targets"],
            location=request.form["location"],
        )
    data.update({k: request.form[k].strip() for k in ("resume", "targets", "location")})
    return save(data)


@app.post("/job")
def job():
    data = load()
    fields = {
        k: request.form[k].strip()
        for k in (
            "company",
            "title",
            "location",
            "url",
            "description",
            "notes",
            "stage",
        )
    }
    if not fields["company"] or not fields["title"] or fields["stage"] not in STAGES:
        abort(400, "Check the company, title and stage.")
    if fields["url"] and not valid_link(fields["url"]):
        abort(400, "Use an HTTP or HTTPS job link.")
    key = request.form.get("key") or secrets.token_hex(8)
    data["jobs"][key] = fields
    return save(data)


@app.post("/discover")
def discover():
    board = request.form["board"].strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", board):
        abort(400, "Enter just the Greenhouse board name.")
    data = load()
    try:
        with urlopen(
            f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", timeout=10
        ) as response:
            roles = json.load(response)["jobs"]
    except (OSError, ValueError, KeyError):
        abort(
            502, "Cannot read this public board. Check the name or add a job manually."
        )
    seen = {job["url"] for job in data["jobs"].values()}
    count = 0
    for role in roles:
        link = role["absolute_url"]
        location = (role.get("location") or {}).get("name", "")
        if (
            not valid_link(link)
            or link in seen
            or not matches(data["targets"], role["title"])
        ):
            continue
        if data["location"] and not matches(data["location"], location):
            continue
        data["jobs"][secrets.token_hex(8)] = {
            "company": board,
            "title": role["title"],
            "location": location,
            "url": link,
            "description": "",
            "notes": "",
            "stage": "Saved",
        }
        seen.add(link)
        count += 1
        if count == 50:
            break
    save(data)
    return redirect(f"/?added={count}")


@app.get("/resume/<key>")
def resume(key):
    data = load()
    role = data["jobs"].get(key)
    if not role:
        abort(404)
    return render_template("resume.html", job=role, draft=tailor(data["resume"], role))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5187, threaded=False)
