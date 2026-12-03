# Resolution Progress Tracker

Goal: resolve the issues identified in the ReadnWin codebase review, in phases,
with local verification against Dockerized PostgreSQL + Redis.

Environment:
- PostgreSQL: docker compose `postgres` -> host `127.0.0.1:5433` (db `readnwin`)
- Redis: docker compose `redis` -> host `127.0.0.1:6380`
- Backend venv: `.venv` (Python 3.11 via uv)
- Frontend: Vite on :3000, backend on :8000

## Phase 0 — Local infra + baseline
- [x] Create `docker-compose.yml` (Postgres 16 + Redis 7, healthchecks)
- [ ] Start containers and verify health
- [ ] Create Python 3.11 venv and install backend requirements
- [ ] Create `readnwin-backend/.env` for local Docker services
- [ ] Boot backend, verify `/health` and table creation
- [ ] Add baseline smoke test harness (pytest)
- [ ] Run frontend `npm ci` + `npm run build` baseline

## Phase 1 — Correctness & security bugs (low risk)
- [ ] Replace deprecated `@app.on_event` with lifespan handlers
- [ ] Gate `test_simple`, `debug_storage`, `testing` routers to non-production
- [ ] Fix frontend `ProtectedRoute` Rules-of-Hooks violation
- [ ] Fix backend Flutterwave callback URL (`NEXT_PUBLIC_API_URL` -> app URL)
- [ ] Remove stray empty `readnwin.db`
- [ ] Fix Pydantic v2 deprecated `.dict()` in error handlers
- [ ] Make CORS origins configurable and production-safe

## Phase 2 — Schema management (Alembic)
- [ ] Configure Alembic env to use `settings.database_url` + app metadata
- [ ] Generate baseline initial migration
- [ ] Add `AUTO_CREATE_TABLES` flag; default off in production
- [ ] Verify fresh DB `alembic upgrade head` produces all tables
- [ ] Verify app boots against migrated DB

## Phase 3 — Dead/duplicate code consolidation
- [ ] Remove `routers/admin_original.py` (unreferenced)
- [ ] Document/trim overlapping enhanced vs base routers
- [ ] Find and remove other unreferenced modules
- [ ] Ensure no import references break (compileall + boot)

## Phase 4 — Validation/API consistency
- [ ] Introduce shared response/error helpers consistently
- [ ] Add request/response schemas for core write endpoints
- [ ] Replace raw dict returns where it affects contract safety
- [ ] Verify OpenAPI generation succeeds

## Phase 5 — Security audit & hardening
- [ ] Audit admin-prefixed routes for missing auth/role guards
- [ ] Add automated route-permission test
- [ ] Verify upload path/MIME validation on active routers
- [ ] Verify token blacklist, CSRF, rate-limit behavior
- [ ] Harden production defaults (secrets, docs, CORS, debug)

## Phase 6 — Frontend hygiene
- [ ] Fix auth hook/route guard issues
- [ ] Align env variable names and production API URL
- [ ] Run build and fix build/lint errors
- [ ] Smoke-check key pages against local backend

## Phase 7 — Verification
- [ ] Full backend test suite passes
- [ ] Frontend build passes
- [ ] End-to-end smoke: register/login -> list books -> cart -> checkout
- [ ] Admin smoke: seed admin -> login -> admin stats/books/orders
- [ ] Final summary + residual risks
