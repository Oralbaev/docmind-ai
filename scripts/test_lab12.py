import argparse
import base64
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env.lab12"
APP = "http://localhost:18080"
GRAFANA = "http://127.0.0.1:13000"
COMPOSE = [
    "docker", "compose", "--project-name", "docmind-lab12-local",
    "--env-file", str(ENV_FILE),
    "-f", "docker-compose.prod.yml", "-f", "docker-compose.lab12.yml",
]


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(ProxyHandler({}), NoRedirects())


def local_env():
    if not ENV_FILE.exists():
        database_password = secrets.token_hex(24)
        values = {
            "POSTGRES_PASSWORD": database_password,
            "DATABASE_URL": f"postgresql+psycopg://docmind:{database_password}@db/docmind",
            "JWT_SECRET_KEY": secrets.token_hex(32),
            "GRAFANA_ADMIN_PASSWORD": secrets.token_hex(24),
            "SITE_ADDRESS": "http://localhost",
        }
        fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.writelines(f"{key}={value}\n" for key, value in values.items())
    return dict(
        line.split("=", 1)
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )


def compose(*args, mode="On"):
    subprocess.run(COMPOSE + list(args), cwd=ROOT, check=True, env={
        **os.environ, **local_env(),
        "WAF_MODE": mode,
        "GEMINI_API_KEY": os.environ.get("LAB12_GEMINI_API_KEY") or "local-test-only",
        "GEMINI_LLM_MODEL": os.environ.get("LAB12_GEMINI_LLM_MODEL", "gemini-3.5-flash-lite"),
        "CORS_ALLOWED_ORIGINS": "",
    })


def request(base, path, *, expected=200, method="GET", data=None, headers=None):
    headers = dict(headers or {})
    if isinstance(data, dict):
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    try:
        response = HTTP.open(Request(base + path, data=data, headers=headers, method=method), timeout=15)
    except HTTPError as exc:
        response = exc
    with response:
        if response.code != expected:
            raise RuntimeError(f"{method} {path.split('?')[0]} got HTTP {response.code}, expected {expected}")
        return response.headers, response.read()


def ensure(condition, description):
    if not condition:
        raise RuntimeError(description)


def eventually(description, check, timeout=105):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check():
                print(f"PASS {description}", flush=True)
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(2)
    raise RuntimeError(f"Timed out waiting for {description}")


