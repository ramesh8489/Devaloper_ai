"""Security rules, AST analyzers, secret detection, and dependency auditing for DevForge AI."""

from __future__ import annotations

import ast
import re
import uuid
from pathlib import Path
from typing import Any

from ai_engine.security.contracts import (
    ConfidenceLevel,
    DependencyAuditItem,
    FindingCategory,
    FindingStatus,
    SecurityFindingDoc,
    SeverityLevel,
)


def redact_secret(text: str, secret: str) -> str:
    """Redacts secret occurrences from evidence strings."""
    if not secret or len(secret) < 4:
        return text
    # Show first 2 and last 2 characters if long enough
    if len(secret) > 8:
        redacted = f"{secret[:2]}...***REDACTED***...{secret[-2:]}"
    else:
        redacted = "***REDACTED***"
    return text.replace(secret, redacted)


# ---------------------------------------------------------------------------
# 1. Secret & Credential Detection
# ---------------------------------------------------------------------------

SECRET_PATTERNS = [
    (
        r"(?i)(?:aws_access_key_id|aws_secret_access_key|aws_key)\s*[:=]\s*['\"](AKIA[0-9A-Z]{16})['\"]",
        "AWS Access Key ID exposed in code",
        SeverityLevel.CRITICAL,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"AKIA[0-9A-Z]{16}",
        "Exposed AWS Access Key pattern",
        SeverityLevel.CRITICAL,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"(?i)(?:api[_-]?key|apikey|secret[_-]?key)\s*[:=]\s*['\"]([A-Za-z0-9_\-]{24,})['\"]",
        "Hardcoded API key or secret token",
        SeverityLevel.HIGH,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"AIza[0-9A-Za-z-_]{35}",
        "Google API Key exposed in source code",
        SeverityLevel.HIGH,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"ghp_[A-Za-z0-9_]{36,}",
        "GitHub Personal Access Token exposed",
        SeverityLevel.CRITICAL,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"xox[baprs]-[0-9A-Za-z]{10,48}",
        "Slack Token exposed in source code",
        SeverityLevel.HIGH,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----",
        "Private cryptographic key embedded in file",
        SeverityLevel.CRITICAL,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"(?i)(?:password|passwd|pwd)\s*[:=]\s*['\"]([^'\"]{6,})['\"]",
        "Hardcoded password assignment in source code",
        SeverityLevel.HIGH,
        FindingCategory.SECRET_LEAK,
    ),
    (
        r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}",
        "Hardcoded JWT token in source code",
        SeverityLevel.MEDIUM,
        FindingCategory.SECRET_LEAK,
    ),
]


class SecretScanner:
    """Scans text content for hardcoded secrets, keys, and tokens with safe redaction."""

    @staticmethod
    def scan_file(file_path: str, content: str) -> list[SecurityFindingDoc]:
        findings: list[SecurityFindingDoc] = []
        lines = content.splitlines()

        for pattern, title, severity, category in SECRET_PATTERNS:
            for idx, line in enumerate(lines, start=1):
                # Ignore test fixtures or already redacted lines
                if "REDACTED" in line or "dummy" in line.lower() or "example" in line.lower():
                    continue

                match = re.search(pattern, line)
                if match:
                    raw_secret = match.group(1) if match.groups() else match.group(0)
                    evidence_line = redact_secret(line.strip(), raw_secret)

                    findings.append(
                        SecurityFindingDoc(
                            id=f"sec-leak-{uuid.uuid4().hex[:8]}",
                            file_path=file_path,
                            line_start=idx,
                            line_end=idx,
                            severity=severity,
                            confidence=ConfidenceLevel.CONFIRMED,
                            category=category,
                            title=title,
                            description=f"Potential credential or token identified on line {idx}.",
                            evidence=evidence_line[:200],
                            potential_impact="Exposure of sensitive credentials enables unauthorized API access or privilege escalation.",
                            recommended_remediation="Move credentials to environment variables or a secure secret manager like Vault.",
                            scanner_source="secret_scanner",
                            status=FindingStatus.OPEN,
                        )
                    )
        return findings


