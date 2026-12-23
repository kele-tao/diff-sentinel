"""SARIF 2.1.0 output: mapping from findings, levels, locations and determinism."""

from __future__ import annotations

import json

from conftest import EXAMPLE_PATCH, build_patch

from diff_sentinel import __version__
from diff_sentinel.catalog import RULE_CATALOG
from diff_sentinel.model import Finding, Review, Severity
from diff_sentinel.review import review_patch
from diff_sentinel.sarif import INFO_URI, LEVEL, SECURITY_SEVERITY, render_sarif


def example_review():
    return review_patch(EXAMPLE_PATCH.read_text(encoding="utf-8"))


def example_log():
    return json.loads(render_sarif(example_review()))


def test_sarif_envelope_and_driver():
    doc = example_log()
    assert doc["version"] == "2.1.0"
    assert doc["$schema"].endswith("sarif-2.1.0.json")
    assert len(doc["runs"]) == 1
    driver = doc["runs"][0]["tool"]["driver"]
    assert driver["name"] == "diff-sentinel"
    assert driver["version"] == __version__
    assert driver["informationUri"] == INFO_URI


def test_every_finding_becomes_one_result():
    review = example_review()
    run = json.loads(render_sarif(review))["runs"][0]
    assert len(run["results"]) == len(review.findings)
    assert run["properties"]["score"] == review.score
    assert run["properties"]["verdict"] == review.verdict
    assert run["properties"]["target"] == review.target


def test_rule_descriptors_cover_every_fired_rule_once():
    review = example_review()
    run = json.loads(render_sarif(review))["runs"][0]
    rules = run["tool"]["driver"]["rules"]
    ids = [rule["id"] for rule in rules]
    fired = {finding.rule for finding in review.findings}
    assert len(ids) == len(set(ids))
    assert set(ids) == fired
    known = {rule["id"] for rule in RULE_CATALOG}
    assert fired <= known
    for rule in rules:
        assert rule["shortDescription"]["text"]
        assert rule["defaultConfiguration"]["level"] in ("error", "warning", "note")


def test_rule_index_points_at_the_matching_descriptor():
    run = example_log()["runs"][0]
    rules = run["tool"]["driver"]["rules"]
    for result in run["results"]:
        assert rules[result["ruleIndex"]]["id"] == result["ruleId"]


def test_levels_follow_the_severity_mapping():
    run = example_log()["runs"][0]
    seen: set[str] = set()
    for result in run["results"]:
        severity = Severity.parse(result["properties"]["severity"])
        assert result["level"] == LEVEL[severity]
        seen.add(result["level"])
    # The example patch has critical, high, medium and low findings.
    assert {"error", "warning", "note"} <= seen


def test_locations_are_file_and_line():
    run = example_log()["runs"][0]
    migration = [
        result
        for result in run["results"]
        if result.get("locations")
        and result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"].startswith(
            "migrations/versions/0007_drop_legacy.py"
        )
    ]
    assert migration
    physical = migration[0]["locations"][0]["physicalLocation"]
    assert physical["region"]["startLine"] >= 1
    assert "uriBaseId" not in physical["artifactLocation"]


def test_rule_wide_findings_have_no_locations_but_remain_results():
    review = Review(
        target="pr.patch",
        mode="patch",
        findings=[
            Finding(
                rule="wide-diff",
                severity=Severity.MEDIUM,
                title="diff touches many files",
                fix="Split the change.",
            )
        ],
    )
    run = json.loads(render_sarif(review))["runs"][0]
    result = run["results"][0]
    assert "locations" not in result
    assert result["ruleId"] == "wide-diff"
    assert result["level"] == "warning"


def test_message_combines_title_and_fix():
    run = example_log()["runs"][0]
    for result in run["results"]:
        assert result["message"]["text"]
    review = example_review()
    first = review.findings[0]
    matching = [item for item in run["results"] if item["ruleId"] == first.rule][0]
    assert matching["message"]["text"].startswith(first.title)
    assert first.fix in matching["message"]["text"]


def test_security_severity_property_is_published():
    run = example_log()["runs"][0]
    for rule in run["tool"]["driver"]["rules"]:
        severity = Severity.parse(rule["properties"]["severity"])
        assert rule["properties"]["security-severity"] == SECURITY_SEVERITY[severity]
        assert rule["properties"]["tags"] == ["review"]


def test_uri_encodes_spaces_and_backslashes():
    review = Review(
        target="pr.patch",
        mode="patch",
        findings=[
            Finding(
                rule="debug-leftover",
                severity=Severity.LOW,
                title="print left in",
                fix="Remove it.",
                path="docs/my report\\leak.py",
                line=4,
            )
        ],
    )
    run = json.loads(render_sarif(review))["runs"][0]
    uri = run["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
    assert uri == "docs/my%20report/leak.py"


def test_sarif_is_deterministic_and_keeps_unicode():
    review = review_patch(build_patch({"src/app.py": "print('héllo 世界 🚀')\n"}))
    first = render_sarif(review)
    assert first == render_sarif(review)
    assert first.endswith("\n")
    assert "🚀" in first
    assert json.loads(first)["runs"][0]["tool"]["driver"]["rules"]
