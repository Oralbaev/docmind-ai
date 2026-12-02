# Security Policies and Standards

**Status.** Proposed for adoption by the small company operating DocMind AI. Each section cites repository evidence for current controls. The mandatory standards describe what the company must enforce after adoption.

The Product Lead approves policies and accepts business risk. The AppSec Lead maintains the standards and reviews exceptions. The Engineering Lead owns application controls, the Platform Lead owns deployment and operations, and the QA Lead owns test evidence. Customer Support receives and communicates customer reports. The Incident Commander is assigned from the response team when an incident is declared. One person may hold multiple roles. Security-sensitive changes and exceptions require review by a second person. Owners review the policies annually and after significant incidents or architectural changes. Exceptions require a ticket with scope, risk, compensating controls, owner, expiry, and Product Lead approval.

## 1. Authentication and Authorization

**Purpose.** Protect customer accounts, document ownership, and privileged systems.

**Current controls.** Passwords are hashed with bcrypt at cost 12. The API issues HS256 JWTs with a 30-minute production lifetime, verifies the signature and required claims, and checks that the user still exists. Document access and retrieval are scoped to the authenticated user. Browser sign-out clears local state. No server-side token revocation flow or customer MFA is defined. [Security module](../../app/core/security.py) · [Current user dependency](../../app/core/dependencies.py) · [Document routes](../../app/routers/documents.py) · [Vector search](../../app/services/vector_search.py) · [Browser client](../../frontend/src/App.tsx)

- **Mandatory standards.** Protected routes must deny access by default and derive ownership from the authenticated principal. Review list, status, delete, search, and both RAG modes for cross-account isolation. Keep bearer tokens at 30 minutes or less, verify signature and expiry, and provide a documented invalidation procedure for suspected compromise.
- **Mandatory standards.** New single-factor passwords must have at least 15 characters. While bcrypt is used, maintain cost 12 or higher and reject input beyond its 72-byte limit without truncation. Operators must use named least-privilege access with MFA for GitHub and cloud administration. Grafana must be reached through a protected management path and governed by an approved account list.
- **Responsibility and verification.** Engineering and Platform own implementation. QA checks missing, invalid, and expired JWTs and uses two synthetic users to verify owner-only access before security-sensitive releases. AppSec reviews privileged access and MFA evidence quarterly.

## 2. Data Protection

**Purpose.** Protect customer information throughout upload, storage, use by Gemini, and deletion.

**Current controls.** The upload path validates supported formats and size, stores extracted text, vectors and metadata in PostgreSQL, and deletes chunks through the document foreign key. The application does not define a durable raw-file store or server-side chat history. Questions, rewritten queries, retrieved passages and some source metadata can reach Gemini. [Upload and delete](../../app/routers/documents.py) · [Database migration](../../alembic/versions/fef053c273c6_create_initial_tables.py) · [Gemini clients and prompts](../../app/services/llm_service.py) · [Agent nodes](../../app/agent/nodes.py)

- **Mandatory standards.** Treat customer files, chunks, vectors, questions, answers, and traces as Confidential. Treat credentials and password hashes as Restricted. Development and workshops must use synthetic or approved de-identified data. Production credentials and Restricted data must be excluded from AI inputs, preparation fixtures, and routine telemetry.
- **Mandatory standards.** The Product Lead must approve the data classes and use cases sent to Gemini after reviewing provider terms for retention, use, access and deletion. Send only content needed for embedding or answering. Retain indexed customer content while required by the service, honor authorized deletion and documented holds, and age deleted data out of backups on the defined schedule. After a restore, reapply deletion records before reopening access.
- **Responsibility and verification.** Product owns the data and provider decisions. Engineering implements access and deletion controls. AppSec reviews the data-flow register when integrations change. QA verifies cascade deletion and uses mock provider requests to check what leaves the system.

## 3. Encryption and Secret Management

**Purpose.** Protect data in transit and at rest and limit the impact of exposed credentials.

**Current controls.** Caddy is configured as the public edge and forwards internally over HTTP. Gemini credentials and the JWT key are loaded from the environment. SOPS/age ciphertext is checked in and `.env` and `age-key.txt` are Git-ignored. Production storage encryption, authenticated internal TLS, deployment secret custody, and rotation are unverified. [Caddyfile](../../Caddyfile) · [Production Compose](../../docker-compose.prod.yml) · [Settings](../../app/core/config.py) · [Encrypted values](../../secrets.enc.yaml) · [Git ignore rules](../../.gitignore)