# ---------------------------------------------------------------------------
# 2. Python AST Security & Code Quality Analyzer
# ---------------------------------------------------------------------------

class PythonASTSecurityAnalyzer(ast.NodeVisitor):
    """Deep structural inspection of Python source code using AST."""

    def __init__(self, file_path: str, lines: list[str]) -> None:
        self.file_path = file_path
        self.lines = lines
        self.findings: list[SecurityFindingDoc] = []
        self.total_functions = 0
        self.documented_functions = 0
        self.typed_functions = 0
        self.complexity_scores: list[int] = []
        self._current_func_complexity = 0
        self._in_func = False

    def get_line_snippet(self, lineno: int | None) -> str:
        if lineno is not None and 1 <= lineno <= len(self.lines):
            return self.lines[lineno - 1].strip()
        return ""

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.total_functions += 1
        # Docstring check
        if ast.get_docstring(node):
            self.documented_functions += 1
        elif not node.name.startswith("_"):
            self.findings.append(
                SecurityFindingDoc(
                    id=f"qual-doc-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=node.lineno,
                    severity=SeverityLevel.LOW,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.DOCUMENTATION,
                    title=f"Missing docstring on public function '{node.name}'",
                    description=f"Public function '{node.name}' lacks documentation explaining its arguments, return type, and purpose.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Reduced maintainability and higher onboarding friction for software engineers.",
                    recommended_remediation=f"Add a descriptive docstring to '{node.name}'.",
                    scanner_source="ast_quality_analyzer",
                )
            )

        # Type hints check
        has_return = node.returns is not None
        has_arg_types = all(arg.annotation is not None for arg in node.args.args if arg.arg != "self" and arg.arg != "cls")
        if has_return and has_arg_types:
            self.typed_functions += 1
        elif not node.name.startswith("_") and len(node.args.args) > 1:
            self.findings.append(
                SecurityFindingDoc(
                    id=f"qual-type-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=node.lineno,
                    severity=SeverityLevel.INFORMATIONAL,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.TYPE_SAFETY,
                    title=f"Missing type annotations on function '{node.name}'",
                    description=f"Function '{node.name}' lacks parameter or return type annotations.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Type ambiguity increases regression risk and prevents static type checking with Mypy.",
                    recommended_remediation="Add PEP 484 type annotations for arguments and return types.",
                    scanner_source="ast_quality_analyzer",
                )
            )

        prev_in_func = self._in_func
        prev_complexity = self._current_func_complexity
        self._in_func = True
        self._current_func_complexity = 1  # Base complexity

        self.generic_visit(node)

        self.complexity_scores.append(self._current_func_complexity)
        if self._current_func_complexity > 10:
            self.findings.append(
                SecurityFindingDoc(
                    id=f"qual-cplx-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    severity=SeverityLevel.MEDIUM if self._current_func_complexity > 15 else SeverityLevel.LOW,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.COMPLEXITY,
                    title=f"High cyclomatic complexity in '{node.name}' (score: {self._current_func_complexity})",
                    description=f"Function has {self._current_func_complexity} decision paths. Functions with complexity > 10 are error-prone.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="High cognitive load, difficult test coverage, and frequent edge-case bugs.",
                    recommended_remediation="Refactor by breaking down complex branching into smaller helper functions.",
                    scanner_source="ast_quality_analyzer",
                )
            )

        self._in_func = prev_in_func
        self._current_func_complexity = prev_complexity

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        # Treat async functions identically to standard functions
        self.visit_FunctionDef(node)  # type: ignore[arg-type]

    # Complexity branching nodes
    def visit_If(self, node: ast.If) -> None:
        if self._in_func:
            self._current_func_complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        if self._in_func:
            self._current_func_complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        if self._in_func:
            self._current_func_complexity += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if self._in_func:
            self._current_func_complexity += 1

        # Check for bare except: or except Exception: pass
        is_bare = node.type is None
        is_generic_pass = False
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            is_generic_pass = True

        if is_bare or is_generic_pass:
            self.findings.append(
                SecurityFindingDoc(
                    id=f"qual-err-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    severity=SeverityLevel.MEDIUM if is_bare else SeverityLevel.LOW,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.ERROR_HANDLING,
                    title="Silent exception suppression / bare except" if is_bare else "Empty exception handler (pass)",
                    description="Exception is swallowed without logging or handling, masking critical runtime errors.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Silent failure state causes unexpected data corruption and prevents debugging.",
                    recommended_remediation="Catch specific exception classes and log the error trace appropriately.",
                    scanner_source="ast_quality_analyzer",
                )
            )

        self.generic_visit(node)

    # Security flaws in function calls
    def visit_Call(self, node: ast.Call) -> None:
        func_name = self._resolve_call_name(node.func)

        # 1. Subprocess shell=True
        if func_name in ("subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call", "subprocess.check_output"):
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    # Check if command is not a plain string literal
                    self.findings.append(
                        SecurityFindingDoc(
                            id=f"sec-subproc-{uuid.uuid4().hex[:8]}",
                            file_path=self.file_path,
                            line_start=node.lineno,
                            line_end=getattr(node, "end_lineno", node.lineno),
                            severity=SeverityLevel.HIGH,
                            confidence=ConfidenceLevel.CONFIRMED,
                            category=FindingCategory.SUBPROCESS_INJECTION,
                            title="Unsafe subprocess invocation with shell=True",
                            description="Executing commands with shell=True invites arbitrary command injection if arguments contain user input.",
                            evidence=self.get_line_snippet(node.lineno),
                            potential_impact="Remote code execution on host or container environment.",
                            recommended_remediation="Pass structured argument list [cmd, arg1, arg2] with shell=False.",
                            scanner_source="ast_security_analyzer",
                        )
                    )

        # 2. Insecure Deserialization: pickle
        if func_name in ("pickle.loads", "pickle.load", "_pickle.loads", "_pickle.load"):
            self.findings.append(
                SecurityFindingDoc(
                    id=f"sec-deser-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    severity=SeverityLevel.HIGH,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.INSECURE_DESERIALIZATION,
                    title="Insecure deserialization using pickle",
                    description="Python pickle deserialization can instantiate arbitrary objects and execute malicious bytecode via __reduce__.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Arbitrary code execution upon parsing untrusted input payloads.",
                    recommended_remediation="Use secure serialization formats like JSON, MessagePack, or Protocol Buffers.",
                    scanner_source="ast_security_analyzer",
                )
            )

        # 3. Unsafe YAML loading
        if func_name in ("yaml.load",):
            has_safe_loader = any(
                kw.arg == "Loader" and "Safe" in self._resolve_call_name(kw.value)
                for kw in node.keywords
            )
            if not has_safe_loader:
                self.findings.append(
                    SecurityFindingDoc(
                        id=f"sec-yaml-{uuid.uuid4().hex[:8]}",
                        file_path=self.file_path,
                        line_start=node.lineno,
                        line_end=getattr(node, "end_lineno", node.lineno),
                        severity=SeverityLevel.HIGH,
                        confidence=ConfidenceLevel.CONFIRMED,
                        category=FindingCategory.INSECURE_DESERIALIZATION,
                        title="Unsafe YAML loading without SafeLoader",
                        description="yaml.load without yaml.SafeLoader can instantiate arbitrary Python objects.",
                        evidence=self.get_line_snippet(node.lineno),
                        potential_impact="Arbitrary object creation leading to code execution.",
                        recommended_remediation="Use yaml.safe_load(data) or specify Loader=yaml.SafeLoader.",
                        scanner_source="ast_security_analyzer",
                    )
                )

        # 4. Code Execution: eval / exec
        if func_name in ("eval", "exec"):
            self.findings.append(
                SecurityFindingDoc(
                    id=f"sec-eval-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    severity=SeverityLevel.CRITICAL,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.SUBPROCESS_INJECTION,
                    title=f"Dangerous dynamic code evaluation using {func_name}()",
                    description=f"{func_name}() evaluates arbitrary strings as Python expressions at runtime.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Full application compromise and arbitrary code execution.",
                    recommended_remediation="Replace dynamic evaluation with static data lookups, dispatch tables, or ast.literal_eval.",
                    scanner_source="ast_security_analyzer",
                )
            )

        # 5. SQL Injection via raw execute
        if func_name.endswith(".execute") or func_name.endswith(".raw"):
            if node.args:
                query_arg = node.args[0]
                is_dangerous = False
                if isinstance(query_arg, ast.JoinedStr):  # f"SELECT... {var}"
                    is_dangerous = True
                elif isinstance(query_arg, ast.BinOp) and isinstance(query_arg.op, (ast.Add, ast.Mod)):
                    is_dangerous = True
                elif isinstance(query_arg, ast.Call) and self._resolve_call_name(query_arg.func).endswith(".format"):
                    is_dangerous = True

                if is_dangerous:
                    self.findings.append(
                        SecurityFindingDoc(
                            id=f"sec-sqli-{uuid.uuid4().hex[:8]}",
                            file_path=self.file_path,
                            line_start=node.lineno,
                            line_end=getattr(node, "end_lineno", node.lineno),
                            severity=SeverityLevel.CRITICAL,
                            confidence=ConfidenceLevel.CONFIRMED,
                            category=FindingCategory.SQL_INJECTION,
                            title="Potential SQL Injection in database query",
                            description="SQL query constructed via string concatenation, formatting, or f-string instead of parameterized placeholders.",
                            evidence=self.get_line_snippet(node.lineno),
                            potential_impact="Database takeover, data exfiltration, or table drop via injected SQL fragments.",
                            recommended_remediation="Use parameterized queries with placeholder syntax: cursor.execute('SELECT ... WHERE id = %s', [user_id]).",
                            scanner_source="ast_security_analyzer",
                        )
                    )

        # 6. Weak Cryptography: MD5 or SHA1
        if func_name in ("hashlib.md5", "hashlib.sha1"):
            self.findings.append(
                SecurityFindingDoc(
                    id=f"sec-crypto-{uuid.uuid4().hex[:8]}",
                    file_path=self.file_path,
                    line_start=node.lineno,
                    line_end=getattr(node, "end_lineno", node.lineno),
                    severity=SeverityLevel.MEDIUM,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.WEAK_AUTH,
                    title=f"Use of broken or weak cryptographic hash function ({func_name})",
                    description=f"{func_name} is cryptographically broken and vulnerable to collision and pre-image attacks.",
                    evidence=self.get_line_snippet(node.lineno),
                    potential_impact="Weak hashes can be cracked or forged by adversaries.",
                    recommended_remediation="Use SHA-256 (hashlib.sha256) for digests or Argon2 / bcrypt for passwords.",
                    scanner_source="ast_security_analyzer",
                )
            )

        # 7. Sensitive logging
        if any(func_name.startswith(p) for p in ("logging.", "logger.")):
            arg_str = self.get_line_snippet(node.lineno).lower()
            if any(s in arg_str for s in ("password", "passwd", "secret", "token", "auth_header", "private_key")):
                self.findings.append(
                    SecurityFindingDoc(
                        id=f"sec-log-{uuid.uuid4().hex[:8]}",
                        file_path=self.file_path,
                        line_start=node.lineno,
                        line_end=getattr(node, "end_lineno", node.lineno),
                        severity=SeverityLevel.MEDIUM,
                        confidence=ConfidenceLevel.HIGH,
                        category=FindingCategory.SENSITIVE_LOGGING,
                        title="Potential sensitive data exposure in application log",
                        description="Log statement appears to output passwords, auth tokens, or secret variables.",
                        evidence=self.get_line_snippet(node.lineno),
                        potential_impact="Credentials leaked to application log files, telemetry aggregators, or terminal consoles.",
                        recommended_remediation="Sanitize or redact sensitive variables before logging.",
                        scanner_source="ast_security_analyzer",
                    )
                )

        self.generic_visit(node)

    def _resolve_call_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            val = self._resolve_call_name(node.value)
            return f"{val}.{node.attr}" if val else node.attr
        return ""


