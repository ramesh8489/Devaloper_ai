# DevForge AI — Browser Automation & Isolation Security

## 1. Architectural Overview

DevForge AI Phase 7 provides live application inspection, DOM analysis, and automated UI interactions using Playwright Chromium. To prevent browser exploits, memory leaks, and SSRF attacks from compromising the core application backend, browser workloads are decoupled into a dedicated, hardened browser microservice.

```
       +-------------------------------------------------------+
       |                  DevForge Web Backend                 |
       |  - Validates Project Ownership & Target URL           |
       |  - Restricts Previews to Allocated Loopback Port      |
       +-------------------------------------------------------+
                                   |
         Internal HTTP / REST      | (devforge-browser-net)
         X-DevForge-Execution-Token| (Port 8002, Internal Only)
                                   v
       +-------------------------------------------------------+
       |              DevForge Browser Microservice            |
       |              (devforge-browser Container)             |
       |  - Isolated Container Environment (No Host Files)     |
       |  - Pre-installed Playwright Chromium Runtime          |
       |  - Strict Non-Root Execution (devforge:10001)         |
       |  - OS Sandboxing Enabled (Chromium Sandbox Active)    |
       |  - Production TLS Validation (ignore_https_errors=F)  |
       +-------------------------------------------------------+
                                   |
                                   v
             +-------------------------------------------+
             |       Playwright Route Guard (SSRF)       |
             |  - Intercepts all outgoing network calls  |
             |  - Deep DNS Resolution for every hostname |
             |  - Blocks Cloud Metadata (169.254.169.254)|
             |  - Blocks Private IP Ranges (RFC 1918)    |
             |  - Blocks Internal Docker DNS             |
             |  - Audits & Revalidates HTTP 3xx Redirects|
             +-------------------------------------------+
```

---

## 2. Hardening Controls

### 2.1 TLS Certificate Validation
- In development/testing, self-signed certificates are occasionally used. However, production defaults in `ai_engine/browser/browser_manager.py` explicitly enforce:
  ```python
  ignore_https_errors = os.environ.get("DEVFORGE_BROWSER_IGNORE_HTTPS_ERRORS", "False").lower() in ("1", "true")
  ```
- By default, `ignore_https_errors=False`. TLS certificate validation is strictly preserved against man-in-the-middle attacks.

### 2.2 Deep SSRF & DNS Rebinding Route Guard
- Every outbound request initiated by Playwright (including subresources, XHR/Fetch, iframes, stylesheets, scripts) is intercepted via `context.route("**/*", ssrf_guard_route)`.
- Before establishing any network socket, `SSRFValidator` resolves all A and AAAA DNS records and verifies:
  1. The target IP is not loopback (unless targeting the session's designated preview port).
  2. The target IP is not RFC 1918 private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`).
  3. The target IP is not link-local (`169.254.0.0/16`, `fe80::/10`).
  4. The target IP is not cloud metadata (`169.254.169.254`, `169.254.169.253`, `100.100.100.200`, `fd00:ec2::254`).
  5. The target IP is not Carrier-Grade NAT (`100.64.0.0/10`) or reserved/multicast.
  6. The port is not in the restricted port list (sensitive database, SSH, or admin ports).
- Prohibited requests are immediately aborted with `route.abort("blockedbyclient")` and logged to the session's console log audit trail.

### 2.3 Redirect Revalidation
- Attackers frequently bypass SSRF filters by initiating an allowed public request that returns an HTTP 301/302 redirect to an internal endpoint (e.g. `Location: http://169.254.169.254/latest/meta-data/`).
- DevForge AI attaches a response listener (`page.on("response", on_response)`):
  - Any 3xx redirect location header is joined against the response URL and validated through `SSRFValidator.validate_url`.
  - When the browser attempts to follow the redirect, the route-level interceptor re-validates the new target before a connection is opened, halting the redirect chain if unauthorized.

### 2.4 Browser Concurrency & Memory Protection
- Browser automation is resource-intensive on constrained development hardware (Intel i3 / 8GB RAM).
- `BrowserManager` employs a thread-safe execution lock (`_execution_lock`) ensuring browser sessions run sequentially without contending for physical memory.
- In Docker Compose, the `browser-service` container has a hard 2048MB memory ceiling and Json-file logging limits.

### 2.5 Safe Lifecycle Cleanup
- `page`, `context`, and `browser` instances are wrapped inside guaranteed `try ... finally` blocks.
- On task completion, timeout, or uncaught exception, `context.close()` and `browser.close()` are invoked immediately, guaranteeing zero zombie Chromium processes remain on the host.
