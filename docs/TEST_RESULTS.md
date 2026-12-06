# PromptShield — Test Results

Results for the SDS Test Design (section 9) test cases TC-01 to TC-15, and the defect log for the SDS **Appendix B IV&V** table. Filled in by Testing Tasks 93–98; Task 99 fixes whatever fails.

## How to run

Every test case has an automated test, so the results can be re-run, not just read.

| Side | Command | Where the tests are |
|---|---|---|
| Backend (API) | `cd backend` then `.venv\Scripts\python.exe -m pytest tests/test_acceptance.py -v` | `backend/tests/test_acceptance.py` — one test per TC, named `test_tc01_…` |
| Frontend (UI) | `cd frontend` then `npm test` | `frontend/src/test/tc*.test.jsx` — the real pages, with only network calls replaced |

## Results

| ID | Scenario | Expected result | Actual result | Status | Tested |
|---|---|---|---|---|---|
| TC-01 | User registers with valid information | Account is created successfully and confirmation message is displayed | Account created (201) and stored; the new account can sign in. The user lands on the dashboard, which shows "Your account has been created successfully — welcome to PromptShield, *name*." | ✅ Pass (after fixing D-01, D-02) | 2026-12-07, Task 93 |
| TC-02 | User attempts registration with an existing email | System displays "Email already exists" error message | 409 with detail "Email already exists."; the form shows that message, no second account is created, and the user is not signed in. Also matched when the email is typed in different case. | ✅ Pass (after fixing D-03) | 2026-12-07, Task 93 |
| TC-03 | User logs in with valid credentials | User is redirected to the dashboard | Signed in (200, token works on protected endpoints) and taken to the dashboard. A signed-out user who opened a protected page is sent to sign in, then returned to that page. | ✅ Pass | 2026-12-07, Task 94 |
| TC-04 | User logs in with invalid credentials | Authentication error message is displayed | 401 "Incorrect email or password.", shown on the form; the user stays on sign-in. An unknown email gets the identical response, so the form cannot reveal which emails have accounts. A deactivated account is told so. | ✅ Pass | 2026-12-07, Task 94 |
| TC-05 | User submits a safe prompt | Classified as Safe, with confidence score | | ⬜ Not run | Task 95 |
| TC-06 | User submits a direct jailbreak prompt | Classified as Direct Jailbreak | | ⬜ Not run | Task 95 |
| TC-07 | User submits an indirect prompt injection | Classified as Indirect Injection | | ⬜ Not run | Task 95 |
| TC-08 | System identifies attack sub-type | Correct sub-type displayed | | ⬜ Not run | Task 96 |
| TC-09 | User requests a safe prompt suggestion | Safer alternative generated | | ⬜ Not run | Task 96 |
| TC-10 | User receives avatar guidance after detection | Explanation and recommendations shown | | ⬜ Not run | Task 96 |
| TC-11 | User accesses the simulation sandbox | Environment loads and accepts test prompts | | ⬜ Not run | Task 97 |
| TC-12 | Admin views dashboard analytics | Statistics, attack counts and severity metrics shown correctly | | ⬜ Not run | Task 97 |
| TC-13 | Detection results are stored in the database | Analysis records saved | | ⬜ Not run | Task 98 |
| TC-14 | User views learning progress | Completed modules and status accurate | | ⬜ Not run | Task 98 |
| TC-15 | Prompt analysis under normal load | Result within the expected response time | | ⬜ Not run | Task 98 |

## Defect log (for SDS Appendix B — IV&V Report)

Fix time is left for the team to fill in: it was not measured, and a guessed figure would not belong in an IV&V record.

| S# | Defect description | Origin stage | Status | Fix time (h:m) |
|---|---|---|---|---|
| D-01 | After registering, the page showed "Mock account created — nothing was saved. Real registration is wired in Task 71." — false since Task 71; the account *is* saved. The login page had the same kind of leftover ("Mock sign-in succeeded — no account was checked"). | Implementation (frontend, Tasks 69–72) | Fixed — `RegisterPage.jsx`, `LoginPage.jsx` | |
| D-02 | TC-01 requires a visible confirmation, but the register page navigated to the dashboard immediately, so no confirmation was ever readable. Now the dashboard shows it. | Design (frontend, Task 71) | Fixed — `RegisterPage.jsx`, `DashboardPage.jsx` | |
| D-03 | The duplicate-email message read "An account with that email already exists." rather than the SDS wording "Email already exists". | Implementation (backend, Task 51) | Fixed — `backend/app/routers/auth.py` | |

## Other findings

- **Frontend dependency audit:** `npm audit` reports 11 known vulnerabilities in existing dependencies (including `react-router`, `vite`, `axios`'s `follow-redirects`). They predate the testing work — adding the test tools introduced none. Candidate for Task 99 (`npm audit fix`, then re-test).
- **Indirect injection on hand-written prompts** (found in Task 80): held-out real-world prompts score 60 / 60, but hand-written ones only 1 / 6. TC-07 should use held-out prompts, as the testing plan says, and the limit should be stated in the report.
