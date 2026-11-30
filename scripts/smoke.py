#!/usr/bin/env python3
"""Standalone smoke test for SchemaSentinel using only the Python standard library."""

from __future__ import annotations

import argparse
import json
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
}
REPORT_FORMATS = ("html", "pdf", "xlsx")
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


def run_command(command: list[str], *, timeout: int = 600) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return its completed process."""
    log(f"$ {' '.join(command)}")
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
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
  - name: customers_email_format
    object_ref: {schema}.customers
    rule_kind: format
    column: email
    expected: email
    max_invalid_ratio: 0.0
    enabled: true
  - name: settings_cardinality
    object_ref: {schema}.settings
    rule_kind: cardinality
    column: setting_value
    max_distinct_ratio: 0.05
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


def assert_scan_quality(scan: dict[str, Any], findings: list[dict[str, Any]]) -> set[str]:
    """Assert score range and collect categories for a scan."""
    scan_id = str(scan.get("id", "unknown"))
    score = scan.get("score")
    if not isinstance(score, (int, float)):
        fail(f"Scan {scan_id} missing numeric score: {score!r}")
    score_value = float(score)
    if not findings:
        fail(f"Scan {scan_id} returned no findings")
    categories = {str(item.get("category")) for item in findings if item.get("category")}
    if not 0 <= score_value < 100:
        fail(f"Scan {scan_id} score out of valid flawed-demo range 0..<100: {score_value}")
    log(f"Scan {scan_id} score={score_value:.2f} categories={sorted(categories)}")
    return categories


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
        wait_for_http_health(f"{base_url}/health", args.timeout)

        token, org_id = register_user(base_url)
        connections = [
            (
                "postgres",
                "public",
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
        ]

        category_sets: list[set[str]] = []
        for engine, schema, connection_id in connections:
            import_demo_quality_rules(base_url, token, org_id, connection_id, schema)
            scan_id = launch_scan(base_url, token, connection_id)
            scan = poll_scan(base_url, token, scan_id, SCAN_TIMEOUT_SECONDS)
            findings = get_findings(base_url, token, scan_id)
            categories = assert_scan_quality(scan, findings)
            category_sets.append(categories)
            category_counts: dict[str, int] = {}
            for item in findings:
                category = str(item.get("category", ""))
                if category:
                    category_counts[category] = category_counts.get(category, 0) + 1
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
                    "connection_id": connection_id,
                    "scan_id": scan_id,
                    "score": scan.get("score"),
                    "findings_total": len(findings),
                    "findings_by_category": dict(sorted(category_counts.items())),
                    "reports": reports,
                }
            )
            scan_summaries.append(
                f"engine={engine} scan={scan_id} score={scan.get('score')} "
                f"findings_total={len(findings)} findings_by_category={dict(sorted(category_counts.items()))}"
            )

        validate_combined_categories(category_sets)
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
