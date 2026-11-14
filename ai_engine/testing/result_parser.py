"""Multi-framework test result parser extracting structured counts, failures, and stack traces."""

from __future__ import annotations

import re
from typing import Any

from ai_engine.testing.contracts import (
    ParsedTestResults,
    TestCaseResultItem,
    TestCaseStatus,
    TestFrameworkType,
)


class TestResultParser:
    """Parses raw container stdout/stderr into structured test case outcomes and aggregates."""

    @classmethod
    def parse(
        cls,
        framework: TestFrameworkType,
        stdout: str,
        stderr: str,
        exit_code: int = 0,
        duration_ms: int = 0,
    ) -> ParsedTestResults:
        """Parses output according to detected framework, with defensive fallback."""
        combined = f"{stdout}\n{stderr}".strip()

        if framework == TestFrameworkType.PYTEST:
            return cls._parse_pytest(stdout, stderr, exit_code, duration_ms)
        elif framework == TestFrameworkType.UNITTEST:
            return cls._parse_unittest(stdout, stderr, exit_code, duration_ms)
        elif framework in (TestFrameworkType.VITEST, TestFrameworkType.JEST, TestFrameworkType.NPM_TEST):
            return cls._parse_js_tests(framework, stdout, stderr, exit_code, duration_ms)
        else:
            return cls._parse_fallback(framework, stdout, stderr, exit_code, duration_ms)

    @classmethod
    def _parse_pytest(
        cls,
        stdout: str,
        stderr: str,
        exit_code: int,
        duration_ms: int,
    ) -> ParsedTestResults:
        test_cases: list[TestCaseResultItem] = []
        combined = f"{stdout}\n{stderr}"

        # 1. Match individual test execution lines (e.g. tests/test_calc.py::test_add PASSED [ 50%])
        line_pattern = re.compile(
            r"^(?P<file>[^\s:]+)::(?P<name>[^\s]+)\s+(?P<status>PASSED|FAILED|SKIPPED|ERROR)",
            re.MULTILINE,
        )
        for match in line_pattern.finditer(stdout):
            file_path = match.group("file")
            name = match.group("name")
            raw_status = match.group("status").upper()
            status = TestCaseStatus.PASSED
            if raw_status == "FAILED":
                status = TestCaseStatus.FAILED
            elif raw_status == "SKIPPED":
                status = TestCaseStatus.SKIPPED
            elif raw_status == "ERROR":
                status = TestCaseStatus.ERROR

            test_cases.append(
                TestCaseResultItem(
                    name=name,
                    file_path=file_path,
                    status=status,
                    duration_ms=0,
                )
            )

        # 2. Extract failure tracebacks and associate with failed test cases
        failure_blocks = re.findall(
            r"_{3,}\s*(?P<name>[a-zA-Z0-9_\[\]\-:]+)\s*_{3,}\n(?P<trace>.*?)(?=\n_{3,}|\n={3,}|\Z)",
            stdout,
            re.DOTALL,
        )
        failures_map = {name.strip(): trace.strip() for name, trace in failure_blocks}

        for tc in test_cases:
            if tc.status in (TestCaseStatus.FAILED, TestCaseStatus.ERROR):
                trace = failures_map.get(tc.name) or failures_map.get(tc.name.split("[")[0])
                if trace:
                    tc.stack_trace = trace
                    # Look for pytest 'E ' error details or AssertionError lines
                    e_lines = [l.strip() for l in trace.splitlines() if l.strip().startswith("E ")]
                    if e_lines:
                        tc.error_message = e_lines[-1]
                    else:
                        error_lines = [
                            l.strip()
                            for l in trace.splitlines()
                            if "Error" in l or l.strip().startswith("assert ")
                        ]
                        if error_lines:
                            tc.error_message = error_lines[-1]
                        else:
                            tc.error_message = "Test failed with assertion or exception."

        # 3. Parse summary line: e.g. === 1 failed, 2 passed, 1 skipped in 0.12s ===
        passed = len([t for t in test_cases if t.status == TestCaseStatus.PASSED])
        failed = len([t for t in test_cases if t.status == TestCaseStatus.FAILED])
        skipped = len([t for t in test_cases if t.status == TestCaseStatus.SKIPPED])
        errors = len([t for t in test_cases if t.status == TestCaseStatus.ERROR])

        summary_match = re.search(
            r"===\s*(?:(?P<failed>\d+)\s+failed)?[,\s]*(?:(?P<passed>\d+)\s+passed)?[,\s]*(?:(?P<skipped>\d+)\s+skipped)?[,\s]*(?:(?P<errors>\d+)\s+error)?.*===",
            stdout,
        )
        if summary_match:
            if summary_match.group("passed"):
                passed = int(summary_match.group("passed"))
            if summary_match.group("failed"):
                failed = int(summary_match.group("failed"))
            if summary_match.group("skipped"):
                skipped = int(summary_match.group("skipped"))
            if summary_match.group("errors"):
                errors = int(summary_match.group("errors"))

        total = passed + failed + skipped + errors
        if total == 0 and exit_code != 0:
            failed = 1
            total = 1
            test_cases.append(
                TestCaseResultItem(
                    name="pytest_execution",
                    status=TestCaseStatus.FAILED,
                    error_message=stderr.strip() or stdout.strip() or "Pytest terminated with non-zero exit code.",
                    stack_trace=stderr.strip() or stdout.strip(),
                )
            )

        return ParsedTestResults(
            framework=TestFrameworkType.PYTEST,
            total_tests=total,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            error_count=errors,
            duration_ms=duration_ms,
            test_cases=test_cases,
            raw_stdout=stdout,
            raw_stderr=stderr,
            exit_code=exit_code,
        )

    @classmethod
    def _parse_unittest(
        cls,
        stdout: str,
        stderr: str,
        exit_code: int,
        duration_ms: int,
    ) -> ParsedTestResults:
        combined = f"{stdout}\n{stderr}"
        test_cases: list[TestCaseResultItem] = []

        # Unittest writes progress and summary to stderr
        # e.g.: test_addition (test_calc.TestCalc.test_addition) ... ok
        line_pattern = re.compile(
            r"^(?P<name>\w+)\s+\((?P<class>[^\)]+)\)\s+\.\.\.\s+(?P<status>ok|FAIL|ERROR|skipped)",
            re.MULTILINE,
        )
        for match in line_pattern.finditer(combined):
            name = match.group("name")
            cls_name = match.group("class")
            raw_status = match.group("status")
            status = TestCaseStatus.PASSED
            if raw_status == "FAIL":
                status = TestCaseStatus.FAILED
            elif raw_status == "ERROR":
                status = TestCaseStatus.ERROR
            elif raw_status == "skipped":
                status = TestCaseStatus.SKIPPED

            test_cases.append(
                TestCaseResultItem(
                    name=name,
                    class_name=cls_name,
                    status=status,
                )
            )

        # Parse summary: Ran X tests in Ys
        ran_match = re.search(r"Ran\s+(?P<total>\d+)\s+tests?", combined)
        total = int(ran_match.group("total")) if ran_match else len(test_cases)

        failed = 0
        errors = 0
        skipped = 0

        fail_match = re.search(r"failures=(?P<fail>\d+)", combined)
        if fail_match:
            failed = int(fail_match.group("fail"))

        err_match = re.search(r"errors=(?P<err>\d+)", combined)
        if err_match:
            errors = int(err_match.group("err"))

        skip_match = re.search(r"skipped=(?P<skip>\d+)", combined)
        if skip_match:
            skipped = int(skip_match.group("skip"))

        if total > 0 and failed == 0 and errors == 0 and "OK" in combined:
            passed = total - skipped
        else:
            passed = max(0, total - failed - errors - skipped)

        # Attach traceback
        if failed > 0 or errors > 0:
            for tc in test_cases:
                if tc.status in (TestCaseStatus.FAILED, TestCaseStatus.ERROR):
                    tc.error_message = "Unittest assertion error or unhandled exception."
                    tc.stack_trace = combined

        return ParsedTestResults(
            framework=TestFrameworkType.UNITTEST,
            total_tests=total,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            error_count=errors,
            duration_ms=duration_ms,
            test_cases=test_cases,
            raw_stdout=stdout,
            raw_stderr=stderr,
            exit_code=exit_code,
        )

    @classmethod
    def _parse_js_tests(
        cls,
        framework: TestFrameworkType,
        stdout: str,
        stderr: str,
        exit_code: int,
        duration_ms: int,
    ) -> ParsedTestResults:
        combined = f"{stdout}\n{stderr}"
        test_cases: list[TestCaseResultItem] = []

        # Vitest / Jest lines: ✓ or × or FAIL
        for line in combined.splitlines():
            clean = line.strip()
            if clean.startswith("✓") or clean.startswith("PASS"):
                name = clean.lstrip("✓PASS ").strip()
                test_cases.append(TestCaseResultItem(name=name[:80], status=TestCaseStatus.PASSED))
            elif clean.startswith("×") or clean.startswith("FAIL"):
                name = clean.lstrip("×FAIL ").strip()
                test_cases.append(
                    TestCaseResultItem(
                        name=name[:80],
                        status=TestCaseStatus.FAILED,
                        error_message="Test failed in Vitest/Jest runner.",
                    )
                )

        # Summary line: Tests: 1 failed, 2 passed, 3 total
        passed = len([t for t in test_cases if t.status == TestCaseStatus.PASSED])
        failed = len([t for t in test_cases if t.status == TestCaseStatus.FAILED])
        skipped = 0

        summary_match = re.search(
            r"Tests:\s*(?:(?P<failed>\d+)\s+failed,?)?\s*(?:(?P<passed>\d+)\s+passed,?)?\s*(?:(?P<total>\d+)\s+total)?",
            combined,
        )
        if summary_match:
            if summary_match.group("failed"):
                failed = int(summary_match.group("failed"))
            if summary_match.group("passed"):
                passed = int(summary_match.group("passed"))
            if summary_match.group("total"):
                total = int(summary_match.group("total"))
            else:
                total = passed + failed
        else:
            total = passed + failed

        if total == 0 and exit_code != 0:
            failed = 1
            total = 1
            test_cases.append(
                TestCaseResultItem(
                    name="npm_test_execution",
                    status=TestCaseStatus.FAILED,
                    error_message=stderr.strip() or stdout.strip(),
                )
            )

        return ParsedTestResults(
            framework=framework,
            total_tests=total,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            error_count=0,
            duration_ms=duration_ms,
            test_cases=test_cases,
            raw_stdout=stdout,
            raw_stderr=stderr,
            exit_code=exit_code,
        )

    @classmethod
    def _parse_fallback(
        cls,
        framework: TestFrameworkType,
        stdout: str,
        stderr: str,
        exit_code: int,
        duration_ms: int,
    ) -> ParsedTestResults:
        combined = f"{stdout}\n{stderr}"
        if exit_code == 0:
            return ParsedTestResults(
                framework=framework,
                total_tests=1,
                passed_tests=1,
                failed_tests=0,
                duration_ms=duration_ms,
                test_cases=[TestCaseResultItem(name="sandbox_test_run", status=TestCaseStatus.PASSED)],
                raw_stdout=stdout,
                raw_stderr=stderr,
                exit_code=0,
            )
        else:
            return ParsedTestResults(
                framework=framework,
                total_tests=1,
                passed_tests=0,
                failed_tests=1,
                error_count=1,
                duration_ms=duration_ms,
                test_cases=[
                    TestCaseResultItem(
                        name="sandbox_test_run",
                        status=TestCaseStatus.FAILED,
                        error_message=stderr.strip() or stdout.strip() or f"Exited with code {exit_code}",
                        stack_trace=combined,
                    )
                ],
                raw_stdout=stdout,
                raw_stderr=stderr,
                exit_code=exit_code,
            )
