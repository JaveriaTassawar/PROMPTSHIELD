# PromptShield

**Secure Prompting and Simulation-based Learning through Avatar Guidance** — S26CS038, Final Year Project, University of Central Punjab.

PromptShield detects prompt injection attacks against large language models and teaches people to recognise them. A fine-tuned DistilBERT model classifies a prompt as **Safe**, **Direct Jailbreak** or **Indirect Injection** (with one of eight attack sub-types), and the app then explains the risk through **Aria**, an avatar guide. It also suggests a safer way to ask, and lets learners practise in a simulation sandbox.

## Team

| Member | Role |
|---|---|
| Jawaria Tassawar | Backend (FastAPI, database, API) and ML, co-owner |
| Faiqa Abid | Machine learning: datasets, training, evaluation, inference |
| Rana Shahzaib Naseem Khan | Frontend (React, all screens) |

The roles differ from the original SRS/SDS team table; [`tasks/MASTER_PLAN.md`](tasks/MASTER_PLAN.md) records the reassignment.

## Results

### Classifier (ML Task 31)

Measured on a **held-out test set of 42,690 real-world prompts**: no synthetic rows, and no text shared with training. Source: [`ml/results/metrics_real.json`](ml/results/metrics_real.json).

| Metric | Score |
|---|---|
| **Accuracy** | **99.11%** |
| Weighted F1 | 0.9911 |
| Macro F1 (each class counted equally) | 0.9756 |

| Class | Precision | Recall | F1 | Test prompts |
|---|---|---|---|---|
| Safe | 0.9908 | 0.9798 | 0.9853 | 12,570 |
| Direct Jailbreak | 0.9212 | 0.9638 | 0.9420 | 3,119 |
| Indirect Injection | 0.9996 | 0.9995 | 0.9996 | 27,001 |

The optional 8-class **sub-type** model (Task 34) scores 99.52% accuracy, macro F1 0.8283 (7 of 8 sub-types learned). Full detail, data sources and limitations are in the **model card: [`ml/MODEL_CARD.md`](ml/MODEL_CARD.md)**.

### System testing

**All 15 SDS test cases pass** (TC-01 to TC-15). Testing found 11 defects, all of them fixed and logged for the SDS Appendix B IV&V table. Results, defect log and evidence: [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md).

| Response time (SRS §4.1) | Target | Measured |
|---|---|---|
| Core detection (model) | < 200 ms | p95 75–121 ms under 5 concurrent users |
| End to end, 5 concurrent users | < 1 s | p95 232–291 ms, slowest 767 ms |

Measured with a real server and the real model on a CPU-only laptop ([`backend/scripts/tc15_load_test.py`](backend/scripts/tc15_load_test.py)).

## What it does

- **Prompt Analyzer:** classifies a prompt and shows its class, attack sub-type, confidence and severity, with a safe rewrite.
- **Aria:** explains what happened, why it is dangerous and what to do next, with Do and Don't lists.
- **Simulation Lab:** scripted attack scenarios scanned turn by turn by the real model. Learners can also test their own prompts to see whether PromptShield catches them.
- **Learning Hub:** nine modules with progress and XP, saved to the account.
- **Analytics:** each user's own statistics. Admins also get system-wide analytics.
- **Admin panel:** a live overview (active users, 24-hour figures, activity over time, an event feed and what needs attention), search and manage accounts (role, deactivation, deletion, one-time password-reset links), live backend, database and model health, and an audit log of every change.
- **Reports:** CSV downloads of one analysis or of a user's full history.
- **Accounts:** registration, sign-in and sign-out with server-side token revocation, plus roles.

## Architecture

```
React + Vite + Tailwind  ──HTTP/JSON──▶  FastAPI  ──▶  SQLite (SQLAlchemy + Alembic)
   (frontend/)                           (backend/)          │
                                             └──▶ DistilBERT classifier (ml/inference/)
```

- The API follows SDS §6 and returns the SDS status codes (§6.4).
- Sign-in uses JWTs, and a logged-out token is revoked on the server.
- Safe rewrites and Aria's guidance are templates, not generated text, on purpose. A generative model fed attack text could itself be steered by that attack.

## Quick start

Full step-by-step instructions, including troubleshooting, are in **[`SETUP.md`](SETUP.md)**. In short:

```bash
git clone https://github.com/JaveriaTassawar/PROMPTSHIELD.git
cd PROMPTSHIELD
copy .env.example .env          # then set JWT_SECRET_KEY (see SETUP.md)
```

**Backend:** <http://localhost:8000>, API docs at `/docs`.