def upload(token, filename, content, expected):
    boundary = "docmind-lab12-" + secrets.token_hex(8)
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    _, result = request(
        APP, "/api/documents", method="POST", expected=expected, data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    return json.loads(result)


def check_waf_probe(expected):
    marker = "lab12-" + secrets.token_hex(8)
    path = "/api/health?" + urlencode({"lab12_probe": marker})
    _, health = request(APP, path)
    ensure(json.loads(health) == {"status": "ok"}, "Unexpected health response")

    # PATCH is outside the CRS method allowlist. The health route is read-only.
    headers, body = request(APP, path, method="PATCH", expected=expected)
    request_id = headers.get("X-Request-ID", "")
    ensure(re.fullmatch(r"[a-f0-9]{32}", request_id), "Missing valid WAF request ID")
    if expected == 405:
        ensure(
            "GET" in headers.get("Allow", "").split(", ")
            and json.loads(body) == {"detail": "Method Not Allowed"},
            "DetectionOnly did not return the FastAPI health route's 405",
        )
    print(f"PASS GET 200 and CRS probe returned {expected} (request ID {request_id})", flush=True)
    return request_id, marker


def check_application():
    for path, status in [("/api/health", "ok"), ("/api/health/db", "ok"), ("/api/ready", "ready")]:
        _, body = request(APP, path)
        ensure(json.loads(body)["status"] == status, f"Unexpected response from {path}")
    request(APP, "/")
    for path in ["/metrics", "/api/metrics", "/api/%6detrics", "/api//metrics"]:
        request(APP, path, expected=404)
    print("PASS frontend, liveness, readiness and private metrics routing", flush=True)

    auth = {"email": f"lab12-{secrets.token_hex(8)}@example.com", "password": secrets.token_hex(20)}
    request(APP, "/api/documents", expected=401)
    request(APP, "/api/auth/register", method="POST", data=auth, expected=201)
    _, login = request(APP, "/api/auth/login", method="POST", data=auth)
    token = json.loads(login)["access_token"]
    request(APP, "/api/documents", headers={"Authorization": f"Bearer {token}"})

    for path in ("/api/rag/ask", "/api/rag/agent", "/api/documents/search"):
        field = "query" if path.endswith("/search") else "question"
        request(
            APP, path, expected=401, method="POST",
            data={field: "Explain SELECT name FROM documents WHERE status = 'ready';"},
        )
    print("PASS JWT and sample SQL text reaches application authentication", flush=True)

    rejected = upload(token, "blank.txt", b" " * (10 * 1024 * 1024), 422)
    ensure(rejected["detail"] == "Document contains no extractable text", "Unexpected upload response")
    upload(token, "oversize.txt", b"x" * (10 * 1024 * 1024 + 64 * 1024), 413)
    print("PASS authenticated multipart and original size enforcement", flush=True)
    if os.environ.get("LAB12_GEMINI_API_KEY"):
        notes = b"DocMind lab notes.\nSELECT name FROM documents WHERE status = 'ready';\nprint('hello')\n"
        result = upload(token, f"notes-{secrets.token_hex(8)}.txt", notes, 201)
        ensure(result["status"] == "ready" and result["chunks_count"] > 0, "Upload was not indexed")
        request(APP, f"/api/documents/{result['document_id']}", headers={"Authorization": f"Bearer {token}"})
        print("PASS provider-backed document indexing", flush=True)
    else:
        print("SKIP provider-backed indexing (LAB12_GEMINI_API_KEY is unset)", flush=True)

    return check_waf_probe(403)


def check_observability(start, blocked_id, blocked_marker):
    grafana_secret = local_env()["GRAFANA_ADMIN_PASSWORD"]
    credentials = base64.b64encode(f"admin:{grafana_secret}".encode()).decode()
    grafana_headers = {"Authorization": f"Basic {credentials}"}

    def grafana(path, **params):
        query = "?" + urlencode(params) if params else ""
        return json.loads(request(GRAFANA, path + query, headers=grafana_headers)[1])

    eventually("Grafana dashboard provisioning", lambda: (
        grafana("/api/dashboards/uid/docmind-runtime")["dashboard"]["title"] == "DocMind AI Runtime Monitoring"
    ))
    for uid in ("docmind-prometheus", "docmind-loki"):
        eventually(f"Grafana {uid} data source", lambda: (
            grafana(f"/api/datasources/uid/{uid}/health")["status"] == "OK"
        ))

    def prom(query):
        return grafana("/api/datasources/proxy/uid/docmind-prometheus/api/v1/query", query=query)["data"]["result"]

    def logs(query):
        return grafana(
            "/api/datasources/proxy/uid/docmind-loki/loki/api/v1/query_range",
            query=query, start=start, end=time.time_ns(),
        )["data"]["result"]

    def waf_event(kind, request_id):
        return logs(f'{{source="waf"}} | json | event="waf.{kind}" | request_id="{request_id}"')

    eventually("Prometheus scrapes API counter and histogram", lambda: (
        bool(prom('docmind_http_requests_total{route="/documents",status="200"}'))
        and bool(prom('docmind_http_request_duration_seconds_count{route="/documents"}'))
    ))
    eventually("Prometheus evaluates HTTP error-rate rule", lambda: prom("docmind:http_errors:ratio5m"))

    mem_total = int(Path("/proc/meminfo").read_text().splitlines()[0].split()[1]) * 1024

    def host_metrics():
        memory = prom('node_memory_MemTotal_bytes{job="gcp-host"}')
        return (
            bool(memory) and float(memory[0]["value"][1]) == mem_total
            and bool(prom('node_cpu_seconds_total{job="gcp-host",mode="idle"}'))
            and bool(prom('node_filesystem_size_bytes{job="gcp-host",mountpoint=~"/|/var|/var/lib|/var/lib/docker|/mnt/stateful_partition"}'))
            and bool(prom('node_network_receive_bytes_total{job="gcp-host",device!="lo"}'))
        )

    eventually("Node Exporter scrapes Linux host CPU, RAM, disk and network", host_metrics)
    eventually("application logs in Loki", lambda: logs('{source="api"} |= "/documents"'))
    eventually("Caddy logs in Loki", lambda: logs('{source="caddy"}'))
    subprocess.run(["systemd-cat", "-t", "docmind-lab12-os"], input=b"DocMind Lab 12 journal probe\n", check=True)
    eventually("host journal in Loki", lambda: logs('{source="os",unit="docmind-lab12-os"}'))
    # Nginx emits this event only for a local 403 without an upstream response.
    eventually("WAF rejected the probe before proxying", lambda: waf_event("blocked", blocked_id))

    try:
        compose("up", "-d", "--no-deps", "--wait", "--wait-timeout", "60", "waf", mode="DetectionOnly")
        detected_id, detected_marker = check_waf_probe(405)
        eventually(
            "CRS DetectionOnly records the probe", lambda: waf_event("detected", detected_id)
        )
        ensure(not waf_event("blocked", detected_id), "DetectionOnly recorded a block")
        for marker in (blocked_marker, detected_marker):
            ensure(
                not logs(f'{{source=~"api|caddy|waf"}} |= "{marker}"'),
                "A request query marker appeared in Loki",
            )
        print("PASS query markers absent from collected request logs", flush=True)
    finally:
        compose("up", "-d", "--no-deps", "--wait", "--wait-timeout", "60", "waf")


def main():
    parser = argparse.ArgumentParser(description="Run the isolated DocMind Lab 12 stack on Linux with systemd.")
    parser.add_argument("action", choices=("up", "check", "all", "down"))
    args = parser.parse_args()
    if sys.platform != "linux" or not Path("/run/systemd/journal/socket").exists():
        parser.error("Use a local Linux host with systemd-journald and the local Docker Engine.")
    docker_context = subprocess.check_output(["docker", "context", "show"], text=True).strip()
    docker_host = os.environ.get("DOCKER_HOST", "unix:///var/run/docker.sock")
    if docker_context != "default" or not docker_host.startswith("unix://"):
        parser.error("Select a local Docker Engine over a Unix socket.")
    engine_os = subprocess.check_output(["docker", "info", "--format", "{{.OperatingSystem}}"], text=True)
    if engine_os.startswith("Docker Desktop"):
        parser.error("Use a native Linux Docker Engine with journald support.")

    if args.action in ("up", "all"):
        compose("config", "--quiet")
        compose("build", "api", "frontend")
        compose("up", "-d", "--wait", "--wait-timeout", "120")
        print(f"DocMind at {APP} and Grafana at {GRAFANA}", flush=True)
    if args.action in ("check", "all"):
        start = time.time_ns()
        blocked_id, blocked_marker = check_application()
        check_observability(start, blocked_id, blocked_marker)
    if args.action == "down":
        compose("down")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
