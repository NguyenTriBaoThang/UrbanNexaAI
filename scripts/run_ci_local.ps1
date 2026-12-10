<#
.SYNOPSIS
Local CI verification runner mirroring .github/workflows/ci.yml (M0-25).
Fails immediately if any mandatory lint, format, typecheck, unit, migration, or build gate fails.
#>

param(
    [switch]$SkipBuilds,
    [switch]$SkipPytest,
    [switch]$OnlyPytest
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyExe = Join-Path $RepoRoot "apps\api\.venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) { $PyExe = "python" }

function Invoke-Stage {
    param([string]$Name, [scriptblock]$Action)
    Write-Host "`n=== [CI] $Name ===" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "CI stage failed ($LASTEXITCODE): $Name"
    }
    Write-Host "PASS: $Name" -ForegroundColor Green
}

Push-Location $RepoRoot
try {
    if (-not $OnlyPytest) {
    Invoke-Stage "1. Secret Scan & Contract/Compose Syntax" {
        & $PyExe scripts/secret_scan.py
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & $PyExe scripts/check_deploy_safety.py --validate-templates
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & $PyExe -c "import json, yaml; [json.load(open(p, encoding='utf-8')) for p in ('docs/design-tokens.json','docs/contracts/module_contracts.json','docs/contracts/fixtures/m0_contracts.json','docs/contracts/fixtures/m0_frame_schema_fixtures.json','docs/observability/grafana-urbannexa-dashboard.json','docs/baselines/m032_e2e_workload_60.json','package.json','apps/web/package.json','apps/portal/package.json','docs-site/package.json')]; [yaml.safe_load(open(p, encoding='utf-8')) for p in ('docker-compose.yml','docker-compose.override.yml','docker-compose.staging.yml','docker-compose.prod.yml','.github/dependabot.yml','.github/workflows/ci.yml','.github/workflows/security.yml','.github/workflows/milestone-integration.yml','.github/workflows/release.yml','.github/workflows/commitlint.yml','.github/workflows/labeler.yml','.github/workflows/deploy-pages.yml')]; print('JSON+YAML OK')"
    }

    Invoke-Stage "2. Shared TypeScript Contracts, API Client & Mocks" {
        & .\apps\web\node_modules\.bin\tsc.cmd -p packages/shared/tsconfig.json --noEmit
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & node packages/shared/scripts/test-client.mjs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & node packages/shared/scripts/test-store-mocks.mjs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & node packages/shared/scripts/test-module-contracts.mjs
    }

    Invoke-Stage "3. Frontend Web Typecheck & Unit Tests" {
        & npm run lint:web
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & npm run test:web
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & node apps/web/scripts/test-ui-foundation.mjs
    }

    Invoke-Stage "4. Frontend Portal Typecheck" {
        & npm run lint:portal
    }

    if (-not $SkipBuilds) {
        Invoke-Stage "5. Production Builds (Web, Portal, Docs)" {
            & npm run build:web
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & npm run build:portal
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & npm run build:docs
        }
    }

    Invoke-Stage "6. Backend Ruff Lint, Format & Alembic Head" {
        Push-Location apps/api
        try {
            $m0Files = @(
                'app/db/spatial.py','app/db/types.py','app/db/session.py',
                'app/core/errors.py','app/core/logging.py','app/core/enums.py',
                'app/core/request_context.py','app/core/observability.py',
                'app/core/feature_flags.py',
                'app/api/router.py','app/api/dependencies.py','app/api/routes/health.py',
                'app/modules.py','migrations/versions/0031_m0_frame_schema.py',
                'tests/test_database_foundation.py','tests/test_frame_schema.py',
                'tests/test_backend_foundation.py','tests/test_security_access_matrix.py',
                'tests/test_api_contract.py','tests/test_module_boundaries.py',
                'tests/test_baseline_e2e_regression.py','tests/test_deployment_security.py',
                'tests/test_observability.py','tests/test_cross_module_contracts.py',
                'tests/test_milestone_integration.py','tests/test_release_acceptance.py'
            )
            & $PyExe -m ruff check app/ tests/
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & $PyExe -m ruff check --select E,F,I,B @m0Files
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & $PyExe -m ruff format --check @m0Files
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & $PyExe -m alembic heads
        } finally {
            Pop-Location
        }
    }
    }

    if (-not $SkipPytest) {
    Invoke-Stage "7. Backend Pytest Suite (APP_ENV=test)" {
        Push-Location apps/api
        $prevEnv = $env:APP_ENV
        $prevRouting = $env:ROUTING_PROVIDER
        try {
            $env:APP_ENV = "test"
            $env:ROUTING_PROVIDER = "mock"
            & $PyExe -m pytest -p no:cacheprovider -q
        } finally {
            $env:APP_ENV = $prevEnv
            $env:ROUTING_PROVIDER = $prevRouting
            Pop-Location
        }
    }
    }

    Write-Host "`nALL LOCAL CI STAGES PASSED!" -ForegroundColor Green
} finally {
    Pop-Location
}
