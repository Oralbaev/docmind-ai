# Application Inventory and System Map

## Production topology

The production definition targets one GCP Linux VM running Docker Compose. Named zones show Docker network membership and host or external trust boundaries. Solid arrows show traffic or data flow. Dotted arrows show startup and volume dependencies. Services attached to several networks appear once, with their additional memberships labeled.

```mermaid
flowchart TB
    User["Customer browser<br/>React SPA and session JWT"]
    Operator["Platform operator<br/>Host access required"]
    subgraph VM["GCP Linux VM and Docker Compose"]
        subgraph Edge["Edge bridge"]
            Caddy["Caddy<br/>Published 80 and 443"]
            WAF["ModSecurity and OWASP CRS<br/>Default mode On"]
            Caddy -->|"HTTP 8080"| WAF
        end
        subgraph Web["Internal web bridge"]
            WebUI["Unprivileged NGINX<br/>React static assets and API proxy"]
        end
        subgraph App["Internal app bridge"]
            subgraph API["FastAPI container"]
                Router["Auth, Documents and RAG routes<br/>JWT, ownership and request controls"]
                Ingest["PDF, DOCX and TXT parsing<br/>Validation, chunking and embeddings"]
                RAG["Vector search and standard RAG<br/>LangGraph agent runs in-process"]
                Metrics["HTTP metrics and structured events"]
                Router --> Ingest
                Router --> RAG
                Router --> Metrics
            end
        end
        subgraph Data["Internal data bridge"]
            Migrate["One-shot Alembic migration"]
            DB[("PostgreSQL 16 and pgvector")]
            DBVolume[("postgres_data")]
            Migrate -->|"Schema updates"| DB
            DB -.-> DBVolume
        end
        subgraph Monitor["Internal monitoring bridge"]
            Prom["Prometheus<br/>Scrapes and recording rules"]
            Alloy["Grafana Alloy<br/>Filters journal events"]
            Loki["Loki<br/>Filesystem log store"]
            Grafana["Grafana dashboards<br/>Host loopback 3000"]
            Alloy -->|"Filtered logs"| Loki
            Grafana -->|"Queries"| Loki
            Grafana -->|"Queries"| Prom
        end
        subgraph Host["Host services and storage"]
            Journal["systemd-journald<br/>API, Caddy, WAF and OS events"]
            Exporter["Node Exporter<br/>Host bind on monitoring gateway"]
            State[("Caddy and monitoring volumes")]
        end
        WAF -->|"HTTP 8080 via web bridge"| WebUI
        WebUI -->|"HTTP 8000 via app bridge<br/>Strips /api prefix"| Router
        Router -->|"Account and document queries via data bridge"| DB
        Ingest -->|"Metadata, chunks and vectors via data bridge"| DB
        RAG -->|"User-scoped search via data bridge"| DB
        Migrate -.->|"Success required before API starts"| Router
        Prom -->|"Scrapes /metrics on API monitoring interface"| Metrics
        Prom -->|"Scrapes 172.30.12.1 on port 9100"| Exporter
        Metrics -->|"API stdout through Docker journald driver"| Journal
        WAF -->|"Blocks and minimal audit records"| Journal
        Caddy -->|"Filtered access events"| Journal
        Journal -->|"Read-only journal mounts"| Alloy
        Caddy -.-> State
        Prom -.-> State
        Loki -.-> State
        Alloy -.-> State
        Grafana -.-> State
    end
    subgraph Providers["External provider boundary"]
        Embed["Google Gemini Embeddings API"]
        Generate["Google Gemini Generation API"]
        Cert["Public DNS and certificate authority<br/>For a public hostname"]
    end
    User -->|"HTTPS on 443 and HTTP entry on 80"| Caddy
    Operator -->|"Authenticated Grafana UI via VM loopback"| Grafana
    Caddy -->|"Public TLS certificate lifecycle"| Cert
    Ingest -->|"HTTPS on egress bridge<br/>Extracted document chunks"| Embed
    RAG -->|"HTTPS on egress bridge<br/>Questions and rewritten queries"| Embed
    RAG -->|"HTTPS on egress bridge<br/>Questions, source context and agent checks"| Generate
```

