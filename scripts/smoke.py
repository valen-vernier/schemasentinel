#!/usr/bin/env python3
"""Standalone smoke test for SchemaSentinel using only the Python standard library."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib import error, request

DEFAULT_TIMEOUT_SECONDS = 300
SCAN_TIMEOUT_SECONDS = 180
POLL_INTERVAL_SECONDS = 3
REQUIRED_CATEGORIES = {"indexes", "design", "data_quality", "pii", "performance", "maintenance"}
REQUIRED_COMPOSE_SERVICES = {
    "api",
    "frontend",
    "metadata-db",
    "redis",
    "worker",
    "demo-postgres",
    "demo-mysql",
    "demo-postgres-clean",
    "demo-mysql-clean",
}
REQUIRED_DQ_RULES = {f"DQ{index:03d}" for index in range(1, 12)}
PROBLEMATIC_SCORE_RANGE = (20.0, 90.0)
CLEAN_SCORE_MIN = 95.0
REPORT_FORMATS = ("html", "pdf", "xlsx")
REPO_ROOT = Path(__file__).resolve().parent.parent
CONTENT_TYPE_PREFIXES = {
    "html": "text/html",
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class SmokeError(RuntimeError):
    """Raised when a smoke assertion or external command fails."""


@dataclass(frozen=True)
class HttpResponse:
    """HTTP response payload and metadata."""

    status: int
    body: bytes
    headers: dict[str, str]


def log(message: str) -> None:
    """Write a progress line to stdout."""
    print(f"[smoke] {message}", flush=True)


def fail(message: str) -> None:
    """Raise a SmokeError with a clear message."""
    raise SmokeError(message)


def run_command(
    command: list[str], *, timeout: int = 600, input_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return its completed process."""
    log(f"$ {' '.join(command)}")
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
            input=input_text,
        )
    except FileNotFoundError as exc:
        fail(f"Command not found: {command[0]}")
        raise SmokeError from exc
    except subprocess.TimeoutExpired as exc:
        fail(f"Command timed out after {timeout}s: {' '.join(command)}")
        raise SmokeError from exc
    if completed.returncode != 0:
        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        details = "\n".join(part for part in [stdout, stderr] if part)
        fail(f"Command failed ({completed.returncode}): {' '.join(command)}\n{details}")
    return completed


def http_request(
    method: str,
    url: str,
    *,
    payload: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: int = 30,
) -> HttpResponse:
    """Perform an HTTP request using urllib and return the response."""
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with request.urlopen(req, timeout=timeout) as response:
            body = response.read()
            response_headers = {key.lower(): value for key, value in response.headers.items()}
            return HttpResponse(status=response.status, body=body, headers=response_headers)
    except error.HTTPError as exc:
        body = exc.read()
        response_headers = {key.lower(): value for key, value in exc.headers.items()}
        return HttpResponse(status=exc.code, body=body, headers=response_headers)
    except error.URLError as exc:
        fail(f"HTTP request failed for {method} {url}: {exc}")
        raise SmokeError from exc


def decode_json_response(response: HttpResponse, *, context: str) -> Any:
    """Decode a JSON HTTP response body."""
    try:
        text = response.body.decode("utf-8")
    except UnicodeDecodeError as exc:
        fail(f"{context}: response was not valid UTF-8")
        raise SmokeError from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        snippet = text[:500]
        fail(f"{context}: invalid JSON response: {snippet}")
        raise SmokeError from exc


def expect_status(response: HttpResponse, expected: int, *, context: str) -> Any:
    """Assert response status and return decoded JSON."""
    if response.status != expected:
        body = response.body.decode("utf-8", errors="replace")[:500]
        fail(f"{context}: expected HTTP {expected}, got {response.status}: {body}")
    return decode_json_response(response, context=context)


def compose_service_name(service: dict[str, Any]) -> str:
    """Return the compose service name from a ps entry."""
    for key in ("Service", "service"):
        value = service.get(key)
        if isinstance(value, str) and value:
            return value
    name = str(service.get("Name") or service.get("name") or "")
    name = name.removeprefix("schemasentinel-")
    prefix, separator, suffix = name.rpartition("-")
    if separator and suffix.isdigit():
        return prefix
    return name


