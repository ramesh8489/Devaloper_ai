"""Security scan orchestrator coordinating AST analysis, secret scanning, dependency auditing, and quality metrics."""

from __future__ import annotations

import ast
import os
import time
from pathlib import Path
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.security.contracts import (
    CodeQualityMetrics,
    DependencyAuditItem,
    FindingCategory,
    FindingStatus,
    ScannerAvailabilityDoc,
    ScanStatus,
    ScanType,
    SecurityFindingDoc,
    SecurityScanSummary,
    SeverityLevel,
)
from ai_engine.security.pattern_rules import (
    DependencyAuditor,
    DockerSecurityAnalyzer,
    JSSecurityAnalyzer,
    PythonASTSecurityAnalyzer,
    SecretScanner,
)


class SecurityScanEngine:
    """Core security and code quality review engine."""

    MAX_FILE_SIZE = 2 * 1024 * 1024  # 2MB limit per file

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace
        self.root_path = Path(workspace.project_root)

    @classmethod
    def get_available_scanners(cls) -> list[ScannerAvailabilityDoc]:
        """Returns metadata regarding all registered security and quality analyzers."""
        return [
            ScannerAvailabilityDoc(
                scanner_id="secret_scanner",
                name="Deep Secret & Credential Scanner",
                version="2.0.0",
                is_available=True,
                description="High-entropy and pattern scanner detecting API keys, private keys, tokens, and hardcoded credentials.",
                supported_ecosystems=["all"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="ast_security_analyzer",
                name="Python AST Vulnerability Scanner",
                version="2.1.0",
                is_available=True,
                description="Safe AST parsing for SQL injection, command injection, insecure deserialization, and path traversal.",
                supported_ecosystems=["python"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="js_security_analyzer",
                name="JavaScript / TypeScript Security Inspector",
                version="1.5.0",
                is_available=True,
                description="Detects DOM XSS, dangerouslySetInnerHTML, eval, and insecure CORS configs.",
                supported_ecosystems=["javascript", "typescript"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="docker_security_analyzer",
                name="Dockerfile Security & Best Practice Linter",
                version="1.3.0",
                is_available=True,
                description="Checks for root users, missing healthchecks, sensitive file inclusion, and unsafe ADD instructions.",
                supported_ecosystems=["docker"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="dependency_auditor",
                name="Dependency Vulnerability & Health Auditor",
                version="2.0.0",
                is_available=True,
                description="Cross-references requirements.txt and package.json against known security advisory catalogs.",
                supported_ecosystems=["pypi", "npm"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="code_quality_analyzer",
                name="Code Quality & Maintainability Calculator",
                version="2.0.0",
                is_available=True,
                description="Calculates cyclomatic complexity, documentation coverage, type safety, and test coverage heuristics.",
                supported_ecosystems=["python", "javascript", "typescript"],
            ),
            ScannerAvailabilityDoc(
                scanner_id="ai_security_reviewer",
                name="DevForge AI Security Analyst",
                version="3.0.0",
                is_available=True,
                description="LLM-assisted threat modeling, root-cause explanation, and context-aware patch proposal.",
                supported_ecosystems=["all"],
            ),
        ]

    def scan_workspace(
        self,
        scan_id: str,
        project_id: str,
        scan_type: ScanType = ScanType.FULL,
        timeout_seconds: int = 120,
    ) -> tuple[list[SecurityFindingDoc], list[DependencyAuditItem], CodeQualityMetrics, SecurityScanSummary]:
        """Executes selected scanners across all readable files in the project workspace."""
        start_time = time.time()
        findings: list[SecurityFindingDoc] = []
        dependencies: list[DependencyAuditItem] = []

        # List files via WorkspaceManager to respect boundary and exclude .git, venv, node_modules
        files = self.workspace.list_files()

        total_lines_of_code = 0
        total_files_analyzed = len(files)
        all_complexity_scores: list[int] = []
        total_functions = 0
        documented_functions = 0
        typed_functions = 0

        source_files: list[str] = []
        test_files: list[str] = []

        scanners_used: set[str] = set()

        for f_scan in files:
            # Check elapsed time vs timeout
            if (time.time() - start_time) > timeout_seconds:
                break

            rel_path = f_scan.path
            file_abs = self.root_path / rel_path

            if not file_abs.is_file():
                continue

            # Skip huge files
            try:
                if file_abs.stat().st_size > self.MAX_FILE_SIZE:
                    continue
            except OSError:
                continue

            content = self.workspace.read_file(rel_path)
            lines = content.splitlines()
            line_count = len(lines)
            total_lines_of_code += line_count

            # Track test vs source files
            is_test = "test" in rel_path.lower() or rel_path.startswith("tests/")
            if is_test:
                test_files.append(rel_path)
            else:
                source_files.append(rel_path)

            # 1. Secret Scanner (all text files)
            if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY):
                scanners_used.add("secret_scanner")
                findings.extend(SecretScanner.scan_file(rel_path, content))

            # 2. Python files
            if rel_path.endswith(".py"):
                if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY, ScanType.QUALITY_ONLY):
                    scanners_used.add("ast_security_analyzer")
                    scanners_used.add("code_quality_analyzer")
                    try:
                        tree = ast.parse(content, filename=rel_path)
                        analyzer = PythonASTSecurityAnalyzer(rel_path, lines)
                        analyzer.visit(tree)

                        # Filter by scan_type
                        for f in analyzer.findings:
                            if scan_type == ScanType.SECURITY_ONLY and f.category in (
                                FindingCategory.DOCUMENTATION,
                                FindingCategory.TYPE_SAFETY,
                                FindingCategory.COMPLEXITY,
                                FindingCategory.ERROR_HANDLING,
                            ):
                                continue
                            if scan_type == ScanType.QUALITY_ONLY and f.category not in (
                                FindingCategory.DOCUMENTATION,
                                FindingCategory.TYPE_SAFETY,
                                FindingCategory.COMPLEXITY,
                                FindingCategory.ERROR_HANDLING,
                            ):
                                continue
                            findings.append(f)

                        total_functions += analyzer.total_functions
                        documented_functions += analyzer.documented_functions
                        typed_functions += analyzer.typed_functions
                        all_complexity_scores.extend(analyzer.complexity_scores)
                    except SyntaxError:
                        findings.append(
                            SecurityFindingDoc(
                                id=f"syn-err-{time.time_ns()}",
                                file_path=rel_path,
                                severity=SeverityLevel.LOW,
                                category=FindingCategory.CODE_QUALITY,
                                title=f"Syntax error in {rel_path}",
                                description="Python file contains invalid syntax and cannot be parsed.",
                                evidence="",
                                potential_impact="Module fails to import or execute at runtime.",
                                recommended_remediation="Fix syntax syntax errors.",
                                scanner_source="ast_security_analyzer",
                            )
                        )

            # 3. JavaScript / TypeScript files
            if rel_path.endswith((".js", ".jsx", ".ts", ".tsx")):
                if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY):
                    scanners_used.add("js_security_analyzer")
                    findings.extend(JSSecurityAnalyzer.scan_file(rel_path, content))

            # 4. Dockerfiles
            if rel_path == "Dockerfile" or rel_path.endswith(".dockerfile") or "Dockerfile." in rel_path:
                if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY):
                    scanners_used.add("docker_security_analyzer")
                    findings.extend(DockerSecurityAnalyzer.scan_dockerfile(rel_path, content))

            # 5. Dependency manifests
            if rel_path.endswith("requirements.txt"):
                if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY, ScanType.DEPENDENCY_ONLY):
                    scanners_used.add("dependency_auditor")
                    deps, dep_findings = DependencyAuditor.audit_python_requirements(rel_path, content)
                    dependencies.extend(deps)
                    findings.extend(dep_findings)

            if rel_path.endswith("package.json"):
                if scan_type in (ScanType.FULL, ScanType.SECURITY_ONLY, ScanType.DEPENDENCY_ONLY):
                    scanners_used.add("dependency_auditor")
                    deps, dep_findings = DependencyAuditor.audit_npm_package_json(rel_path, content)
                    dependencies.extend(deps)
                    findings.extend(dep_findings)

        # Missing tests analysis heuristic:
        # Check if source python or js/ts files have matching test files
        missing_tests_count = 0
        for s_file in source_files:
            if not s_file.endswith((".py", ".ts", ".tsx", ".js")):
                continue
            base_name = Path(s_file).stem
            # Look for test_base or base.test or base.spec
            has_matching_test = any(
                base_name in Path(t).stem for t in test_files
            )
            if not has_matching_test and len(test_files) > 0:
                missing_tests_count += 1

        # Calculate metrics
        avg_complexity = (
            round(sum(all_complexity_scores) / max(len(all_complexity_scores), 1), 2)
            if all_complexity_scores
            else 1.0
        )
        doc_coverage = (
            round((documented_functions / max(total_functions, 1)) * 100, 1)
            if total_functions
            else 100.0
        )
        type_coverage = (
            round((typed_functions / max(total_functions, 1)) * 100, 1)
            if total_functions
            else 100.0
        )

        # Maintainability index heuristic (0 - 100 scale)
        critical_count = sum(1 for f in findings if f.severity == SeverityLevel.CRITICAL)
        high_count = sum(1 for f in findings if f.severity == SeverityLevel.HIGH)
        medium_count = sum(1 for f in findings if f.severity == SeverityLevel.MEDIUM)
        low_count = sum(1 for f in findings if f.severity == SeverityLevel.LOW)
        info_count = sum(1 for f in findings if f.severity == SeverityLevel.INFORMATIONAL)

        penalty = (critical_count * 20.0) + (high_count * 10.0) + (medium_count * 4.0) + (low_count * 1.0)
        complexity_penalty = max(0.0, (avg_complexity - 5.0) * 2.0)
        maintainability = max(0.0, min(100.0, round(100.0 - penalty - complexity_penalty, 1)))

        if maintainability >= 85:
            grade = "A"
        elif maintainability >= 70:
            grade = "B"
        elif maintainability >= 55:
            grade = "C"
        elif maintainability >= 40:
            grade = "D"
        else:
            grade = "F"

        quality_metrics = CodeQualityMetrics(
            maintainability_index=maintainability,
            cyclomatic_complexity_avg=avg_complexity,
            duplicated_blocks_count=0,
            missing_tests_count=missing_tests_count,
            documentation_coverage_pct=doc_coverage,
            type_safety_coverage_pct=type_coverage,
            total_lines_of_code=total_lines_of_code,
            total_files_analyzed=total_files_analyzed,
            grade=grade,
            metrics_breakdown={
                "total_functions": total_functions,
                "documented_functions": documented_functions,
                "typed_functions": typed_functions,
                "total_test_files": len(test_files),
                "total_source_files": len(source_files),
            },
        )

        duration = round(time.time() - start_time, 2)
        summary = SecurityScanSummary(
            scan_id=scan_id,
            project_id=project_id,
            status=ScanStatus.COMPLETED,
            scan_type=scan_type,
            total_findings=len(findings),
            critical_count=critical_count,
            high_count=high_count,
            medium_count=medium_count,
            low_count=low_count,
            info_count=info_count,
            quality_score=maintainability,
            duration_seconds=duration,
            scanners_used=sorted(scanners_used),
        )

        return findings, dependencies, quality_metrics, summary