- **Mandatory standards.** Public traffic carrying credentials or customer data must use TLS 1.2 or newer. Verify provider certificate validation and require authenticated encryption across hosts and for database traffic that leaves its private segment. Encrypt production disks, databases and backups at rest. Keep documented compensating isolation for any same-host plaintext hop.
- **Mandatory standards.** Use environment-specific, access-controlled secret storage. Keep the age private key separate from ciphertext, limit decryption to named operators, and deliver each container only the credentials it needs. HS256 keys must contain at least 32 random bytes. Track ownership and last rotation for JWT, database, Gemini, and Grafana credentials. Rotate on suspected exposure and test the rotation procedure quarterly. Keep secret values out of source, image builds, scan artifacts, and logs.
- **Responsibility and verification.** Platform maintains the secret inventory and release procedure. AppSec reviews scan results and access records. Platform verifies production TLS and encryption settings at deployment and captures redacted evidence of the rotation test.

## 4. Secure Development and API Security

**Purpose.** Make security requirements testable before high-risk changes reach customers.

**Current controls.** FastAPI validates schemas and bounds upload size, file format and signature, question/query size, and result counts. Auth and RAG are limited per route family and IP, per process. CORS is conditional and uses configured origins. NGINX adds browser headers. The agent uses bounded retries and instructions that treat source passages as untrusted. The grounding checker can fail open on provider failure. [Request middleware](../../app/core/middleware.py) · [API setup](../../app/main.py) · [Document routes](../../app/routers/documents.py) · [RAG schema](../../app/schemas/rag.py) · [NGINX](../../frontend/nginx.conf) · [Agent nodes](../../app/agent/nodes.py)

- **Mandatory standards.** Changes to auth, uploads, RAG, provider data flows or infrastructure must include a trust-boundary review, security acceptance criteria, and peer approval. Keep request schemas, upload limits, allowed file types, parameterized database queries and restricted CORS. Forward client IP metadata only through approved proxies. Define and test resource budgets for parsing, retrieval and provider calls. Apply shared quotas before adding API replicas.
- **Mandatory standards.** Treat model outputs and retrieved text as untrusted inputs to the browser and any downstream decision. Keep authorization in server code, constrain output to expected types, and define a safe response when provider or grounding checks fail. Review public API documentation exposure and WAF exceptions before release. A WAF exception must identify the required route, method, field, justification, and regression checks.
- **Responsibility and verification.** Engineering owns acceptance criteria and code review. AppSec reviews changes at trust boundaries. QA records positive and negative checks covering ownership, upload rejection, request limits, same-origin operation, and RAG provider or grounding failures.

## 5. Vulnerability and Dependency Management

**Purpose.** Detect, prioritize, track, and resolve software and supply-chain findings.

**Current controls.** Security Checks runs Semgrep, Trivy filesystem dependency and secret scans, and pip-audit against `requirements.txt`. The Trivy vulnerability job fails on High and Critical findings. Lab 10 uploads Bandit, Semgrep and pip-audit reports through advisory steps. CI builds API and frontend images. Scheduled full coverage, runtime image scanning, and required GitHub checks are unverified. [Security Checks](../../.github/workflows/security.yml) · [DevSecOps](../../.github/workflows/devsecops.yml) · [CI](../../.github/workflows/ci.yml)

- **Mandatory standards.** Require passing applicable CI and Security Checks on protected branches. Scan source, Python production requirements, the npm lockfile, and shipped images before release. Rescan the deployed dependency and image set at least weekly. Record releases with their commit, image digests, and software bill of materials (SBOM).
- **Mandatory standards.** Track each confirmed finding with the affected version, reachability, severity, owner and due date. Triage Critical findings within one business day. Contain actively exploited findings immediately. Remediate Critical issues within 7 calendar days, High within 14, and Medium within 30, measured from confirmation. Review Low findings in the monthly backlog. Credible exposed credentials trigger incident response immediately.
- **Responsibility and verification.** AppSec triages findings and reviews exceptions. Engineering and Platform own fixes. Check merge settings and scan artifacts per release, then review overdue items monthly. Close findings with a clean rescan or evidence that the affected component was removed.

## 6. Infrastructure Security

**Purpose.** Restrict reachable services and preserve hardened, recoverable deployment settings.

**Current controls.** Production Compose places services on segmented bridge networks and publishes Caddy plus Grafana loopback. Backend and frontend images run with non-root users. API, frontend and migrations use read-only root filesystems, capability drops and no-new-privileges. Several services have resource limits. A supplied UFW script scopes Node Exporter access to the monitoring bridge. [Production Compose](../../docker-compose.prod.yml) · [Backend Dockerfile](../../Dockerfile) · [Frontend Dockerfile](../../frontend/Dockerfile) · [Firewall script](../../scripts/configure-monitoring-firewall.sh)

- **Mandatory standards.** Public ingress must use Caddy and the WAF. Permit host ports 80 and 443 for the edge, with administrative access restricted to an approved private path. Keep data-plane and monitoring ports private. Enforce least-privilege service accounts, separate database roles for runtime and migrations, non-root execution where supported, read-only filesystems, and scoped mounts with documented exceptions.
- **Mandatory standards.** Maintain a reviewed GCP and VM baseline covering IAM, firewall rules, disk encryption, OS patching, image digests, allowed network paths and rollback. Run the WAF in blocking mode. Detection-only windows must have approval, an end time, and checks that confirm restoration of blocking mode.
- **Responsibility and verification.** Platform owns the baseline and release record. AppSec reviews network or WAF changes. Platform compares approved ports, actual GCP/host firewall rules, container privileges, patch versions and WAF mode after each infrastructure release and quarterly.

