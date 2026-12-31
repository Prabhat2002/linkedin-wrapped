# LinkedIn Recap - Your professional year, uncovered

A privacy-first Streamlit app that turns **your own** LinkedIn data into a dark-navy / SAP-blue / gold dashboard,
a multi-page PDF and a portrait infographic: messages, posts, network, referrals, career, learning - plus
"things you might have missed" (conversations waiting on you, follow-ups you promised).

> Unofficial tool. Not affiliated with, endorsed by or sponsored by LinkedIn.

## The flow

1. **Page 1 - LinkedIn login.** Nothing else on the front page (no demo, no ZIP).
2. **Page 2 - what do you want to see?**
   - Duration at the top: calendar year, custom dates, last 30 / 90 / 180 days.
   - A prompt box ("what should the recap focus on?"). Leave it empty and the app analyses everything.
   - **Analyse** button.
3. **Dashboard** with all results, and a **PDF report that is ready to download** (plus an infographic PNG).

## Two ways to run it (and why)

| Mode | How LinkedIn data is read | What you get |
|---|---|---|
| **Local mode (recommended)** - `run_local.ps1` | A real Chrome window opens **on your computer**. *You* log in to LinkedIn yourself; the app never sees your password. Your messages are then read read-only. | Messages, conversations, response times, referral requests, "waiting on you". |
| **Hosted (Streamlit Cloud)** | "Sign in with LinkedIn" (OIDC) if configured, otherwise "Continue without signing in". Optional upload of your own LinkedIn data archive on page 2. | Name/photo from sign-in; everything else needs your archive (ZIP). |

Why not a hosted "enter your LinkedIn password" login? It would mean a public server collecting other people's
passwords and scraping their inboxes. That violates LinkedIn's terms, is a serious security risk, and LinkedIn blocks
datacenter IPs anyway. So browser login only exists locally, where the browser is yours.

Local mode reads **messages only**. Posts, connections, positions, skills etc. come from your LinkedIn data archive
(page 2, "Add your LinkedIn data archive").

Not available from LinkedIn at all (so never invented): post **impressions**, followers, profile views, search
appearances, and message **read/unread** state. You may type the first four in manually; they are labelled
"manually entered, not verified". Sections without data say so instead of guessing.

### Getting the archive (optional)
LinkedIn -> **Settings & Privacy -> Data privacy -> Get a copy of your data** -> *Want something in particular?* ->
tick Connections, Messages, Posts/Shares, Comments, Reactions, Positions, Skills, Certifications, Learning,
Invitations -> **Request archive**. You get an email with a ZIP (minutes to ~24 h). Upload it as-is.

## Run locally (Windows PowerShell)

Local mode (Chrome login + message reading):

```powershell
cd linkedin-wrapped
.\run_local.ps1          # creates a venv, installs requirements, starts http://localhost:8501
```

Requirements: Python 3.12 and Google Chrome. The Chrome profile (your login) is kept in
`~\.linkedin_recap\chrome-profile`; the sidebar button **Forget my LinkedIn login on this computer** deletes it.

Plain mode (no browser login):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml   # all values optional
streamlit run app.py
```

Demo with synthetic data: open `http://localhost:8501/?demo=1`.

Tests (synthetic data only): `pip install -r requirements-dev.txt && pytest -q`

## Configuration (env vars **or** Streamlit secrets - never in code)

| Name | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | optional | Enables the optional AI narrative (Groq). Without it the app uses a rule-based summary. |
| `LLM_BASE_URL` | optional | Default `https://api.groq.com/openai/v1`; any OpenAI-compatible endpoint works. |
| `LLM_MODEL` | optional | Default `openai/gpt-oss-120b`. |
| `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET` | optional | Enables "Sign in with LinkedIn" (hosted mode). |
| `LINKEDIN_REDIRECT_URI` | with the two above | Must **exactly** match a redirect URL in your LinkedIn app (incl. trailing `/`). |
| `LINKEDIN_RECAP_LOCAL` | set by `run_local.ps1` | `1` turns on local browser-login mode. |
| `LINKEDIN_RECAP_PROFILE` | optional | Custom Chrome profile folder for local mode. |
| `MAX_UPLOAD_MB`, `MAX_ZIP_UNCOMPRESSED_MB` | optional | Upload guards (defaults 200 / 600). |