def parse_compose_ps(output: str) -> list[dict[str, Any]]:
    """Parse docker compose ps --format json output."""
    stripped = output.strip()
    if not stripped:
        return []
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        items: list[dict[str, Any]] = []
        for line in stripped.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                fail(f"Unable to parse docker compose ps output line: {line[:200]}")
                raise SmokeError from exc
            if isinstance(value, dict):
                items.append(value)
        return items
    if isinstance(parsed, list):
        return [item for item in parsed if isinstance(item, dict)]
    if isinstance(parsed, dict):
        return [parsed]
    fail("Unexpected docker compose ps JSON shape")
    return []


def compose_services_healthy(required_services: set[str]) -> tuple[bool, str]:
    """Check docker compose service health states."""
    completed = run_command(["docker", "compose", "ps", "--format", "json"], timeout=60)
    services = parse_compose_ps(completed.stdout)
    by_name: dict[str, dict[str, Any]] = {}
    for service in services:
        name = compose_service_name(service)
        if name:
            by_name[name] = service
    missing = sorted(required_services - set(by_name))
    if missing:
        return False, f"missing services: {', '.join(missing)}"
    unhealthy: list[str] = []
    for name in sorted(required_services):
        service = by_name[name]
        health = str(service.get("Health") or service.get("health") or "").lower()
        state = str(service.get("State") or service.get("state") or "").lower()
        if health:
            if health != "healthy":
                unhealthy.append(f"{name}={health}")
        elif state != "running":
            unhealthy.append(f"{name}={state}")
    if unhealthy:
        return False, "unhealthy services: " + ", ".join(unhealthy)
    return True, "all required services healthy"


def wait_for_compose_health(required_services: set[str], timeout_seconds: int) -> None:
    """Wait until required docker compose services report healthy."""
    deadline = time.time() + timeout_seconds
    last_status = "no status"
    while time.time() < deadline:
        healthy, status = compose_services_healthy(required_services)
        last_status = status
        if healthy:
            log(status)
            return
        log(f"Waiting for compose health: {status}")
        time.sleep(POLL_INTERVAL_SECONDS)
    fail(f"Timed out waiting for compose health: {last_status}")


def wait_for_postgres_preload(service: str, database: str, timeout_seconds: int) -> None:
    """Wait until a demo PostgreSQL server starts with pg_stat_statements preloaded."""
    deadline = time.time() + timeout_seconds
    last_value = "no response"
    while time.time() < deadline:
        try:
            completed = run_command(
                [
                    "docker",
                    "compose",
                    "exec",
                    "-T",
                    service,
                    "psql",
                    "-U",
                    "demo",
                    "-d",
                    database,
                    "-tAc",
                    "SHOW shared_preload_libraries",
                ],
                timeout=30,
            )
            last_value = completed.stdout.strip()
            if "pg_stat_statements" in last_value:
                log(f"{service} pg_stat_statements preloaded")
                return
        except SmokeError as exc:
            last_value = str(exc)
        log(f"Waiting for {service} pg_stat_statements preload: {last_value}")
        time.sleep(POLL_INTERVAL_SECONDS)
    fail(f"Timed out waiting for {service} pg_stat_statements preload: {last_value}")


def wait_for_http_health(url: str, timeout_seconds: int) -> None:
    """Poll an HTTP health endpoint until it returns 200."""
    deadline = time.time() + timeout_seconds
    last_error = "no response"
    while time.time() < deadline:
        response = http_request("GET", url, timeout=10)
        if response.status == 200:
            log(f"Health endpoint ready: {url}")
            return
        body = response.body.decode("utf-8", errors="replace")[:200]
        last_error = f"HTTP {response.status} {body}"
        log(f"Waiting for health {url}: {last_error}")
        time.sleep(POLL_INTERVAL_SECONDS)
    fail(f"Timed out waiting for health endpoint {url}: {last_error}")


def docker_compose_up() -> None:
    """Start the docker compose stack."""
    run_command(["docker", "compose", "up", "-d", "--build"], timeout=900)


def docker_compose_down() -> None:
    """Stop the docker compose stack and remove volumes."""
    run_command(["docker", "compose", "down", "-v"], timeout=300)


def run_workload(service: str, client: list[str], path: Path) -> None:
    """Execute a deterministic read-only workload in one demo container."""
    if not path.is_file():
        fail(f"Workload SQL file not found: {path}")
    log(f"Running workload {path.name} in {service}")
    run_command(
        ["docker", "compose", "exec", "-T", service, *client],
        timeout=180,
        input_text=path.read_text(encoding="utf-8"),
    )