# ---------------------------------------------------------------------------
# 3. JavaScript / TypeScript Security & Quality Analyzer
# ---------------------------------------------------------------------------

JS_PATTERNS = [
    (
        r"dangerouslySetInnerHTML\s*=\s*\{\s*\{\s*__html\s*:",
        "Cross-Site Scripting (XSS) risk via dangerouslySetInnerHTML",
        SeverityLevel.HIGH,
        FindingCategory.XSS,
        "Directly injecting raw HTML bypasses React's automatic DOM sanitization.",
        "Sanitize HTML with DOMPurify before injection or render structured components.",
    ),
    (
        r"(?:\.innerHTML|\.outerHTML)\s*=\s*(?!['\"][^'\"]*['\"])",
        "DOM XSS risk via innerHTML assignment",
        SeverityLevel.HIGH,
        FindingCategory.XSS,
        "Assigning dynamic content to innerHTML allows script injection.",
        "Use textContent, innerText, or safe templating libraries.",
    ),
    (
        r"(?i)child_process\.(?:exec|execSync)\s*\(\s*`[^`]*\${",
        "Command Injection in child_process.exec with template string",
        SeverityLevel.CRITICAL,
        FindingCategory.SUBPROCESS_INJECTION,
        "Executing dynamic shell strings with template expressions allows command injection.",
        "Use child_process.execFile or child_process.spawn with an array of arguments.",
    ),
    (
        r"(?i)eval\s*\(",
        "Use of eval() in JavaScript/TypeScript",
        SeverityLevel.CRITICAL,
        FindingCategory.SUBPROCESS_INJECTION,
        "eval() executes arbitrary strings in the current JavaScript execution context.",
        "Refactor to parse structured JSON or use object property mappings.",
    ),
    (
        r"(?i)cors\s*\(\s*\{[^}]*origin\s*:\s*(?:true|['\"]\s*\*?\s*['\"])[^}]*credentials\s*:\s*true",
        "Insecure CORS configuration (wildcard/open origin with credentials)",
        SeverityLevel.HIGH,
        FindingCategory.CORS_MISCONFIGURATION,
        "Allowing credentials with wildcard or untrusted origins allows cross-origin credential theft.",
        "Restrict origin to explicit trusted domains when credentials are enabled.",
    ),
]


