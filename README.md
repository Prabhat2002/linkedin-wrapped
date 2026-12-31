# LinkedIn Wrapped â€” Your professional year, uncovered

A privacy-first Streamlit app that turns **your own** LinkedIn data into a dark-navy / SAP-blue / gold dashboard,
a multi-page PDF and a portrait infographic: messages, posts, network, referrals, career, learning â€” plus
"things you might have missed" (conversations waiting on you, follow-ups you promised).

> Unofficial tool. Not affiliated with, endorsed by or sponsored by LinkedIn.

## What works â€” and what honestly doesn't

| Data source | What you get |
|---|---|
| **LinkedIn data export (ZIP/CSV)** â€” recommended | Everything below. Works immediately, no LinkedIn approval needed. |
| **Sign in with LinkedIn (OIDC)** | Name + profile photo only. LinkedIn's public API does **not** expose messages, posts, analytics, connections or referrals. |
| **Combined** | Sign in first (photo/name), then upload the export; rows are de-duplicated. |
| **Demo** | Synthetic, clearly-labelled fictional person. |

Not in LinkedIn's export (so never invented): post **impressions**, followers, profile views, search appearances, and
message **read/unread** state. You may type the first four in manually; they are labelled "manually entered, not verified".
Sections without data show: *"Not accessible through your current LinkedIn permissions. Upload the relevant LinkedIn data export to analyse this section."*

### Getting your export
LinkedIn â†’ **Settings & Privacy â†’ Data privacy â†’ Get a copy of your data** â†’ pick *Want something in particular?* â†’
tick Connections, Messages, Posts/Shares, Comments, Reactions, Positions, Skills, Certifications, Learning, Invitations â†’
**Request archive**. You get an email with a ZIP (minutes to ~24 h). Upload the ZIP as-is.

## Run locally (Windows PowerShell)

```powershell
cd linkedin-wrapped
py -3.12 -m venv .venv            # or: python -m venv .venv  (keep the venv OUTSIDE OneDrive if you can)
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml   # then edit (all values optional)
streamlit run app.py              # http://localhost:8501
```

macOS/Linux: `python3.12 -m venv .venv && source .venv/bin/activate`, the rest is identical.

Tests (synthetic data only): `pip install -r requirements-dev.txt && pytest -q`

## Configuration (env vars **or** Streamlit secrets â€” never in code)

| Name | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | optional | Enables the optional AI narrative (Groq). Without it the app uses a rule-based summary. |
| `LLM_BASE_URL` | optional | Default `https://api.groq.com/openai/v1`; any OpenAI-compatible endpoint works. |
| `LLM_MODEL` | optional | Default `openai/gpt-oss-120b`. |
| `LINKEDIN_CLIENT_ID` / `LINKEDIN_CLIENT_SECRET` | optional | Enables "Sign in with LinkedIn". |
| `LINKEDIN_REDIRECT_URI` | with the two above | Must **exactly** match a redirect URL in your LinkedIn app (incl. trailing `/`). |
| `MAX_UPLOAD_MB`, `MAX_ZIP_UNCOMPRESSED_MB` | optional | Upload guards (defaults 200 / 600). |

Get a Groq key at <https://console.groq.com/keys>.

## LinkedIn Developer App (only if you want sign-in)

1. <https://www.linkedin.com/developers/apps> â†’ **Create app** (needs a LinkedIn Company Page to associate).
2. **Products** tab â†’ request **Sign In with LinkedIn using OpenID Connect** (self-serve, usually instant).
3. **Auth** tab â†’ copy Client ID / Client Secret â†’ add **Authorized redirect URLs**:
   `http://localhost:8501/` (local) and `https://<your-app>.streamlit.app/` (cloud).
4. Scopes used: `openid profile email` only. The email is discarded; the access token is used once and dropped.
5. Do **not** apply for Messaging/analytics products expecting them to unlock inbox data â€” they are restricted to approved partners.

## Deploy to Streamlit Community Cloud

```powershell
cd linkedin-wrapped
git init -b main
git add .
git status                       # confirm: no secrets.toml, no exports, no PDFs
git commit -m "LinkedIn Wrapped"
# create an EMPTY repo on github.com (no README), then:
git remote add origin https://github.com/<you>/linkedin-wrapped.git
git push -u origin main
```

1. <https://share.streamlit.io> â†’ **Create app** â†’ pick the repo, branch `main`, main file `app.py`.
2. **Advanced settings** â†’ Python **3.12** â†’ paste your secrets (same keys as `secrets.toml.example`).
3. Deploy. Copy the final URL, add it (with trailing `/`) to the LinkedIn app's redirect URLs, and set
   `LINKEDIN_REDIRECT_URI` to it. Reboot the app.

### Post-deployment checklist
- [ ] Landing page loads; "Get started" is disabled until the consent box is ticked.
- [ ] Demo mode â†’ options â†’ dashboard â†’ all tabs render; PDF and PNG download and open.
- [ ] Upload a real export (your own) â†’ counts look plausible; referral list matches what you remember.
- [ ] Without `GROQ_API_KEY`: rule-based summary; with it: AI toggle appears, consent boxes required, narrative flagged "AI".
- [ ] Sign-in: complete the flow; URL has no `?code=`/`?state=` afterwards; wrong/replayed state shows an error.
- [ ] "Delete my data now" returns to the landing page.
- [ ] Repo contains no `secrets.toml`, exports or generated reports (`git ls-files`).

## Privacy & security design

- Data lives only in the Streamlit **session** (server memory); no database, no files written. *Streamlit Community Cloud is shared
  infrastructure â€” this app cannot promise zero retention at the platform level.* Run locally for maximum privacy.
- No LinkedIn password/cookie is ever requested. OAuth `state` is random, single-use, expires in 10 min and is checked **before** the code is used. Tokens are never stored or logged.
- No message content, tokens or keys are logged (a redacting log filter is a second line of defence).
- Export ZIPs are read in memory only: size/ratio limits, `.csv` members only, paths ignored. Emails in `Connections.csv` are dropped at parse time.
- AI is opt-in. By default only aggregate fact text goes to the LLM; redacted snippets need a second consent. The LLM's output is **fact-checked**:
  insights citing unknown facts, or containing numbers not computed from your data, are discarded.
- PDF/PNG hide contact names (initials) unless you opt in.
- Scraping LinkedIn violates its User Agreement â€” this app deliberately uses only the official export and official OAuth.

## Project layout

```
app.py                    entry point / stage router + OAuth callback
config/settings.py        env/secrets-based settings, palette
auth/                     linkedin_oauth.py (OIDC + single-use state), token_manager.py (ephemeral token)
connectors/               linkedin_export.py, linkedin_api.py, data_normalizer.py, demo_data.py
analysis/                 profile/content/networking/inbox/referral/career(+learning) analysis,
                          discovery_engine.py (facts â†’ grounded narrative, "missed" items),
                          custom_analysis.py, llm_client.py, report_orchestrator.py
reports/                  pdf_generator.py (ReportLab), infographic_generator.py (Pillow), imaging.py
ui/                       landing.py, onboarding.py, dashboard.py, components.py
utils/                    validators.py, privacy.py, charts.py, helpers.py
tests/                    pytest suite (synthetic data only)
```

## Known limitations
- Referral/â€œmissedâ€ detection is keyword-based on message text (English). Treat it as a prompt to check, not a verdict; every thread's
  state is shown so you can verify it. "Confirmed" means the chat mentions a confirmation â€” it is not checked against any employer portal.
- Message timestamps are as exported (UTC).
- Streamlit's OAuth redirect starts a fresh session, so the combined flow is: sign in first, then upload your export.
