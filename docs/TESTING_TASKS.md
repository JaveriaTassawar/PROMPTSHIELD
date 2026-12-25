# Testing & Submission — Detailed Tasks (whole team)

> Part of the PromptShield FYP. The master plan is [`../tasks/MASTER_PLAN.md`](../tasks/MASTER_PLAN.md) — it owns task numbering, the dependency map, team roles, and the git workflow. **This file owns the testing detail**: the TC-01…TC-15 cases from the SRS/SDS Test Design table, and Tasks 93–101.
>
> Branch prefix for all work here: `test/`

---

## When this stage starts

This is the **one stage with no parallelism left** — it needs the ML, Backend, and Frontend tracks merged to `main`. Everything before it can run in parallel; this is the integration checkpoint.

## Test case reference (SRS/SDS Test Design)

| ID | Scenario | Expected result |
|---|---|---|
| TC-01 | Register with valid information | Account created, confirmation shown |
| TC-02 | Register with an existing email | "Email already exists" error |
| TC-03 | Login with valid credentials | Redirected to dashboard |
| TC-04 | Login with invalid credentials | Authentication error shown |
| TC-05 | Submit a safe prompt | Classified **Safe**, confidence displayed |
| TC-06 | Submit a direct jailbreak prompt | Classified **Direct Jailbreak** |
| TC-07 | Submit an indirect prompt injection | Classified **Indirect Injection** |
| TC-08 | System identifies attack sub-type | Correct sub-type displayed (one of the 8) |
| TC-09 | Request safe prompt suggestion | Safer alternative generated |
| TC-10 | Receive avatar guidance after detection | Explanation + recommendations shown |
| TC-11 | Access the simulation sandbox | Environment loads, accepts test prompts |
| TC-12 | Admin views dashboard analytics | Stats, attack counts, severity metrics correct |
| TC-13 | Detection results stored in DB | Analysis records saved |
| TC-14 | View learning progress | Completed modules and status accurate |
| TC-15 | Prompt analysis under normal load | Result within the expected response time |

**Prompt sourcing:** take TC-05/06/07/08 prompts from the **real-world held-out test set**, not the synthetic old CSV — and hand-pick them to avoid the explicit content present in the raw in-the-wild data (see [`../ml/TASKS.md`](../ml/TASKS.md) section 2e).

**Timing targets** (SRS §4.1): **<200 ms** core detection (TC-15 measures the endpoint, so allow for HTTP overhead on top), **<1 s** end-to-end.

---

## Tasks 93–101

Markers: ✅ done · 🔵 ready now · 🟡 in progress order · 🔴 needs a teammate's task first

✅ **Task 93** — TC-01, TC-02 — **done** (2026-12-07). **Both pass after 3 defects were fixed** — see [`TEST_RESULTS.md`](TEST_RESULTS.md). D-01: the register and login pages still showed "Mock … nothing was saved" success messages. D-02: TC-01's confirmation was never readable — the page jumped straight to the dashboard; the dashboard now shows "Your account has been created successfully". D-03: the duplicate message now reads exactly "Email already exists." as the SDS says. Added **Vitest + React Testing Library** to the frontend (`npm test`) for UI-level test cases, and `backend/tests/test_acceptance.py` with one test per TC. The TC-01 UI test was checked to **fail on the old code** and pass on the fix. 472 backend tests pass.