- **Public ingress.** Caddy publishes ports 80 and 443 and derives the site from `SITE_ADDRESS`. Production HTTPS is intended for a valid public hostname. Caddy forwards through the WAF to NGINX. FastAPI, PostgreSQL, and the WAF have no published host port. The public API includes registration, login, health, readiness, and FastAPI documentation endpoints. NGINX blocks `/metrics` and `/api/metrics`. [Production Compose](../../docker-compose.prod.yml) · [Caddyfile](../../Caddyfile) · [NGINX configuration](../../frontend/nginx.conf) · [API entry point](../../app/main.py)
- **User and provider boundaries.** The API derives the user from a verified JWT and scopes document access and retrieval by user ID. The browser keeps the token in `sessionStorage` and the conversation in page state. Gemini receives text during upload and search or RAG. Generation requests can include filenames and source passages. Restricted credentials and password hashes stay outside the intended Gemini data flow. [JWT dependency](../../app/core/dependencies.py) · [Browser client](../../frontend/src/App.tsx) · [Document API](../../app/routers/documents.py) · [RAG service](../../app/services/rag_service.py) · [Agent nodes](../../app/agent/nodes.py)
- **Operations boundary.** The API joins the `app`, `data`, `egress`, and `monitoring` networks. Grafana joins `monitoring` and `grafana_loopback` and publishes a loopback port. Loki and Prometheus use network isolation in this configuration. Node Exporter uses host networking and a read-only host filesystem mount. The supplied UFW rule permits scrapes from the monitoring bridge when applied to the VM. The host management access path is unspecified in the repository. [Production Compose](../../docker-compose.prod.yml) · [Firewall script](../../scripts/configure-monitoring-firewall.sh) · [Loki settings](../../monitoring/loki/loki.yml) · [Node Exporter settings](../../monitoring/node-exporter/web.yml)

## Development, build, and release topology

```mermaid
flowchart LR
    subgraph Workstation["Developer or Linux test workstation"]
        Dev["Developer"]
        Local["Development Compose or Vite with local API"]
        Lab12["Lab 12 Linux/systemd Compose override and test harness"]
        Eval["Offline tests and optional live evaluation"]
        Dev --> Local
        Dev --> Lab12
        Dev --> Eval
    end
    subgraph GitHub["GitHub source and automation boundary"]
        Repo[("Git repository<br/>Code, migrations, config and SOPS ciphertext")]
        CI["GitHub Actions<br/>CI, Security Checks and DevSecOps"]
        Reports[("Security reports artifact")]
        Repo -->|"Checkout"| CI
        CI -->|"Lab 10 JSON reports"| Reports
    end
    subgraph Release["Operator-controlled deployment boundary"]
        Age["SOPS and age<br/>Separate private key"]
        Runtime["Release inputs<br/>Tagged images and runtime environment"]
        Prod["Production Docker Compose on GCP"]
        Runtime -->|"Images and environment variables"| Prod
    end
    Packages["PyPI, npm and public container images"]
    Google["Google Gemini API"]
    Dev -->|"Push and pull request"| Repo
    Packages -->|"Build dependencies"| CI
    Packages -->|"Build or pull dependencies"| Local
    Packages -->|"Supporting service images"| Prod
    Repo -->|"Encrypted database values"| Age
    Repo -->|"Source and configuration"| Runtime
    Local -->|"When making live AI requests"| Google
    Lab12 -->|"Live application checks"| Google
    Eval -->|"Only during live evaluation"| Google
```

Default development Compose runs PostgreSQL, Alembic, FastAPI, and NGINX/React. It publishes the web app at `127.0.0.1:3000` and PostgreSQL at `127.0.0.1:5433`. The alternative Vite workflow proxies to a separately running local API. The Lab 12 override builds local images and binds Caddy and Grafana to host loopback ports `18080` and `13000`. CI builds and tests images. Production Compose consumes local tags `docmind-api:prod` and `docmind-frontend:prod`. The source-to-release edge shows the operator handoff implied by those inputs. No registry publishing, production deployment, or SOPS-to-environment automation is defined in GitHub Actions. [Development Compose](../../docker-compose.yml) · [Vite proxy](../../frontend/vite.config.ts) · [Lab 12 Compose](../../docker-compose.lab12.yml) · [CI](../../.github/workflows/ci.yml) · [Production Compose](../../docker-compose.prod.yml)

## Application Inventory

Owner roles and recovery requirements are proposed. **Critical** assets block core service or put customer data at risk if lost. **High** assets materially affect delivery, defense, or incident response. **Medium** assets support development or diagnosis. **Public** data is intended for publication. **Internal** data covers source, configuration, and routine telemetry. **Confidential** data includes customer content, filenames, queries, vectors, account emails, and incident evidence. **Restricted** data includes passwords, hashes, tokens, API keys, and private keys. Use the highest applicable class. Exposure and authentication summarize the repository configuration. Risks indicate gaps or plausible failure modes.