def register_user(base_url: str) -> tuple[str, str]:
    """Register a unique user and return access token and org id."""
    suffix = uuid.uuid4().hex[:12]
    payload = {
        "email": f"smoke-{suffix}@example.com",
        "password": f"SmokePass!{suffix}A1",
        "full_name": "Smoke Test",
        "organization_name": f"Smoke Org {suffix}",
    }
    register_response = http_request("POST", f"{base_url}/api/v1/auth/register", payload=payload)
    if register_response.status != 201:
        body = register_response.body.decode("utf-8", errors="replace")[:500]
        fail(f"Register failed: expected HTTP 201, got {register_response.status}: {body}")

    login_response = http_request(
        "POST",
        f"{base_url}/api/v1/auth/login",
        payload={"email": payload["email"], "password": payload["password"]},
    )
    login_data = expect_status(login_response, 200, context="Login")
    token = str(login_data.get("access_token", ""))
    if not token:
        fail("Login response missing access_token")

    me_response = http_request("GET", f"{base_url}/api/v1/auth/me", token=token)
    me_data = expect_status(me_response, 200, context="GET /auth/me")
    memberships = me_data.get("memberships")
    if not isinstance(memberships, list) or not memberships:
        fail("GET /auth/me returned no memberships")
    first = memberships[0]
    if not isinstance(first, dict):
        fail("GET /auth/me membership has unexpected shape")
    organization = first.get("organization")
    if not isinstance(organization, dict):
        fail("GET /auth/me membership missing organization")
    org_id = str(organization.get("id", ""))
    if not org_id:
        fail("GET /auth/me membership missing organization id")
    log(f"Registered user {payload['email']} in org {org_id}")
    return token, org_id


def create_connection(
    base_url: str,
    token: str,
    org_id: str,
    *,
    name: str,
    engine: str,
    host: str,
    port: int,
    database_name: str,
) -> str:
    """Create a demo connection and return its id."""
    payload = {
        "name": name,
        "engine": engine,
        "host": host,
        "port": port,
        "database_name": database_name,
        "username": "demo_ro",
        "password": "demo_ro",
        "ssl_mode": "disable",
    }
    response = http_request(
        "POST",
        f"{base_url}/api/v1/organizations/{org_id}/connections",
        payload=payload,
        token=token,
    )
    data = expect_status(response, 201, context=f"Create connection {name}")
    connection_id = str(data.get("id", ""))
    if not connection_id:
        fail(f"Create connection {name} response missing id")
    log(f"Created connection {name}: {connection_id}")
    return connection_id


def import_demo_quality_rules(
    base_url: str, token: str, org_id: str, connection_id: str, schema: str
) -> None:
    """Import deterministic quality rules backed by the seeded demo defects."""
    yaml_text = f"""rules:
  - name: products_sale_price_null_ratio
    object_ref: {schema}.products
    rule_kind: null_ratio
    column: sale_price
    max_null_ratio: 0.01
    enabled: true
  - name: usr_account_email_duplicates
    object_ref: {schema}.UsrAccount
    rule_kind: duplicates
    columns: [EmailAddress]
    max_duplicate_groups: 0
    enabled: true
  - name: inventory_warehouse_orphans
    object_ref: {schema}.inventory
    rule_kind: orphans
    child_table: {schema}.inventory
    child_column: warehouse_id
    parent_table: {schema}.warehouses
    parent_column: warehouse_id
    max_orphans: 0
    enabled: true
  - name: customers_age_range
    object_ref: {schema}.customers
    rule_kind: range
    column: age
    minimum: 18
    maximum: 100
    max_violations: 0
    enabled: true
  - name: customers_email_format
    object_ref: {schema}.customers
    rule_kind: format
    column: email
    expected: email
    max_invalid_ratio: 0.0
    enabled: true
  - name: customers_cuit_format
    object_ref: {schema}.customers
    rule_kind: format
    column: cuit_text
    expected: cuil
    max_invalid_ratio: 0.0
    enabled: true
  - name: customers_dni_format
    object_ref: {schema}.customers
    rule_kind: format
    column: dni_text
    expected: dni
    max_invalid_ratio: 0.0
    enabled: true
  - name: customers_phone_format
    object_ref: {schema}.customers
    rule_kind: format
    column: phone3
    expected: phone
    max_invalid_ratio: 0.0
    enabled: true
  - name: employees_salary_outliers
    object_ref: {schema}.employees
    rule_kind: outliers
    column: salary_amount
    method: iqr
    factor: 1.5
    max_outliers: 0
    enabled: true
  - name: settings_cardinality
    object_ref: {schema}.settings
    rule_kind: cardinality
    column: setting_value
    max_distinct_ratio: 0.05
    enabled: true
  - name: products_sku_cardinality
    object_ref: {schema}.products
    rule_kind: cardinality
    column: sku
    min_distinct_ratio: 0.9
    enabled: true
"""
    response = http_request(
        "POST",
        f"{base_url}/api/v1/organizations/{org_id}/quality-rules",
        payload={"yaml": yaml_text, "connection_id": connection_id},
        token=token,
    )
    rules = expect_status(response, 201, context=f"Import quality rules for {schema}")
    log(f"Imported {len(rules)} quality rules for {schema}")