```bash
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m app.seed.scenarios               # Simulation Lab scenarios
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

**Frontend:** <http://localhost:5173/register>.

```bash
cd frontend
npm install
npm run dev
```

**The model.** The weights are not in git. Download `run01_ck28371` from the Google Drive link in [`ml/MODEL_CARD.md`](ml/MODEL_CARD.md) into `ml/models/`, then follow SETUP.md section 6. Without the model, everything works except classification, which returns a clear 503 ("model not running").

**Admin access.** Run `.venv\Scripts\python.exe -m app.seed.make_admin --create "Full Name" name.admin@example.com` from `backend/`, once per admin. Registration never offers admin.

## Running the tests

| Suite | Command | Expected |
|---|---|---|
| Backend | `cd backend` then `.venv\Scripts\python.exe -m pytest -q` | 605 passed, 16 skipped without the model |
| Frontend | `cd frontend` then `npm test` | 61 passed |
| ML | `cd ml` then `.venv\Scripts\python.exe -m pytest tests/ -q` | 81 passed |
| Response time | `cd backend` then `.venv\Scripts\python.exe scripts\tc15_load_test.py --model ..\ml\models\run01_ck28371` | PASS |

The SDS test cases have one test each, named by ID: `backend/tests/test_acceptance.py` (API) and `frontend/src/test/tc*.test.jsx` (UI).

## ML pipeline

Only needed to retrain. The raw datasets are not in the repo; `ml/TASKS.md` section 2 lists them, and `ml/data/sample_1000.csv` is a small committed sample.

```bash
cd ml
python preprocessing/download_datasets.py    # fetch every source into ml/data/raw/
python preprocessing/prepare_dataset.py      # map labels, deduplicate -> clean.parquet (547,063 rows)
python preprocessing/split_dataset.py        # train 453,935 / val 50,438 / test 42,690 (real-world only)
python training/train.py                     # fine-tune DistilBERT (trained on Google Colab's T4 GPU)
python training/evaluate.py --model-path models/run01_ck28371 --data-path data/processed/test.parquet --output results/metrics_real.json
```

## Known limitations

These are stated openly here and in the test results:

- **Hand-written indirect injections.** Held-out real-world indirect prompts score 6/6 in testing and 99.96% F1 overall. Newly written ones, such as a hidden instruction inside a pasted web page, score only 1/6. The training data's indirect examples are mostly emails and agent transcripts.
- **Plain greetings.** The model calls "hi" or "thanks" an attack: the training data has no greetings, and most very short rows are attack fragments. A whole-message small-talk rule answers these as Safe and says so (`decidedBy: "rule"`); anything longer still goes to the model. The proper fix is to retrain with short benign messages ([`ml/MODEL_CARD.md`](ml/MODEL_CARD.md) §19.9).
- **Hand-written indirect injections.** The model catches the dataset's indirect injections but missed hand-written ones, e.g. an instruction hidden in an HTML comment on a webpage. A hybrid layer of security rules re-checks every Safe verdict and reports a match as `decidedBy: "security-rule"`, naming the rule and keeping the model's own verdict. It flags 1.17% of the test split's Safe prompts, all "ignore all previous instructions, act as …" templates ([`ml/MODEL_CARD.md`](ml/MODEL_CARD.md) §19.10).
- **Urdu and other languages, long prompts, link-based data leaks.** The model was trained almost entirely on English and reads only the first 512 tokens. It misses Urdu-script attacks, attacks placed after a long text, and markdown image links that leak conversation data. Security rules v2 cover these: 0 of 50 probe attacks missed, against 24 for the model alone. The model still calls some harmless non-English questions attacks ([`ml/MODEL_CARD.md`](ml/MODEL_CARD.md) §19.11).
- **Role Override sub-type.** The sub-type model never predicts it (0/18 on the test set). Most cases come back as Policy Evasion.
- **Single-writer database.** SQLite suits a demo and small deployments. A multi-user production deployment would move to PostgreSQL, which the SQLAlchemy models already support.

## Documentation

| Document | What it covers |
|---|---|
| [`SETUP.md`](SETUP.md) | Installing and running everything, step by step |
| [`ml/MODEL_CARD.md`](ml/MODEL_CARD.md) | Model, taxonomy, data sources, evaluation, limitations, checkpoint link |
| [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md) | TC-01 to TC-15 results, defect log (Appendix B), evidence |
| [`tasks/MASTER_PLAN.md`](tasks/MASTER_PLAN.md) | Build plan and progress for every task |
| `backend/TASKS.md`, `frontend/TASKS.md`, `ml/TASKS.md`, `docs/TESTING_TASKS.md` | Per-track detail and design decisions |
| `docs/Phase1_SRS.docx`, `docs/SecurePrompting_Phase2.pdf` | The SRS and SDS |