class JSSecurityAnalyzer:
    """Analyzes JavaScript and TypeScript files using high-precision regex and AST heuristics."""

    @staticmethod
    def scan_file(file_path: str, content: str) -> list[SecurityFindingDoc]:
        findings: list[SecurityFindingDoc] = []
        lines = content.splitlines()

        for pattern, title, severity, category, desc, remediate in JS_PATTERNS:
            for idx, line in enumerate(lines, start=1):
                # Ignore comments
                stripped = line.strip()
                if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
                    continue

                if re.search(pattern, line):
                    findings.append(
                        SecurityFindingDoc(
                            id=f"js-find-{uuid.uuid4().hex[:8]}",
                            file_path=file_path,
                            line_start=idx,
                            line_end=idx,
                            severity=severity,
                            confidence=ConfidenceLevel.CONFIRMED,
                            category=category,
                            title=title,
                            description=desc,
                            evidence=line.strip()[:200],
                            potential_impact="Client-side script execution, session hijacking, or server-side command execution.",
                            recommended_remediation=remediate,
                            scanner_source="js_security_analyzer",
                        )
                    )
        return findings


# ---------------------------------------------------------------------------
# 4. Dockerfile Security Analyzer
# ---------------------------------------------------------------------------

class DockerSecurityAnalyzer:
    """Analyzes Dockerfiles for privilege escalation and configuration vulnerabilities."""

    @staticmethod
    def scan_dockerfile(file_path: str, content: str) -> list[SecurityFindingDoc]:
        findings: list[SecurityFindingDoc] = []
        lines = content.splitlines()

        has_user_directive = False
        runs_as_root = False
        has_healthcheck = False

        for idx, line in enumerate(lines, start=1):
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue

            upper = clean.upper()

            # USER directive
            if upper.startswith("USER "):
                has_user_directive = True
                user_val = clean.split()[1].lower()
                if user_val in ("root", "0"):
                    runs_as_root = True
                    findings.append(
                        SecurityFindingDoc(
                            id=f"doc-root-{uuid.uuid4().hex[:8]}",
                            file_path=file_path,
                            line_start=idx,
                            line_end=idx,
                            severity=SeverityLevel.HIGH,
                            confidence=ConfidenceLevel.CONFIRMED,
                            category=FindingCategory.INSECURE_DOCKER,
                            title="Container explicitly configured to run as root",
                            description="Running container processes as root increases blast radius upon container breakout.",
                            evidence=clean,
                            potential_impact="Host filesystem compromise if container breakout vulnerability exists.",
                            recommended_remediation="Switch to a non-root user using 'USER appuser' or 'USER 1000:1000'.",
                            scanner_source="docker_security_analyzer",
                        )
                    )

            # HEALTHCHECK directive
            if upper.startswith("HEALTHCHECK "):
                has_healthcheck = True

            # ADD vs COPY
            if upper.startswith("ADD ") and not ("http://" in clean or "https://" in clean or ".tar" in clean):
                findings.append(
                    SecurityFindingDoc(
                        id=f"doc-add-{uuid.uuid4().hex[:8]}",
                        file_path=file_path,
                        line_start=idx,
                        line_end=idx,
                        severity=SeverityLevel.LOW,
                        confidence=ConfidenceLevel.CONFIRMED,
                        category=FindingCategory.INSECURE_DOCKER,
                        title="Use of ADD instead of COPY for local files",
                        description="ADD has unexpected behaviors such as automatic tar extraction and remote URL fetching.",
                        evidence=clean,
                        potential_impact="Unintended archive extraction or file overwrite.",
                        recommended_remediation="Use COPY for local files; reserve ADD only for auto-extracting tar archives.",
                        scanner_source="docker_security_analyzer",
                    )
                )

            # Sensitive files copied into image
            if upper.startswith("COPY ") or upper.startswith("ADD "):
                for sensitive in (".env", "id_rsa", "credentials.json", "secret"):
                    if sensitive in clean.lower():
                        findings.append(
                            SecurityFindingDoc(
                                id=f"doc-sens-{uuid.uuid4().hex[:8]}",
                                file_path=file_path,
                                line_start=idx,
                                line_end=idx,
                                severity=SeverityLevel.CRITICAL,
                                confidence=ConfidenceLevel.CONFIRMED,
                                category=FindingCategory.SECRET_LEAK,
                                title=f"Sensitive file '{sensitive}' copied into Docker image",
                                description=f"Copying '{sensitive}' into a Docker image bakes secrets into layer history.",
                                evidence=clean,
                                potential_impact="Anyone with image read access can extract secrets and keys.",
                                recommended_remediation="Add sensitive files to .dockerignore and supply at runtime via secrets mount.",
                                scanner_source="docker_security_analyzer",
                            )
                        )

        # Missing non-root user
        if not has_user_directive:
            findings.append(
                SecurityFindingDoc(
                    id=f"doc-nouser-{uuid.uuid4().hex[:8]}",
                    file_path=file_path,
                    line_start=1,
                    line_end=1,
                    severity=SeverityLevel.MEDIUM,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.INSECURE_DOCKER,
                    title="Missing USER directive in Dockerfile (defaults to root)",
                    description="Dockerfile does not declare a non-root USER directive, causing the container to execute as root.",
                    evidence="Dockerfile",
                    potential_impact="Increased privilege escalation potential in containerized environments.",
                    recommended_remediation="Create an unprivileged user and switch to it: 'RUN useradd -m appuser && USER appuser'.",
                    scanner_source="docker_security_analyzer",
                )
            )

        # Missing HEALTHCHECK
        if not has_healthcheck:
            findings.append(
                SecurityFindingDoc(
                    id=f"doc-nohealth-{uuid.uuid4().hex[:8]}",
                    file_path=file_path,
                    line_start=1,
                    line_end=1,
                    severity=SeverityLevel.INFORMATIONAL,
                    confidence=ConfidenceLevel.CONFIRMED,
                    category=FindingCategory.INSECURE_DOCKER,
                    title="Missing HEALTHCHECK instruction in Dockerfile",
                    description="Container orchestrators cannot verify the runtime health of this container without a HEALTHCHECK.",
                    evidence="Dockerfile",
                    potential_impact="Dead or stalled containers remain unrecovered by orchestration platforms.",
                    recommended_remediation="Add HEALTHCHECK --interval=30s --timeout=5s CMD curl -f http://localhost:8000/api/health/ || exit 1",
                    scanner_source="docker_security_analyzer",
                )
            )

        return findings


