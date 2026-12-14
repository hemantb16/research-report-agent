# Runs the already-installed PostgreSQL with its data directory inside this project (on D:).
# Same port, user and database as docker-compose.yml, so .env works for both.
param([ValidateSet("start", "stop")] [string]$Action = "start")
$bin = "C:\Program Files\PostgreSQL\18\bin"
$data = Join-Path $PSScriptRoot "..\data\pg"
if ($Action -eq "stop") { & "$bin\pg_ctl" -D $data stop; exit }
if (-not (Test-Path $data)) {
    New-Item -ItemType Directory -Force (Split-Path $data) | Out-Null; $pw = Join-Path (Split-Path $data) "pw.tmp"; Set-Content $pw "agent" -NoNewline
    & "$bin\initdb" -D $data -U agent --pwfile=$pw -A scram-sha-256 -E UTF8 | Out-Null
    Remove-Item $pw
}
& "$bin\pg_ctl" -D $data -o "-p 5440" -l "$data\server.log" -w start
$env:PGPASSWORD = "agent"
if (-not (& "$bin\psql" -h localhost -p 5440 -U agent -d postgres -tAc "select 1 from pg_database where datname='agent'")) {
    & "$bin\createdb" -h localhost -p 5440 -U agent agent
}