## 7. Logging and Monitoring

**Purpose.** Detect operational failures and security events while minimizing sensitive telemetry.

**Current controls.** FastAPI emits structured request metrics and events with route templates. Caddy removes request and response header fields from access logs. The WAF records minimal event details. Alloy filters API, edge and host journal events for Loki. Grafana reads Loki and Prometheus. Prometheus and Loki retain local telemetry for up to roughly three days, subject to storage limits and retention processing. The API's completion event omits request ID and user identity. Alert delivery and off-host evidence storage are unverified. [API observability](../../app/core/observability.py) · [Caddy logging](../../Caddyfile) · [WAF logging](../../waf/default.conf.template) · [Alloy](../../monitoring/alloy/config.alloy) · [Loki](../../monitoring/loki/loki.yml) · [Compose](../../docker-compose.prod.yml)

- **Mandatory standards.** Log UTC timestamps, component, event type, outcome and a safe correlation ID for relevant security actions. Avoid payloads, credentials, tokens, source text, and raw query strings. Keep access to routine logs role-restricted. Retain routine telemetry for a target of at least 72 hours under normal volumes and preserve approved incident evidence encrypted off-host for 90 days or an approved hold.
- **Mandatory standards.** Configure alerts routed to a named responder for service unavailability, rising authentication failures or 5xx errors, WAF block surges, and telemetry loss. Use an off-host health check for a VM outage. Review thresholds after false alarms or missed detections.
- **Responsibility and verification.** Platform owns collection and alert routing. AppSec defines the security events and reviews access. Monthly, use a benign test event to verify redaction, correlation, retention, alert delivery and acknowledgement.

## 8. Incident Response

**Purpose.** Coordinate incident triage, containment, recovery, and communication.

**Current controls.** The Lab 12 telemetry stack supplies indicators for service, host, and WAF events. A tested response rota, notification procedure, formal evidence trail, and organization-wide response metrics are unavailable in the repository. [Runtime dashboard](../../monitoring/grafana/dashboards/docmind-runtime.json) · [Lab 12 harness](../../scripts/test_lab12.py)

- **Mandatory standards.** Record customer and monitoring reports in one incident record with UTC timeline, scope, severity, actions, owners, and evidence. **SEV-1** covers credible customer-data exposure, production credential compromise, or a full production outage. **SEV-2** covers material degradation or suspected abuse without credible exposure. **SEV-3** covers low-impact events handled as routine work. During declared coverage, acknowledge SEV-1 within 15 minutes and SEV-2 within 60 minutes. Publish the coverage window and out-of-hours escalation contact.
- **Mandatory standards.** Assign an Incident Commander and preserve time-bounded, access-controlled evidence as early as possible while containing harm. Verify the cause and safeguard affected credentials before recovery. The Product Lead approves external communication with Support and evaluates applicable notification obligations. Complete a blameless SEV-1 or SEV-2 review within five business days of recovery and track actions to closure.
- **Responsibility and verification.** The Incident Commander coordinates scope, decisions and handoffs. Platform and Engineering investigate and recover. AppSec oversees evidence and follow-up. Exercise the plan twice a year and review acknowledgement time, containment decisions, communications and corrective actions. [Tabletop plan](security-workshops.md#2-incident-response-tabletop-exercise)

## 9. Backup and Recovery

**Purpose.** Restore customer service and data following deletion, failed deployment, or host loss.

**Current controls.** Compose persists PostgreSQL, Caddy and monitoring state in named volumes and health-checks service dependencies. The repository contains no backup schedule, off-host backup configuration, or recorded restore drill. [Production Compose](../../docker-compose.prod.yml) · [Development Compose](../../docker-compose.yml)

- **Mandatory standards.** Back up PostgreSQL at least daily. Keep encrypted, access-restricted copies off the production VM for 30 days and watch backup age and failures. Preserve approved Compose, WAF and monitoring configuration, release image references, and secure recovery access to keys and certificates. Verify a usable backup before a production schema change.
- **Mandatory standards.** Target a product RTO of 4 hours and PostgreSQL RPO of 24 hours. Restore telemetry collection within 8 hours and source/build capability within one business day. In an isolated restore, verify pgvector, schema compatibility, representative counts and queries, authorization boundaries, and reapplication of deletion records. Test login, upload, search, RAG and readiness before reopening access.
- **Responsibility and verification.** Platform owns backup jobs and restore execution. QA verifies service and data checks. Product accepts targets and exceptions. Review backup freshness weekly and run a timed restore exercise quarterly and after significant storage changes. Retain restore evidence with achieved RPO, RTO and follow-up actions. [Asset recovery requirements](application-inventory.md#application-inventory)
