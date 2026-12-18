# PayLink Local Deployment

## Requirements
- Docker Desktop with Docker Compose v2.
- Git.
- PowerShell 7 (Windows runner) for the helper scripts.

## First run
1. Copy `.env.example` to `.env` if you want to override the development settings.
2. Create the local data folder: `New-Item -ItemType Directory -Force data`.
3. Start the complete stack: `docker compose up -d --build`.
4. Check services: `docker compose ps`.
5. Open the API documentation: http://localhost:8081/docs.
6. Check readiness: http://localhost:8081/health.
7. RabbitMQ management UI: http://localhost:15672 (development credentials: guest/guest).

The stack contains the FastAPI application, SQLite data volume, RabbitMQ, and the
ElectroCo, AquaCo and TopUpNet mock APIs. The mock billers are project test
systems; they do not contact real providers.

## Useful commands
- Logs: `docker compose logs -f web`
- All logs: `docker compose logs -f`
- Stop without deleting data: `docker compose down`
- Rebuild: `docker compose up -d --build`
- Run a one-off migration: `docker compose exec web alembic upgrade head`

## Health check
Run `./scripts/health-check.ps1` from PowerShell. It retries the API readiness
endpoint and exits with a non-zero code if the API is not ready.

## Rollback
The deployment workflow keeps the previously built Docker image layers on the
team laptop. If a new deployment fails, run `./scripts/rollback.ps1` to recreate
the previous local containers without rebuilding. Then run the health check.

This is a simple local rollback suitable for the student project. It is not a
zero-downtime production release strategy. SQLite data is kept in `./data` and
is not deleted by `docker compose down`.

## GitHub Actions local deployment
Configure a GitHub Actions self-hosted runner on the deployment laptop with
labels `self-hosted`, `windows`, and `x64`. Ensure the runner account can use
Docker Desktop and has PowerShell 7. The `deploy-local` job runs only after CI
passes and only for pushes to `main`.

Do not register a self-hosted runner on a shared or untrusted computer. Do not
store production credentials in this repository.
