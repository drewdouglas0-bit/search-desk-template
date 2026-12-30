# Build your own Search Desk

Every morning at 9 AM, your Mac asks Treg for recent Ashby and Greenhouse openings, skips links already saved, ranks the list against your résumé and uploads an encrypted snapshot to your own Cloudflare Worker. Bookmark its address on your phone. You and a trusted helper can sign in separately, open postings, and update shared stages and notes.

The hosted page stays available when your Mac is off. **The Mac runs the search.** Leave it powered on, connected and logged in for reliable updates. The browser and local dashboard can be closed.

## 1. Gather what you need

- A Mac, Terminal, a résumé (text PDF, DOCX or TXT), target titles, locations and the country where you want to work.
- [GitHub](https://github.com/) for your own private copy, [Treg](https://treg.to/) with a funded balance for Hirebase, and a [Cloudflare account](https://dash.cloudflare.com/) with Workers and Durable Objects available. Set up a workers.dev subdomain in Workers & Pages if prompted.
- [Python 3.12](https://www.python.org/downloads/), [Node.js LTS including npm](https://nodejs.org/en/download) and Git. Run `git --version` and accept the Command Line Tools installer if macOS offers it.

**Using a coding assistant?** Open the folder from step 2 in your assistant and paste this prompt. You still control sign-in, spending and sharing.

> Follow SETUP.md in this repository. Walk me through sign-in myself. Ask for my résumé, titles, locations, country, daily result budget and whether both users should see résumé drafts. Keep personal data under private/ and never print secrets in chat. Run the tests and show the search preview. Wait for my approval before paid calls, deployment or scheduling. Help me verify both logins and the first scheduled refresh. Do not submit applications.

## 2. Get the files

On [the template](https://github.com/drewdouglas0-bit/search-desk-template), click **Use this template → Create a new repository**. Choose **Private**, name it `my-search-desk`, then choose **Code → Download ZIP**. Unzip it, rename the extracted folder `my-search-desk` and put it directly in your Mac home folder. In Finder, Shift-Command-H opens Home.

Open Terminal and run each block in order. Start any new Terminal session with `cd ~/my-search-desk`.

```sh
cd ~/my-search-desk
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python app.py
```

Open [the local desk](http://127.0.0.1:5187). Keep Terminal open for now.

## 3. Personalize your search

1. Open **Résumé & search preferences**. Paste your résumé or choose a file. Review imported text and correct any missing sections. Use one line per bullet, starting with a dash and space.
2. Enter titles separated by commas, such as `Product Designer, UX Researcher`. For locations try `Boston, Remote`. Use cities and the word Remote. A blank location searches the entire configured country.
3. Save the profile. Try **Add a job manually** and **Prepare résumé** to check the result. Drafts reorder adjacent bullet lines using shared terms. Review every draft and verify each posting yourself.
4. Return to Terminal and press Control-C to stop the local app. Reopen it anytime with `.venv/bin/python app.py`.

## 4. Connect your accounts

Use the [Treg installer](https://treg.to/install.sh) from Treg's CLI instructions. This installs the CLI and may install its coding assistant skill. Review the script before running it.

```sh
curl -fsSL https://treg.to/install.sh -o /tmp/search-desk-treg-install.sh
less /tmp/search-desk-treg-install.sh
```

Press Q to exit the viewer. If you trust the installer, continue.

```sh
sh /tmp/search-desk-treg-install.sh
export PATH="$HOME/.local/bin:$PATH"
treg login
treg whoami
treg balance
treg catalog get hirebase.jobs.search
```

Check the account and per-result price. Use `treg topup` if needed. The catalog uses Treg's Hirebase access. No separate Hirebase key is required. Now authorize the Cloudflare account that should own the site.

```sh
node --version
npx --yes wrangler@4.176.0 login
npx --yes wrangler@4.176.0 whoami
.venv/bin/python daily.py init
open -e private/daily.json
```

## 5. Set your budget before searching

Keep the generated Worker name. Set `country` to your country. The default `daily_results` is **10 total**, with a seven-day lookback. For two equal searches of 35 each, choose 70 and enter both cities and Remote in step 3. The cap is 100 per day. A city plus Remote needs at least two results. Save as plain JSON and close TextEdit.

```sh
.venv/bin/python daily.py preview
```

Check the titles, geography and limits. Preview is free. Multiply the sum of the limits by the current catalog price per result to estimate maximum daily search cost. Repeated listings may still be billed. Cloudflare usage is separate. Treg receives search filters, never your résumé.

## 6. Publish and test sign-in without spending Treg credits

```sh
.venv/bin/python daily.py publish
open -e private/worker-secrets.json
```

Bookmark the HTTPS workers.dev URL printed by Wrangler. Open it and sign in with the **OWNER** value. Test **HELPER** in a private window. Both codes allow viewing and editing the shared desk. Share only the helper code through a secure channel. Never share the file or the **KEY** value. Back up the private folder securely. The local data and access codes are plain text on disk.

The Worker receives encrypted listings, job descriptions, posting links, stages and match counts. Keep personal notes out of listing fields. Local notes stay local. To include printable résumé drafts with contact details for **both** users, change `"share_resumes": false` to `"share_resumes": true` in private/daily.json and publish again. Leave it false for local-only drafts.

## 7. Run the first paid search and enable mornings

When ready to pay for results, run once.

```sh
.venv/bin/python daily.py run
```

Reload your bookmarked site. Check the published time, search date, number added and any failed searches. Change a job's stage, save, then reload to verify. Hosted edits persist in a Durable Object and override future snapshots for that job. They do not sync back to your Mac. Use the hosted desk as your shared tracker. You decide when to apply on the employer site.

To authorize recurring searches and publication at **9 AM Mac local time**, run once.

```sh
.venv/bin/python daily.py schedule
```

The command prints the LaunchAgent path. The next morning reload the site and check `tail -60 private/daily.log`. An unchanged job count can mean all matches were duplicates. Check the date and failure count too.

## 8. Maintain or pause the desk

- **Missed a morning?** Run `.venv/bin/python daily.py run`. A local date marker prevents a second paid batch that day, even after a partial failure. Keep the marker files. Failed searches wait for the next day.
- **Upload failed?** Check Wrangler sign-in and run `.venv/bin/python daily.py publish`. This also publishes manual changes without searching. The last successful version stays online.
- **No results?** Check `treg balance`, `treg whoami`, and the preview. Broaden titles or locations. Saved jobs accumulate, including expired listings. Mark old ones Closed.
- **Revoke access** by replacing the corresponding code with a new random value from `openssl rand -hex 24` and publishing. Keep KEY unchanged.
- **Pause recurring charges** with the commands below. The hosted site stays up. To retire it, separately remove your Worker in Cloudflare after preserving any shared notes you need.

```sh
cd ~/my-search-desk
worker=$(.venv/bin/python -c 'import json; print(json.load(open("private/daily.json"))["worker"])')
launchctl bootout "gui/$(id -u)/local.$worker"
mv "$HOME/Library/LaunchAgents/local.$worker.plist" private/
```

Run the schedule command again to resume or after moving the folder. Keep the project out of cloud-synced folders. Never commit or upload private/ to GitHub.