# ---------------------------------------------------------------------------
# 5. Dependency Auditor
# ---------------------------------------------------------------------------

KNOWN_VULNERABLE_PACKAGES: dict[str, list[dict[str, Any]]] = {
    "requests": [
        {
            "vulnerable_below": "2.31.0",
            "advisory_id": "CVE-2023-32681",
            "severity": SeverityLevel.MEDIUM,
            "summary": "Unintended leak of Proxy-Authorization header across redirects to different origins.",
            "fixed_version": "2.31.0",
        }
    ],
    "django": [
        {
            "vulnerable_below": "4.2.16",
            "advisory_id": "CVE-2024-45231",
            "severity": SeverityLevel.HIGH,
            "summary": "Potential denial-of-service vulnerability in email sending via password reset.",
            "fixed_version": "4.2.16",
        }
    ],
    "pillow": [
        {
            "vulnerable_below": "10.3.0",
            "advisory_id": "CVE-2024-28219",
            "severity": SeverityLevel.HIGH,
            "summary": "Buffer overflow vulnerability in ImageColor.getrgb.",
            "fixed_version": "10.3.0",
        }
    ],
    "lodash": [
        {
            "vulnerable_below": "4.17.21",
            "advisory_id": "CVE-2021-23337",
            "severity": SeverityLevel.HIGH,
            "summary": "Command injection vulnerability via template functions.",
            "fixed_version": "4.17.21",
        }
    ],
    "axios": [
        {
            "vulnerable_below": "1.7.4",
            "advisory_id": "CVE-2024-39338",
            "severity": SeverityLevel.MEDIUM,
            "summary": "Server-Side Request Forgery vulnerability in axios when handling absolute URLs.",
            "fixed_version": "1.7.4",
        }
    ],
    "express": [
        {
            "vulnerable_below": "4.19.2",
            "advisory_id": "CVE-2024-29041",
            "severity": SeverityLevel.MEDIUM,
            "summary": "Open redirect vulnerability via malformed URLs.",
            "fixed_version": "4.19.2",
        }
    ],
}