def launch_scan(base_url: str, token: str, connection_id: str) -> str:
    """Launch a scan for a connection and return scan id."""
    response = http_request(
        "POST",
        f"{base_url}/api/v1/connections/{connection_id}/scans",
        token=token,
    )
    data = expect_status(response, 202, context=f"Launch scan for {connection_id}")
    scan_id = str(data.get("id", ""))
    if not scan_id:
        fail(f"Scan launch for {connection_id} missing id")
    log(f"Launched scan {scan_id} for connection {connection_id}")
    return scan_id

def poll_scan(base_url: str, token: str, scan_id: str, timeout_seconds: int) -> dict[str, Any]:
    """Poll a scan until it completes or fails."""
    deadline = time.time() + timeout_seconds
    last_status = "unknown"
    while time.time() < deadline:
        response = http_request("GET", f"{base_url}/api/v1/scans/{scan_id}", token=token)
        data = expect_status(response, 200, context=f"Poll scan {scan_id}")
        status = str(data.get("status", ""))
        last_status = status or last_status
        if status == "done":
            log(f"Scan {scan_id} completed")
            return data
        if status == "failed":
            error_detail = data.get("error")
            fail(f"Scan {scan_id} failed: {error_detail}")
        log(f"Scan {scan_id} status={status} progress={data.get('progress')}")
        time.sleep(POLL_INTERVAL_SECONDS)
    fail(f"Timed out waiting for scan {scan_id}; last status={last_status}")
    return {}


def get_findings(base_url: str, token: str, scan_id: str) -> list[dict[str, Any]]:
    """Fetch findings for a scan."""
    response = http_request("GET", f"{base_url}/api/v1/scans/{scan_id}/findings", token=token)
    data = expect_status(response, 200, context=f"Get findings for scan {scan_id}")
    if not isinstance(data, list):
        fail(f"Findings response for scan {scan_id} is not a list")
    findings: list[dict[str, Any]] = []
    for item in data:
        if isinstance(item, dict):
            findings.append(item)
    return findings


def get_analyzer_status(base_url: str, token: str, scan_id: str) -> list[dict[str, Any]]:
    """Fetch analyzer status records for a scan."""
    response = http_request("GET", f"{base_url}/api/v1/scans/{scan_id}/analyzer-status", token=token)
    data = expect_status(response, 200, context=f"Get analyzer status for scan {scan_id}")
    if not isinstance(data, list):
        fail(f"Analyzer status response for scan {scan_id} is not a list")
    return [item for item in data if isinstance(item, dict)]


def assert_scan_quality(
    scan: dict[str, Any], findings: list[dict[str, Any]], *, score_min: float, score_max: float
) -> tuple[float, set[str]]:
    """Assert score bounds and collect categories for one scan."""
    scan_id = str(scan.get("id", "unknown"))
    score = scan.get("score")
    if not isinstance(score, (int, float)) or isinstance(score, bool):
        fail(f"Scan {scan_id} missing numeric score: {score!r}")
    score_value = float(score)
    if not findings and score_max < 100:
        fail(f"Scan {scan_id} returned no findings")
    categories = {str(item.get("category")) for item in findings if item.get("category")}
    if not score_min <= score_value <= score_max:
        fail(f"Scan {scan_id} score {score_value:.2f} outside [{score_min:.2f}, {score_max:.2f}]")
    log(f"Scan {scan_id} score={score_value:.2f} categories={sorted(categories)}")
    return score_value, categories


