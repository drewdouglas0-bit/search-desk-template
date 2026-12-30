# Search Desk

A personal job-search dashboard you can run on your computer. Start with an empty workspace, bring your own résumé and job postings, and track each application from saved to offer or closed.

**[Set up daily Treg searches and a private Cloudflare dashboard →](SETUP.md)**

Start here for the complete Mac setup, including a 9 AM refresh, two personal access codes, shared application tracking and optional printable résumé drafts. The local-only instructions below also work without paid services.

## Get started locally

Click **Use this template** on GitHub to create your own copy. Choose private visibility if you plan to personalize the code. Alternatively, clone this starter directly.

With Python 3.12 and Git installed, run these commands in a terminal on macOS or Linux.

```sh
git clone https://github.com/drewdouglas0-bit/search-desk-template.git
cd search-desk-template
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

On Windows, use `py -3.12 -m venv .venv` and replace `.venv/bin/python` with `.venv\Scripts\python.exe`. If you created a template copy, use your copy's URL and folder name.

Open [your local desk](http://127.0.0.1:5187). Stop it with Ctrl+C. Run the last command again to reopen your saved workspace.

## Build your shortlist

1. Paste a résumé or import a text-based PDF, DOCX or UTF-8 TXT file under 8 MB. Check the preview before saving. Scans need OCR elsewhere and DOCX tables are skipped.
2. Enter comma-separated title keywords and optional locations. For example, try `researcher, designer` and `remote, London`. Matching uses case-insensitive substrings.
3. Add any job by hand, or use a public Greenhouse board. For a board at `job-boards.greenhouse.io/company`, enter `company`. Each search saves up to 50 new matching links. Open the listing and paste the description under **Edit job, stage or notes**.
4. Jobs sort by title match, location match, then shared terms. Closed jobs appear last. Term overlap is a reading aid and cannot assess eligibility.
5. Choose **Prepare résumé**. The draft ranks consecutive bullet lines beginning with `- `, `* ` or `• ` by word overlap with the title and description. Keep each bullet on one line. Headings and prose stay in place. Review, edit and print to PDF before leaving the page. The master stays unchanged.
6. Apply on the employer's site yourself. Update the stage and follow-up notes in your desk.

## Privacy and customization

The app stores plain text in `private/desk.json`, excluded from Git. Protect and back up this folder. Uploaded originals are not saved by the app. Keep exports and credentials out of commits. Only import trusted files. Run locally for one user. The local server has no login. Do not expose it to the internet. Board searches contact Greenhouse with the board name. The optional daily publisher sends job listings to Cloudflare. Local notes stay private. Résumé sharing is opt-in.

To personalize this with a coding assistant, open your copy and try the following prompt.

> Adapt Search Desk to my job search. Ask about my target roles, locations and dealbreakers. Use my approved résumé facts only. Keep personal information in private/ and out of tracked files. Show me the ranking changes and run the tests. Never submit applications or publish my data.

Edit `app.py` for ranking, import and drafting rules, `templates/` for screens and `static/style.css` for appearance. Run `.venv/bin/python -m unittest -v` for offline tests using temporary data.