Get a Groq key at <https://console.groq.com/keys>.

## LinkedIn Developer App (only for hosted "Sign in with LinkedIn")

1. <https://www.linkedin.com/developers/apps> -> **Create app** (needs a LinkedIn Company Page you administer).
2. **Products** -> request **Sign In with LinkedIn using OpenID Connect** (self-serve).
3. **Auth** -> copy Client ID / Secret and add the redirect URLs: `http://localhost:8501/` and `https://<your-app>.streamlit.app/`.
4. Scopes used: `openid profile email` only. The email is discarded; the access token is used once and dropped.
5. Messaging/analytics products are restricted to approved partners - they do not unlock inbox data.

## Deploy to Streamlit Community Cloud

1. <https://share.streamlit.io> -> **Create app** -> repo, branch `main`, main file `app.py`.
2. **Advanced settings** -> Python **3.12** -> paste your secrets (same keys as `secrets.toml.example`).
3. Deploy. Local-mode browser login is not available on the cloud (no Chrome window on your computer).

### Post-deployment checklist
- [ ] Page 1 loads with the sign-in / continue button (consent box ticked first).
- [ ] `?demo=1` -> page 2 -> Analyse -> dashboard -> all tabs render; the PDF is ready to download.
- [ ] Real archive (your own) -> counts look plausible; the referral list matches what you remember.
- [ ] Without `GROQ_API_KEY`: rule-based summary; with it: AI toggle, consent boxes, narrative flagged "AI".
- [ ] "Delete my data now" returns to page 1.
- [ ] Repo contains no `secrets.toml`, archives or generated reports (`git ls-files`).

## Privacy & security design

- Data lives only in the Streamlit **session** (server memory); no database. *Streamlit Community Cloud is shared
  infrastructure - this app cannot promise zero retention at the platform level.* Run locally for maximum privacy.
- No LinkedIn password or cookie is ever requested by the app. In local mode you type your password only into
  LinkedIn's own page inside your own Chrome. OAuth `state` is random, single-use, expires in 10 min and is checked
  **before** the code is used. Tokens are never stored or logged.
- No message content, tokens or keys are logged (a redacting log filter is a second line of defence).
- Archive ZIPs are read in memory only: size/ratio limits, `.csv` members only, paths ignored. Emails are dropped at parse time.
- AI is opt-in. By default only aggregate fact text goes to the LLM; redacted snippets need a second consent.
  The LLM's output is **fact-checked**: insights citing unknown facts, or numbers not computed from your data, are discarded.
- PDF/PNG hide contact names (initials) unless you opt in.
- Local mode reads your own inbox in your own browser, read-only. Automated reading may still be against LinkedIn's
  User Agreement - use it on your own account at your own discretion.

## Project layout

```
app.py                    entry point / stage router + OAuth callback
run_local.ps1             one-command local mode (venv + Chrome login)
config/settings.py        env/secrets-based settings, palette
auth/                     linkedin_oauth.py (OIDC + single-use state), token_manager.py
connectors/               linkedin_export.py, linkedin_api.py, data_normalizer.py, demo_data.py
local/                    linkedin_reader.py (Playwright, your own Chrome), parser.py
analysis/                 profile/content/networking/inbox/referral/career(+learning), discovery_engine.py,
                          custom_analysis.py, llm_client.py, report_orchestrator.py
reports/                  pdf_generator.py (ReportLab), infographic_generator.py (Pillow), imaging.py
ui/                       landing.py (page 1), onboarding.py (page 2), dashboard.py, local_login.py, connect.py
utils/                    validators.py, privacy.py, charts.py, helpers.py
tests/                    pytest suite (synthetic data only)
```

## Known limitations
- Referral / "missed" detection is keyword-based on message text (English plus common Hinglish). Treat it as a prompt to
  check, not a verdict; each thread's state is shown so you can verify it. "Submitted" is what *your own message* says;
  "Confirmed" means the chat mentions a confirmation - neither is checked against any employer portal.
- Local mode depends on LinkedIn's current page layout and may need updating when LinkedIn changes it.
- Message timestamps from local reading are in your computer's local time; archive timestamps are UTC.