def assert_clean_scan(scan_id: str, findings: list[dict[str, Any]]) -> None:
    """Assert that a clean demo emitted no performance findings."""
    performance = [item for item in findings if item.get("category") == "performance"]
    if performance:
        rule_ids = sorted({str(item.get("rule_id", "unknown")) for item in performance})
        fail(f"Clean scan {scan_id} emitted performance findings: {', '.join(rule_ids)}")
    log(f"Clean scan {scan_id} has zero performance findings")


def assert_performance_analyzers_evaluated(scan_id: str, statuses: list[dict[str, Any]]) -> None:
    """Assert that both digest-based performance rules produced evidence."""
    rule_ids = {
        str(item.get("rule_id"))
        for item in statuses
        if str(item.get("status", "not_analyzed")) == "not_analyzed"
        and str(item.get("rule_id")) in {"PERF001", "PERF002"}
    }
    if rule_ids:
        fail(f"Scan {scan_id} skipped digest rules: {', '.join(sorted(rule_ids))}")
    log(f"Scan {scan_id} evaluated PERF001 and PERF002")


def assert_required_dq_rules(findings: list[dict[str, Any]]) -> None:
    """Assert that every cataloged data-quality rule fired in a flawed scan."""
    emitted = {str(item.get("rule_id")) for item in findings}
    missing = sorted(REQUIRED_DQ_RULES - emitted)
    if missing:
        fail(f"Missing demo data-quality findings: {', '.join(missing)}")
    log(f"Required data-quality rules present: {sorted(REQUIRED_DQ_RULES)}")


def skipped_summary(statuses: list[dict[str, Any]]) -> list[str]:
    """Return a readable list of analyzers skipped during one scan."""
    return [
        f"{str(item.get('rule_id', 'unknown'))}:not analyzed: {str(item.get('reason', 'unspecified'))}"
        for item in statuses
        if str(item.get("status", "not_analyzed")) == "not_analyzed"
    ]


def create_and_download_report(
    base_url: str,
    token: str,
    scan_id: str,
    report_format: str,
    *,
    engine: str,
    artifacts_dir: Path,
) -> dict[str, Any]:
    """Create a report, download it, validate it, and save it as an artifact."""
    create_response = http_request(
        "POST",
        f"{base_url}/api/v1/scans/{scan_id}/reports",
        payload={"format": report_format},
        token=token,
    )
    report = expect_status(create_response, 201, context=f"Create {report_format} report for {scan_id}")
    report_id = str(report.get("id", ""))
    if not report_id:
        fail(f"Report creation for scan {scan_id} format {report_format} missing id")
    download_response = http_request(
        "GET",
        f"{base_url}/api/v1/reports/{report_id}/download",
        token=token,
    )
    if download_response.status != 200:
        body = download_response.body.decode("utf-8", errors="replace")[:500]
        fail(
            f"Download report {report_id} ({report_format}) failed: "
            f"HTTP {download_response.status}: {body}"
        )
    if not download_response.body:
        fail(f"Downloaded report {report_id} ({report_format}) is empty")
    content_type = download_response.headers.get("content-type", "")
    expected_prefix = CONTENT_TYPE_PREFIXES[report_format]
    if content_type and not content_type.lower().startswith(expected_prefix):
        fail(
            f"Report {report_id} ({report_format}) content-type mismatch: "
            f"expected prefix {expected_prefix}, got {content_type}"
        )
    artifact_path = artifacts_dir / f"{engine}_{scan_id}_{report_format}.{report_format}"
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_bytes(download_response.body)
    log(
        f"Report {report_format} for scan {scan_id} ok: "
        f"id={report_id} bytes={len(download_response.body)} content-type={content_type or 'missing'} "
        f"artifact={artifact_path}"
    )
    return {
        "format": report_format,
        "report_id": report_id,
        "bytes": len(download_response.body),
        "content_type": content_type or None,
        "path": str(artifact_path),
    }




