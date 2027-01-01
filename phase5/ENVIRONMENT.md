# PROMPTSHIELD Deployment Environment

## Deployment structure

- Frontend project root is frontend/
- Backend project root is backend/
- Frontend framework is React with Vite.
- Backend framework is FastAPI.
- Backend Python runtime is 3.13.
- Database provider is Neon PostgreSQL.

## Frontend environment variables

| Variable | Required | Purpose |
|---|---|---|
| VITE_ML_AVAILABLE | Yes | Set to true for the verified ML interface |
| VITE_API_URL | Yes | Public HTTPS origin of the backend |

VITE_API_URL must contain the backend origin without an API path.

Never place database credentials, JWT signing secrets or private
model-storage credentials in frontend environment variables.

## Backend environment variables

| Variable | Required | Purpose |
|---|---|---|
| ENVIRONMENT | Yes | Set to production for deployed environments |
| APPROVED_NEON_HOST | Yes | Exact approved pooled host, without credentials |
| DATABASE_URL | Yes | Approved Neon pooled PostgreSQL connection |
| JWT_SECRET_KEY | Yes | Stable cryptographically random signing secret |
| JWT_ALGORITHM | Yes | HS256 |
| JWT_EXPIRE_MINUTES | Yes | 60 |
| CORS_ORIGINS | Yes | Comma-separated approved frontend origins |
| PROMPTSHIELD_SKIP_DOTENV | Yes | Set to 1 to disable local dotenv loading |

## Model environment variables

| Variable | Required | Purpose |
|---|---|---|
| PROMPTSHIELD_MODEL_PATH | Full ML deployment | Packaged original checkpoint directory |
| PROMPTSHIELD_SUBTYPE_MODEL_PATH | Optional | Approved subtype checkpoint directory |
| HARMFUL_CONTENT_ENABLED | Optional | Harmful-content rules. On in the live package unless set to false |
| HARMFUL_MODEL_ENABLED | Not used live | Optional harmful-content model. The live package keeps it off |
| OMP_NUM_THREADS | Benchmark | CPU thread limit |
| MKL_NUM_THREADS | Benchmark | CPU thread limit |
| TOKENIZERS_PARALLELISM | Benchmark | Tokenizer parallelism control |

Leave PROMPTSHIELD_SUBTYPE_MODEL_PATH unset until a subtype
checkpoint is separately approved and verified.

The original primary model weights must remain unchanged.

## Private build configuration

| Variable | Purpose |
|---|---|
| VERCEL_SUPPORT_LARGE_FUNCTIONS | Set to 1 during the Production build |
| PS_BLOB_STORE_ID | Store identifier for the existing private checkpoint store |
| BLOB_READ_WRITE_TOKEN | Injected by the backend Production Blob connection only |
| PROMPTSHIELD_ML_ENABLED | Enabled by the verified build marker in the packaged entry point |

See [the release procedure](DEPLOYMENT.md). Never pass a storage token in a CLI argument.

## Database security

- Use the approved testing branch for preview verification.
- Use a pooled PostgreSQL connection for application traffic.
- Require TLS certificate and hostname verification.
- Use the SQLAlchemy psycopg driver.
- Keep migration connections separate from application connections.
- Do not run migrations during application startup or deployment.
- Do not automatically seed scenarios or create administrator accounts.
- Do not configure SQLite for deployed environments.
- Do not expose production credentials to preview deployments.

## Authentication security

- Generate the JWT signing secret from at least 32 random bytes.
- Keep the signing secret stable across serverless instances.
- Use separate secrets for preview and production environments.
- Never store signing secrets in application source files.
- Never expose signing secrets through VITE_ variables.
- Preserve token expiration and revocation behavior.

## CORS

- Set explicit approved HTTPS frontend origins.
- Exclude localhost from deployed environments.
- Do not use wildcard origins.
- Do not authorize every vercel.app subdomain.
- Verify browser preflight requests and authorization headers.

## Model integrity

- Verify checkpoint files against the SHA-256 digests in phase5/model-manifest.json (run03).
- Preserve the original tokenizer and model weights.
- Preserve classification labels and confidence calculations.
- Verify all Phase 2 prediction reference cases.
- phase2/baseline.json holds the run03 answers. The original run01 answers are kept in phase2/baseline-run01.json.
- Keep model artifacts outside public frontend directories.

## Deployment approval

Deployment, dependency installation, model transfer and cloud
resource creation require separate approval.

No actual secret values belong in this document.
