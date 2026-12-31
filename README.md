# Prompt Quality Observatory

A web app that scores sets of generated prompts and explains each problem. Seven synthetic domains:
retail banking, home broadband, enterprise cloud (B2B), FMCG groceries, healthcare, health insurance
and wealth management.

## Run on your computer (Python 3.10+)
Windows: double-click run.bat. Or:

    python -m venv .venv
    .venv/bin/python -m pip install -r requirements-dev.txt      (Windows: .venv\Scripts\python)
    .venv/bin/python app.py                                     then open http://127.0.0.1:8000

## The package and command line (no web app needed)
    pip install .                 (add [test], [web] or [model] for extras)
    pqs my_prompt_set.json
    pqs data/bank/dev/prompt_set.json --labels data/bank/dev/labels.json --out result.json

The input needs language, subject, personas and prompts. Intents and triggers are optional; without them
that check is reported as skipped. `--config` takes your own thresholds file (default:
src/pqs/thresholds.json, a copy of config/thresholds.json). `--replies` adds saved language-model replies.
See REPORT.md for results and limits.

## Deploy on Render
1. Put the contents of this folder in a GitHub repository (app.py at the top level).
2. In Render choose New > Web Service and connect the repository.
3. Build command `pip install -r requirements.txt`, start command `gunicorn app:app --timeout 90`, then deploy.

A Dockerfile is included for hosts that run containers. The app stores nothing on the server.
Anyone with the link can use it, including the holdout button.

## What is in the app
Map, scorecard, prompt explorer with CSV/JSON export, a free-text test bench, similarity and threshold calibration,
model review (contradiction and human-likeness), human ratings and agreement, domain browser,
threshold tuning, and upload of your own prompt_set.json (with labels.json if you have it).

The test bench takes any text, one prompt per line, and infers the topic, type, facts, goal, reason and gaps.
It gives a written review of each prompt (verdict, what to fix, style polish and details that suit the topic).
The review is rule-based: the web app calls no AI service and needs no key.

Uploaded sets use automatic rules unless the server sets
PQS_ALLOW_UPLOAD_RULES=1 (only do that for people you trust).

## Command line
    python -m pytest
    python run.py                 dev and spread sets, all domains
    python run.py holdout         final test: run once, do not tune afterwards

Optional offline report page: `python scripts/make_report.py dev`, then open report_dev.html.

## How far to trust the scores
The rules and the labelled data for each domain were written together, so results on these sets are
likely better than on real prompts. `python run.py dev --auto` shows what happens without hand-written rules.
The holdout sets for the newer domains were also written alongside their rules, so they are not an
independent test.

## Domains without hand-written rules
If a value has no rule, the checks build one from its own words plus a built-in list of everyday synonyms
(src/pqs/autorules.py). A study file can add its own with "synonyms": {"beginner": ["new to the gym"]}.
`python run.py dev --auto` ignores all hand-written rules, so you can see how well this works on its own.

## Add a domain
Copy scripts/domains/bank.json and bank.rows, edit them, run `python scripts/build_testset.py`.
A domain about companies can set "number": "employees" instead of age. Each domain file lists its personas, attributes, intents, triggers and the keyword rules used to
check them. Thresholds are in config/thresholds.json.

Similarity: the default method "lexical" compares words, not sentence embeddings, and needs no download. Method "model" uses sentence-transformers
(needs `pip install sentence-transformers` and access to huggingface.co).
All data is synthetic.

## Dashboard (optional, interactive)
    python run.py dev spread
    python scripts/make_dashboard.py dev
Then open dashboard_dev.html. One offline file; works for holdout too (run.py holdout, make_dashboard.py holdout).

## Language-model checks: contradiction and human-likeness (optional)
Set `gateway.mode` in config/thresholds.json. All data is synthetic.

**files** (works with any chat window, including the AI Passport Gateway chat; no API needed)
1. `python scripts/model_batches.py dev` writes model_batches/*.txt (planted-fault labels are not included).
2. Paste one file into the chat. Copy the JSON reply and save it: PowerShell `Get-Clipboard | Set-Content model_replies\r1.txt`, Mac `pbpaste > model_replies/r1.txt`.
3. Repeat for every batch file, set `"mode": "files"`, then `python run.py dev`. Use every batch, or the contradiction score is incomplete.

**api** (only if the gateway has an OpenAI-style endpoint): fill in base_url and model, put the key in the environment variable named by api_key_env (never in a file), set `"mode": "api"`. If a call fails, those two checks are skipped and reported.

## Human ratings
    python scripts/make_rating_sheet.py dev 20     give raters human_ratings/rating_sheet.csv and INSTRUCTIONS.txt only
    (each rater saves human_ratings/rater_<name>.csv)
    python scripts/compare_ratings.py              agreement between raters, and model against humans