def validate_combined_categories(category_sets: list[set[str]]) -> None:
    """Ensure required categories are present across scans."""
    found = set().union(*category_sets) if category_sets else set()
    missing = sorted(REQUIRED_CATEGORIES - found)
    if missing:
        fail(
            "Missing required analyzer categories across scans. "
            f"Found: {sorted(found)}. Missing: {missing}."
        )
    log(f"Required categories present: {sorted(found)}")


def category_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    """Count findings by category for one scan."""
    counts: dict[str, int] = {}
    for item in findings:
        category = str(item.get("category", ""))
        if category:
            counts[category] = counts.get(category, 0) + 1
    return dict(sorted(counts.items()))


def render_summary_table(scan_records: list[dict[str, Any]]) -> str:
    """Render a Markdown table with scores, category counts and analyzer skips."""
    lines = [
        "| Engine | Variant | Score | Findings by category | Analyzers skipped |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for record in scan_records:
        counts = record.get("findings_by_category", {})
        counts_text = ", ".join(f"{key}={value}" for key, value in sorted(counts.items())) or "none"
        skipped = record.get("not_analyzed", [])
        skipped_text = ", ".join(str(item) for item in skipped) or "none"
        lines.append(
            f"| {record.get('engine', 'unknown')} | {record.get('variant', 'unknown')} | "
            f"{float(record.get('score', 0.0)):.2f} | {counts_text} | {skipped_text} |"
        )
    return "\n".join(lines)


def publish_job_summary(table: str) -> None:
    """Append the smoke table to the GitHub Actions job summary when available."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return
    with Path(summary_path).open("a", encoding="utf-8") as handle:
        handle.write("## SchemaSentinel smoke scores\n\n")
        handle.write(table)
        handle.write("\n")


def assert_clean_scores(scan_records: list[dict[str, Any]]) -> None:
    """Assert that each clean demo scores above its flawed counterpart."""
    by_engine: dict[str, dict[str, float]] = {}
    for record in scan_records:
        engine = str(record.get("engine", ""))
        variant = str(record.get("variant", ""))
        score = record.get("score")
        if isinstance(score, (int, float)) and not isinstance(score, bool):
            by_engine.setdefault(engine, {})[variant] = float(score)
    for engine, scores in sorted(by_engine.items()):
        clean = scores.get("clean")
        problematic = scores.get("problematic")
        if clean is None or problematic is None:
            fail(f"Missing comparable scores for engine {engine}: {scores}")
        if clean <= problematic:
            fail(f"Clean score {clean:.2f} did not exceed flawed score {problematic:.2f} for {engine}")
        log(f"Clean score exceeds flawed score for {engine}: {clean:.2f} > {problematic:.2f}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="SchemaSentinel Docker smoke test")
    parser.add_argument(
        "--down",
        action="store_true",
        help="Run docker compose down -v after the smoke test",
    )
    parser.add_argument(
        "--no-start",
        action="store_true",
        help="Use an already running stack instead of starting Docker Compose",
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Base URL for the API",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Timeout in seconds for compose and HTTP health checks",
    )
    parser.add_argument(
        "--artifacts-dir",
        default="artifacts/smoke-reports",
        help="Directory for downloaded HTML, PDF and XLSX reports",
    )
    parser.add_argument(
        "--summary-json",
        default="artifacts/smoke-summary.json",
        help="Path for the JSON smoke summary",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    """Run the end-to-end smoke flow."""
    args = parse_args(argv)
    base_url = str(args.base_url).rstrip("/")
    artifacts_dir = Path(args.artifacts_dir)
    summary_path = Path(args.summary_json)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    scan_summaries: list[str] = []
    scan_records: list[dict[str, Any]] = []
    try:
        if not args.no_start:
            docker_compose_up()
        wait_for_compose_health(REQUIRED_COMPOSE_SERVICES, args.timeout)
        wait_for_postgres_preload("demo-postgres", "demo", args.timeout)
        wait_for_postgres_preload("demo-postgres-clean", "demo_clean", args.timeout)
        wait_for_http_health(f"{base_url}/health", args.timeout)

        token, org_id = register_user(base_url)
        connections = [
            (
                "postgres",
                "public",
                "problematic",
                "demo-postgres",
                REPO_ROOT / "demo/postgres/02_workload.sql",
                ["psql", "-U", "demo", "-d", "demo", "-v", "ON_ERROR_STOP=1"],
                create_connection(
                    base_url,
                    token,
                    org_id,
                    name="Demo Postgres",
                    engine="postgres",
                    host="demo-postgres",
                    port=5432,
                    database_name="demo",
                ),
            ),
            (
                "mysql",
                "demo",
                "problematic",
                "demo-mysql",
                REPO_ROOT / "demo/mysql/02_workload.sql",
                ["mysql", "-u", "demo", "-pdemo", "demo"],
                create_connection(
                    base_url,
                    token,
                    org_id,
                    name="Demo MySQL",
                    engine="mysql",
                    host="demo-mysql",
                    port=3306,
                    database_name="demo",
                ),
            ),
            (
                "postgres",
                "public",
                "clean",
                "demo-postgres-clean",
                REPO_ROOT / "demo/postgres-clean/02_workload.sql",
                ["psql", "-U", "demo", "-d", "demo_clean", "-v", "ON_ERROR_STOP=1"],
                create_connection(
                    base_url,
                    token,
                    org_id,
                    name="Clean Postgres",
                    engine="postgres",
                    host="demo-postgres-clean",
                    port=5432,
                    database_name="demo_clean",
                ),
            ),
            (
                "mysql",
                "demo_clean",
                "clean",
                "demo-mysql-clean",
                REPO_ROOT / "demo/mysql-clean/02_workload.sql",
                ["mysql", "-u", "demo", "-pdemo", "demo_clean"],
                create_connection(
                    base_url,
                    token,
                    org_id,
                    name="Clean MySQL",
                    engine="mysql",
                    host="demo-mysql-clean",
                    port=3306,
                    database_name="demo_clean",
                ),
            ),
        ]

        category_sets: list[set[str]] = []
        for engine, schema, variant, service, workload_path, workload_client, connection_id in connections:
            run_workload(service, workload_client, workload_path)
            if variant == "problematic":
                import_demo_quality_rules(base_url, token, org_id, connection_id, schema)
            scan_id = launch_scan(base_url, token, connection_id)
            scan = poll_scan(base_url, token, scan_id, SCAN_TIMEOUT_SECONDS)
            findings = get_findings(base_url, token, scan_id)
            analyzer_status = get_analyzer_status(base_url, token, scan_id)
            assert_performance_analyzers_evaluated(scan_id, analyzer_status)
            if variant == "clean":
                score_min, score_max = CLEAN_SCORE_MIN, 100.0
                assert_clean_scan(scan_id, findings)
            else:
                score_min, score_max = PROBLEMATIC_SCORE_RANGE
            score, categories = assert_scan_quality(scan, findings, score_min=score_min, score_max=score_max)
            if variant == "problematic":
                assert_required_dq_rules(findings)
                category_sets.append(categories)
            counts = category_counts(findings)
            skipped = skipped_summary(analyzer_status)
            reports = [
                create_and_download_report(
                    base_url,
                    token,
                    scan_id,
                    report_format,
                    engine=engine,
                    artifacts_dir=artifacts_dir,
                )
                for report_format in REPORT_FORMATS
            ]
            scan_records.append(
                {
                    "engine": engine,
                    "variant": variant,
                    "connection_id": connection_id,
                    "scan_id": scan_id,
                    "score": score,
                    "findings_total": len(findings),
                    "findings_by_category": counts,
                    "not_analyzed": skipped,
                    "reports": reports,
                }
            )
            scan_summaries.append(
                f"engine={engine} variant={variant} scan={scan_id} score={score:.2f} "
                f"findings_total={len(findings)} findings_by_category={counts} skipped={skipped}"
            )

        validate_combined_categories(category_sets)
        assert_clean_scores(scan_records)
        table = render_summary_table(scan_records)
        publish_job_summary(table)
        summary_path.write_text(
            json.dumps({"status": "pass", "scans": scan_records}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        log(f"Smoke summary written to {summary_path}")
        elapsed = time.time() - started
        print(f"[smoke] PASS in {elapsed:.1f}s")
        for summary in scan_summaries:
            print(f"[smoke] {summary}")
        return 0
    except SmokeError as exc:
        elapsed = time.time() - started
        print(f"[smoke] FAIL in {elapsed:.1f}s: {exc}", file=sys.stderr)
        return 1
    finally:
        if args.down:
            try:
                docker_compose_down()
            except SmokeError as exc:
                print(f"[smoke] cleanup failed: {exc}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
