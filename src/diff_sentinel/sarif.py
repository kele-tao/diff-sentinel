"""SARIF 2.1.0 output so findings can be read by code-scanning tools.

GitHub's files-changed tab and most CI dashboards consume SARIF, and the
``Review`` object already carries everything a SARIF result needs: rule id,
severity, path, line, message and a suggested fix. This module is therefore a
pure mapping and not an analyser:

* rule catalogue entry -> ``reportingDescriptor`` (only rules that fired)
* ``Finding`` -> ``result`` (``ruleIndex`` points into the descriptor array)
* ``Severity`` -> SARIF level and ``properties["security-severity"]``

Levels: critical and high are ``error``, medium is ``warning``, low and info are
``note``. Findings without a file (for example the diff-wide size rules) keep no
``locations`` and remain valid results.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

from .catalog import RULE_CATALOG
from .model import Finding, Review, Severity

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
INFO_URI = "https://github.com/kele-tao/diff-sentinel"
TOOL_NAME = "diff-sentinel"

#: SARIF level per severity; the gate uses --fail-on, not this table.
LEVEL: dict[Severity, str] = {
    Severity.CRITICAL: "error",
    Severity.HIGH: "error",
    Severity.MEDIUM: "warning",
    Severity.LOW: "note",
    Severity.INFO: "note",
}

#: Value for properties["security-severity"], which GitHub orders the security tab by.
SECURITY_SEVERITY: dict[Severity, str] = {
    Severity.CRITICAL: "9.5",
    Severity.HIGH: "7.5",
    Severity.MEDIUM: "5.0",
    Severity.LOW: "2.5",
    Severity.INFO: "0.0",
}

SUMMARY_BY_ID: dict[str, str] = {rule["id"]: rule["summary"] for rule in RULE_CATALOG}


def _version() -> str:
    """Current package version (imported lazily to avoid an import cycle)."""
    from . import __version__

    return __version__


def rule_ids(review: Review) -> list[str]:
    """Rule ids that produced a finding, in first-appearance order (worst first)."""
    seen: list[str] = []
    for finding in review.findings:
        if finding.rule not in seen:
            seen.append(finding.rule)
    return seen


def build_rules(review: Review) -> list[dict[str, Any]]:
    """Reporting descriptors for the rules that fired, ordered like rule_ids()."""
    descriptors: list[dict[str, Any]] = []
    worst: dict[str, Finding] = {}
    for finding in review.findings:
        worst.setdefault(finding.rule, finding)
    for rule_id in rule_ids(review):
        finding = worst[rule_id]
        descriptors.append(
            {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {"text": SUMMARY_BY_ID.get(rule_id, finding.title)},
                "defaultConfiguration": {"level": LEVEL[finding.severity]},
                "properties": {
                    "severity": finding.severity.value,
                    "security-severity": SECURITY_SEVERITY[finding.severity],
                    "tags": ["review"],
                },
            }
        )
    return descriptors


def build_result(finding: Finding, index: int) -> dict[str, Any]:
    """One SARIF result for one finding."""
    message = finding.title
    if finding.fix:
        message = message + ". " + finding.fix
    result: dict[str, Any] = {
        "ruleId": finding.rule,
        "ruleIndex": index,
        "level": LEVEL[finding.severity],
        "message": {"text": message},
        "properties": {
            "severity": finding.severity.value,
            "evidence": finding.evidence,
            "fix": finding.fix,
        },
    }
    if finding.path:
        physical: dict[str, Any] = {
            "artifactLocation": {"uri": quote(finding.path.replace("\\", "/"), safe="/")}
        }
        if finding.line:
            physical["region"] = {"startLine": finding.line}
        result["locations"] = [{"physicalLocation": physical}]
    return result


def build_document(review: Review) -> dict[str, Any]:
    """The complete SARIF log as plain data."""
    rules = build_rules(review)
    positions = {rule["id"]: number for number, rule in enumerate(rules)}
    results = [build_result(finding, positions[finding.rule]) for finding in review.findings]
    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": TOOL_NAME,
                        "version": _version(),
                        "informationUri": INFO_URI,
                        "rules": rules,
                    }
                },
                "results": results,
                "properties": {
                    "target": review.target,
                    "mode": review.mode,
                    "score": review.score,
                    "verdict": review.verdict,
                },
            }
        ],
    }


def render_sarif(review: Review) -> str:
    """Stable, UTF-8 SARIF JSON with a trailing newline."""
    return json.dumps(build_document(review), indent=2, ensure_ascii=False) + "\n"
