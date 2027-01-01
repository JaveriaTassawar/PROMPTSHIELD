# Rebuilding the Vercel deployments

For this release, follow [DEPLOY_STEPS.md](../DEPLOY_STEPS.md). This page explains the packaging in more detail.

Run these local packaging commands from the root of a reviewed Git checkout with Python 3.13 and Git. Each prints a fresh temporary **project parent**. The script copies current tracked app and frontend sources, plus named configuration and verification files. Review changes before running. Required configuration, baseline, verification scripts and manifest-listed ML modules are read directly from disk, including before their first commit. Missing required files stop packaging.

For non-ignored untracked files under `backend/app`, `frontend/src` or `frontend/public`, packaging stops and lists the paths. Review each file and repeat `--include-source <repo-relative-path>` for each approved addition. Only supported source or asset types are accepted. This option does not change the Git index. Include required additions in the reviewed commit so a fresh checkout can reproduce the package.

```powershell
$apiStage = python -B phase5/stage.py backend
$webStage = python -B phase5/stage.py frontend
```

Keep these directories separate. The existing Vercel projects expect the backend/ or frontend/ subdirectory below the CLI working directory. Always use a fresh stage. A raw repository upload omits the generated runtime layout or may include unrelated files. Do not upload a previously built directory.

## Backend

Use the existing promptshield-api project in faiqaabid422-4132s-projects. Keep Fluid Compute enabled. Retain the Production settings described in ENVIRONMENT.md and the private Blob connection. Set the local PS_BLOB_STORE_ID variable to the store ID for promptshield-ck28371 before the deployment command. The ID is not the access token. Do not put the Blob token in the checkout, CLI arguments or frontend.

Run only for an authorized release. Check the current aliases and record their deployment IDs for rollback first.

```powershell
$team = 'faiqaabid422-4132s-projects'
if (!$env:PS_BLOB_STORE_ID) { throw 'Missing private store ID' }
Set-Location -LiteralPath $apiStage
vercel link --project promptshield-api --scope $team --yes
if ($LASTEXITCODE) { throw 'Link failed' }
vercel deploy --prod --skip-domain --force --scope $team --build-env "PS_BLOB_STORE_ID=$env:PS_BLOB_STORE_ID" --build-env VERCEL_SUPPORT_LARGE_FUNCTIONS=1
```

The build hook runs after CPU dependency installation. It downloads only the four run03 artifacts over authenticated HTTPS, checks exact lengths and SHA-256, and runs Phase 5 with an isolated environment and a disabled database URL. The startup marker is generated only after the benchmark and package size gates succeed. The normal repository checkout has no marker. The packaged entry point sets the checkpoint path and enables ML for a verified build, even if an old demo flag is false. It also turns the harmful-content rules on, unless HARMFUL_CONTENT_ENABLED is set to false, and keeps the optional harmful-content model off.

Check all seven raw and final results, finite numeric differences up to 1e-6 absolute, exact labels and decision sources, peak benchmark RSS below 2,000,000,000 bytes and installed app size below 5,000,000,000 bytes. These are build measurements. Verify actual runtime separately. Review the Vercel build logs, confirm the public alias is unchanged and sign in normally to the candidate. Check /health, PostgreSQL availability and an authorized Student POST to /api/classify using the direct case in phase2/baseline.json. Require model as the decision source. Authenticated requests can update last_seen_at. Never log credentials or access tokens.

Promote only the verified deployment ID from the linked backend stage with `vercel promote <deployment-id> --scope $team`. Verify public health, frontend CORS, unauthenticated 401 and authenticated inference. Restore the previous backend ID on failure.

## Frontend

Use the existing promptshield project with VITE_API_URL set to https://promptshield-api-lemon.vercel.app and VITE_ML_AVAILABLE set to true in Production. Both values are public build inputs. After the backend is verified, build from source.

```powershell
Set-Location -LiteralPath $webStage
vercel link --project promptshield --scope $team --yes
if ($LASTEXITCODE) { throw 'Link failed' }
vercel deploy --prod --force --scope $team --build-env VITE_ML_AVAILABLE=true
```

Verify https://promptshield-fyp.vercel.app, its JavaScript and API origin, Analyzer prompt input and Simulation Lab controls. Any failed frontend build or nonzero verification result requires restoring the previous frontend deployment if its alias changed. Confirm the alias after rollback. The website address and poster QR stay the same.

No build command runs migrations, seeds data, retrains the model or uploads weights. Direct runtime pins and frontend package-lock.json are included. Python transitive dependencies are resolved during the build.