| Application name | Owner | Business purpose | Business criticality | Data classification | Hosting environment | Internet exposure | Dependencies | Authentication method | Recovery requirements | Known security risks |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| React SPA and NGINX | Engineering Lead | Customer login, document library and chat | Critical | Public assets, Confidential content, Restricted JWT | Customer browser and Docker on GCP or local host | Public via edge in production, local web port in dev | WAF in production, FastAPI | Static assets public, bearer JWT for protected API calls | Redeploy known-good frontend within 4 h | Browser script compromise could expose the session token. Security headers in NGINX omit CSP |
| FastAPI | Engineering Lead | Identity, document lifecycle, search and orchestration | Critical | Confidential customer data, Restricted credentials and tokens | Docker on GCP or local host | Routed public API, container port private | PostgreSQL, migrations, Gemini, NGINX | Email/password at login, JWT and per-user checks on protected routes | Redeploy within 4 h, verify auth, ownership and readiness | In-process rate limits cover auth/RAG only. No token revocation flow is defined. API docs and health routes are unauthenticated |
| Parsing and chunking | Engineering Lead | Extract and index supported document formats | Critical | Confidential source files and extracted text | Inside FastAPI | Through authenticated upload | PyMuPDF, python-docx, Gemini Embeddings, PostgreSQL | Inherits bearer JWT and owner binding | Restore indexing within 4 h, verify safe handling with a test upload | Untrusted parsing and resource exhaustion. The parser runs in a thread and the 500 extracted-page check follows parsing |
| Standard RAG, vector search and LangGraph | Engineering Lead | Retrieve passages and generate grounded answers | Critical | Confidential queries, chunks, filenames, answers and traces | Inside FastAPI | Through authenticated search and RAG endpoints | pgvector, Gemini Embeddings and Generation | Inherits JWT and user-scoped SQL retrieval | Recover within 4 h where provider is available, verify both RAG modes | Prompt injection and bad grounding. Grader may retain candidates and checker may accept an answer if unavailable |
| PostgreSQL 16, pgvector and `postgres_data` | Platform Lead | Persist users, metadata, chunks and vectors | Critical | Confidential customer data, Restricted password hashes | Docker volume on GCP or local host | Private production bridge, dev loopback only | VM, Docker, Alembic | PostgreSQL credentials via environment and DSN | RTO 4 h, RPO 24 h, restore pgvector and data | Single volume on one host, application-enforced ownership, backup and disk encryption unverified |
| Alembic migration job | Platform Lead | Version and upgrade the database schema | High | Internal schema, Restricted environment credentials | One-shot Compose container | None published | API image and PostgreSQL | PostgreSQL credentials via DSN | Recover within product RTO using a compatible image and verified schema | Shares the API environment, including secrets it does not need. Failed migration blocks startup |
| Caddy and TLS state | Platform Lead | Terminate public TLS and forward traffic | Critical | Public certificates, Restricted TLS private keys, Internal filtered telemetry | Docker on GCP | Host 80/443 in production | DNS and CA for public TLS, WAF, `caddy_data` and `caddy_config` | Public HTTPS with server identity, application auth downstream | Restore service and recover or reissue TLS within 4 h | Certificate or DNS failure, private key exposure, and single-host outage |
| Public DNS and certificate authority | Platform Lead | Resolve the public hostname and establish server identity | Critical | Public DNS records and certificates, Restricted admin access | External provider for hostname-based production TLS | Public DNS and certificate endpoints | Site domain, Caddy and certificate validation | Domain control for issuance. DNS administration method unverified | Recover DNS control or reissue the certificate within product RTO | Domain expiry, DNS changes and certificate issuance failures |
| NGINX ModSecurity and OWASP CRS | Platform Lead | Apply WAF inspection on the public request path | Critical | In-flight Confidential content and Restricted credentials, Internal event metadata | Docker on GCP and Lab 12 test host | Through Caddy, no direct publication | Caddy, NGINX frontend, CRS and local exclusions | Private proxy hop with network isolation | Restore within 4 h in blocking mode and verify approved exclusions | False positives, overbroad exceptions, or unapproved detection-only operation |
| GCP VM, Docker and host networking | Platform Lead | Host Linux, containers, volumes and networking | Critical | Restricted runtime credentials and host access, Confidential storage | GCP infrastructure | Compose publishes edge ports and Grafana loopback. Cloud firewall and management settings are unverified | GCP compute, disk, DNS and container images | Host/cloud administrative method unspecified | Rebuild VM and restore product within 4 h, product data RPO 24 h | Single failure domain. Cloud IAM, firewall and disk controls need verification |
| Google Gemini APIs | Engineering Lead | Embed text and generate or check answers | Critical | Confidential document text and questions, Restricted API key | External Google service | External HTTPS called by the backend | Provider availability, quota, egress and credentials | Gemini API key from server environment | Escalate provider outage and verify ingestion and RAG after recovery | Data transfer and vendor retention terms need review. Provider failure and quota exhaustion affect service |
| systemd-journald | Platform Lead | Collect selected container and host events | High | Internal telemetry, possibly Confidential host messages before filtering | Linux host | None | Docker journald driver and OS | Host file permissions | Restore collection within 8 h and export incident records when needed | Host loss or rotation can remove evidence. Host journal settings require deployment verification |
| Grafana Alloy | Platform Lead | Filter and forward journal events | High | Internal telemetry, possibly Confidential raw host messages | Docker on GCP | None published | Read-only journals, access group and Loki | Host group access for reads, private HTTP to Loki | Recreate within 8 h and verify pipeline | Journal permissions, filtering errors or ingestion limits can create gaps |
| Loki | Platform Lead | Query and retain filtered log events | High | Internal telemetry, Confidential when elevated to incident evidence | Docker on GCP with `loki_data` | Private monitoring bridge | Alloy, Grafana and local storage | Loki auth disabled, private HTTP | Restore ingestion within 8 h and preserve exported incident evidence separately | Same-host evidence loss, configured 72 h retention, and reliance on network isolation |
| Prometheus | Platform Lead | Store metrics and compute request/error rates | High | Internal service and host telemetry | Docker on GCP with `prometheus_data` | Private monitoring bridge | API metrics and Node Exporter | Private HTTP, no configured service authentication | Restore scrapes within 8 h and verify target health | Same-host visibility loss and no configured alert delivery. Retention is capped at 3 days or 384 MB |
| Node Exporter | Platform Lead | Export VM CPU, memory, filesystem and network metrics | Medium | Internal host telemetry | Host-networked container on GCP or Lab 12 host | Monitoring gateway `172.30.12.1:9100` | Linux collectors, monitoring bridge and supplied firewall rule | Network-scoped HTTP, no configured application authentication | Restore target within 8 h with approved bind and firewall | Host filesystem read access and loss of visibility if bridge or firewall settings drift |
| Grafana | Platform Lead | Operator view of service health and security events | High | Internal telemetry and Restricted admin credential | Docker on GCP with `grafana_data` | Host loopback only | Loki, Prometheus and dashboard provisioning | Password login, anonymous access and self-signup disabled | Rebuild within 8 h, reapply provisioning and validate both data sources | Shared admin credential risk, dependence on host access and same-host visibility |
| GitHub repository and Actions | Engineering Lead | Source review, test, scan, build and report | High | Internal engineering assets and reports, Restricted encrypted credential material | GitHub and hosted runners | GitHub SaaS, access settings outside repo | GitHub identities, runners, package and image sources | GitHub identities and workflow token with `contents: read` | Recover source and approved release reference within one business day | Unverified required checks, mutable action tags, and advisory Lab 10 scan steps |
| Package and image sources | Platform Lead | Supply Python, Node and base/supporting container dependencies | High | Public packages and images | PyPI, npm and public image registries | Public registries used by builders or deployers | Registry availability, requirement pins, lockfile and image tags | No private registry credentials configured | Keep approved build inputs and a known-good release for one business day recovery | Upstream compromise and mutable tags can change artifact contents |
| SOPS/age and runtime environment | Platform Lead | Store encrypted database values and supply service credentials | Critical | Restricted | Tracked ciphertext and operator-controlled environment | No runtime secret endpoint defined | age key custody, encrypted file, deployment environment | Decryption requires the age private key. Credential entry happens outside CI | Restore authorized secret access or rotate within 4 h | Key loss, plaintext exposure during handling and unverified rotation |
| Local development, tests and evaluation | QA Lead | Validate changes and compare retrieval or RAG | Medium | Internal fixtures and results, Confidential if real documents are used, Restricted live keys | Developer workstation, GitHub CI, Linux Lab 12 test host | Default Compose and Lab 12 published ports are loopback. Vite dev mode binds all interfaces | Python, Node, Docker, and isolated PostgreSQL/Gemini for live tests | Application auth for live API tests, database credentials and provider key for live evaluation | Recreate within one business day using fixtures and tracked configuration | Accidental use of live credentials or customer documents. Live evaluation can send text to Gemini |

**Recovery notation.** RTO is the maximum target time to restore service after disruption. RPO is the maximum target data loss measured in time. Stateless services are rebuilt from approved configuration and images. Recovery targets are consolidated in the backup and recovery policy. [Security Policies and Standards](security-policies.md#9-backup-and-recovery)