def is_version_less_than(v: str, target: str) -> bool:
    """Safely compares two semver strings using packaging.version or integer tuples."""
    try:
        from packaging.version import parse
        return parse(v) < parse(target)
    except Exception:
        v_parts = tuple(int(x) for x in re.findall(r"\d+", v))
        t_parts = tuple(int(x) for x in re.findall(r"\d+", target))
        return v_parts < t_parts


class DependencyAuditor:
    """Parses requirements.txt and package.json to identify vulnerable or dangerous dependencies."""

    @staticmethod
    def audit_python_requirements(file_path: str, content: str) -> tuple[list[DependencyAuditItem], list[SecurityFindingDoc]]:
        items: list[DependencyAuditItem] = []
        findings: list[SecurityFindingDoc] = []

        for idx, line in enumerate(content.splitlines(), start=1):
            clean = line.strip()
            if not clean or clean.startswith("#"):
                continue

            match = re.match(r"^([a-zA-Z0-9_\-\.]+)(?:([=<>!~]+)(.+))?", clean)
            if not match:
                continue

            pkg_name = match.group(1).lower()
            op = match.group(2) or ""
            version_str = (match.group(3) or "unpinned").strip()

            advisories = KNOWN_VULNERABLE_PACKAGES.get(pkg_name, [])
            is_vuln = False
            vuln_adv = None

            for adv in advisories:
                vuln_below = adv.get("vulnerable_below", "")
                if version_str != "unpinned" and is_version_less_than(version_str, vuln_below):
                    is_vuln = True
                    vuln_adv = adv
                    break

            if is_vuln and vuln_adv:
                item = DependencyAuditItem(
                    package_name=pkg_name,
                    current_version=version_str,
                    ecosystem="pypi",
                    is_vulnerable=True,
                    advisory_id=vuln_adv["advisory_id"],
                    severity=vuln_adv["severity"],
                    advisory_summary=vuln_adv["summary"],
                    fixed_version=vuln_adv["fixed_version"],
                    recommended_action=f"Upgrade to >= {vuln_adv['fixed_version']}",
                )
                findings.append(
                    SecurityFindingDoc(
                        id=f"dep-vuln-{uuid.uuid4().hex[:8]}",
                        file_path=file_path,
                        line_start=idx,
                        line_end=idx,
                        severity=vuln_adv["severity"],
                        confidence=ConfidenceLevel.CONFIRMED,
                        category=FindingCategory.DEPENDENCY_VULNERABILITY,
                        title=f"Vulnerable package '{pkg_name}' ({vuln_adv['advisory_id']})",
                        description=f"{pkg_name} {version_str} is vulnerable: {vuln_adv['summary']}",
                        evidence=clean,
                        potential_impact="Attackers can exploit known security vulnerability in public dependency.",
                        recommended_remediation=f"Update '{pkg_name}' to version >= {vuln_adv['fixed_version']}.",
                        scanner_source="dependency_auditor",
                    )
                )
            else:
                item = DependencyAuditItem(
                    package_name=pkg_name,
                    current_version=version_str,
                    ecosystem="pypi",
                    is_vulnerable=False,
                )

            items.append(item)
        return items, findings

    @staticmethod
    def audit_npm_package_json(file_path: str, content: str) -> tuple[list[DependencyAuditItem], list[SecurityFindingDoc]]:
        import json
        items: list[DependencyAuditItem] = []
        findings: list[SecurityFindingDoc] = []

        try:
            data = json.loads(content)
        except Exception:
            return items, findings

        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}

        for pkg_name, ver in deps.items():
            clean_ver = re.sub(r"[^0-9\.]", "", str(ver))
            advisories = KNOWN_VULNERABLE_PACKAGES.get(pkg_name.lower(), [])
            is_vuln = False
            vuln_adv = None

            for adv in advisories:
                vuln_below = adv.get("vulnerable_below", "")
                if clean_ver and is_version_less_than(clean_ver, vuln_below):
                    is_vuln = True
                    vuln_adv = adv
                    break

            if is_vuln and vuln_adv:
                item = DependencyAuditItem(
                    package_name=pkg_name,
                    current_version=str(ver),
                    ecosystem="npm",
                    is_vulnerable=True,
                    advisory_id=vuln_adv["advisory_id"],
                    severity=vuln_adv["severity"],
                    advisory_summary=vuln_adv["summary"],
                    fixed_version=vuln_adv["fixed_version"],
                    recommended_action=f"Upgrade to >= {vuln_adv['fixed_version']}",
                )
                findings.append(
                    SecurityFindingDoc(
                        id=f"npm-vuln-{uuid.uuid4().hex[:8]}",
                        file_path=file_path,
                        line_start=1,
                        line_end=1,
                        severity=vuln_adv["severity"],
                        confidence=ConfidenceLevel.CONFIRMED,
                        category=FindingCategory.DEPENDENCY_VULNERABILITY,
                        title=f"Vulnerable npm dependency '{pkg_name}' ({vuln_adv['advisory_id']})",
                        description=f"{pkg_name} {ver} is vulnerable: {vuln_adv['summary']}",
                        evidence=f'"{pkg_name}": "{ver}"',
                        potential_impact="Client or server-side exploit via vulnerable library code.",
                        recommended_remediation=f"Update package.json to '{pkg_name}': '^{vuln_adv['fixed_version']}'.",
                        scanner_source="dependency_auditor",
                    )
                )
            else:
                item = DependencyAuditItem(
                    package_name=pkg_name,
                    current_version=str(ver),
                    ecosystem="npm",
                    is_vulnerable=False,
                )

            items.append(item)
        return items, findings