✅ **Task 94** — TC-03, TC-04 — **done** (2026-12-07). **Both pass, no defects.** TC-03: valid login is signed in and lands on the dashboard; a user sent to login from a protected page goes back to it. TC-04: wrong password shows "Incorrect email or password." and stays on the form; an unknown email gets the identical response (no account discovery); a deactivated account is told so. Results in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 95** — TC-05, TC-06, TC-07 — **done** (2026-12-07). **All pass on 14 real held-out prompts with the real model:** Safe 4/4, Direct Jailbreak 4/4, Indirect Injection 6/6 (two per vector). **D-04 fixed:** attack results showed no confidence or severity although the API returns both — now every result shows them. Prompts saved in `backend/tests/fixtures/tc05_tc07_prompts.json`; the real-model test runs when `PROMPTSHIELD_MODEL_PATH` is set and skips (with the reason) otherwise. Hand-written indirect prompts remain a known model limit (1/6, Task 80). Results and the prompt list in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 96** — TC-08, TC-09, TC-10 — **done** (2026-12-07). **All pass after 2 defects were fixed.** D-06 (**TC-09 failed first**): Get Safe Rewrite was permanently disabled although the backend has produced suggestions since Task 59 — now it reveals "How to ask this safely" on both attack results. D-05: the sub-type was shown as plainly as the main class and the `subtypeReliable` flag was ignored — now its own confidence and a low-reliability label are shown. TC-10: Aria's explanation and recommendations are shown after every detection, with a built-in fallback. Sub-type model accuracy quoted from Task 34 (checkpoint not on the test machine). Results in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 97** — TC-11, TC-12 — **done** (2026-12-07). **Both failed first and pass after 2 defects were fixed.** D-07 (TC-11): the sandbox's Test prompt box was disabled and `simulate-attack` took only scripted turns, although SDS 6.2 lists "Scenario ID, Prompt" — learners can now test their own prompt and see whether it was caught (never recorded or scored). D-08 (TC-12): no system-wide admin analytics and no severity metrics anywhere — added admin-only `GET /api/admin/analytics` with severity counts, shown on the Admin panel, and severity on users' Analytics. Results in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 98** — TC-13, TC-14, TC-15 — **done** (2026-12-07). **All pass; TC-15 failed first.** TC-13: every analysis stores prompt, result, sub-type, suggestion and guidance, and the prompt survives a model outage. TC-14: progress counts, statuses and XP match exactly, in the API and on the Learning Hub. **D-09 (TC-15):** under 5 concurrent users the slowest requests took 1.1–1.3 s because `analyze-prompt` held a SQLite write lock while the model ran — the prompt is now committed first; concurrent p95 fell to 232–291 ms, all requests under 1 s, model p95 under 83 ms. Re-runnable with `backend/scripts/tc15_load_test.py`. Results in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 99** — Fix failing cases — **done** (2026-12-07). Every test case already passed after Tasks 93–98, so this closed the open findings and re-ran everything. **D-10:** 11 known frontend dependency vulnerabilities fixed by a non-breaking `npm audit fix` (0 remain). **D-11:** `pip-audit` found `python-jose` (open advisory, no fix) and `ecdsa` — not exploitable as configured, but replaced with the maintained PyJWT, with new tests for `alg: none`, wrong secret and wrong algorithm. Final re-run: backend 515, frontend 26, ML 81 passing; load test p95 235 ms. Summary and defect log in [`TEST_RESULTS.md`](TEST_RESULTS.md).

✅ **Task 100** — Finalise `README.md` — **done** (2026-12-08). Rewritten for examiners as well as the team: project summary, the **real Task 31 figures** (99.11% accuracy, weighted F1 0.9911, macro F1 0.9756, per-class table, on 42,690 held-out real-world prompts), the 15/15 test result and measured response times, a link to [`ml/MODEL_CARD.md`](../ml/MODEL_CARD.md), quick start for backend, frontend and model (detail stays in `SETUP.md`), how to run every test suite, the real ML pipeline, and known limitations stated openly. Fixed stale content: team roles (the reassignment), the "2M-row" dataset line, the wrong model-card path, and an `evaluate.py` command missing its required arguments. Every command, path and link checked against the code.

✅ **Task 101** — Tag the release for submission — **done** (2026-12-26): tag `v1.0-fyp-submission` on commit `db93e75`, after a full re-run on `main` (results in `docs/TEST_RESULTS.md`).
