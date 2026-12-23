"""HTML report: structure, escaping, filtering hooks and determinism."""

from __future__ import annotations

from conftest import EXAMPLE_PATCH, build_patch

from diff_sentinel.htmlreport import RING_CIRCUMFERENCE, render_html, search_text
from diff_sentinel.model import Finding, ImpactEntry, Review, Severity
from diff_sentinel.review import review_patch
from diff_sentinel.scoring import compute_score


def example_review():
    """The review of the committed example patch (17 findings, score 0)."""
    return review_patch(EXAMPLE_PATCH.read_text(encoding="utf-8"))


def test_html_is_a_complete_self_contained_document():
    text = render_html(example_review())
    assert text.startswith("<!doctype html>")
    assert text.rstrip().endswith("</html>")
    assert "<style>" in text
    assert "<script>" in text
    # Offline promise: no external stylesheet, script, font or image is referenced.
    for marker in ("http://", "https://", "src=", "@import", "cdn."):
        assert marker not in text, marker


def test_html_shows_score_verdict_and_chips():
    review = example_review()
    text = render_html(review)
    assert review.verdict in text
    assert '<text class="score" x="60" y="64" text-anchor="middle">' + str(review.score) in text
    assert "OUT OF 100" in text
    assert "<b>7</b> files" in text
    assert "<b>+55</b> added" in text
    assert "<b>17</b> findings" in text


def test_html_severity_tiles_mirror_the_counts():
    review = example_review()
    text = render_html(review)
    counts = review.severity_counts()
    for severity in ("critical", "high", "medium", "low", "info"):
        marker = 'data-filter="' + severity + '"'
        assert marker in text
        chunk = text.split(marker, 1)[1][:120]
        assert '<span class="n">' + str(counts[severity]) + "</span>" in chunk


def test_html_renders_one_card_per_finding_with_filter_metadata():
    review = example_review()
    text = render_html(review)
    assert text.count('<article class="finding"') == len(review.findings)
    assert text.count('data-sev="') == len(review.findings)
    assert text.count('data-search="') == len(review.findings)
    assert "Showing 17 of 17" in text


def test_html_escapes_markup_from_the_diff():
    review = review_patch(
        build_patch(
            {
                "src/x.py": (
                    "<script>alert('x')</script>\nprint('<img src=x onerror=alert(1)>')\n"
                )
            }
        )
    )
    text = render_html(review)
    assert "<script>alert('x')</script>" not in text
    assert "<img src=x" not in text
    assert "&lt;img src=x onerror=alert(1)&gt;" in text


def test_html_escapes_quotes_inside_text_and_attribute_values():
    review = Review(
        target="pr.patch",
        mode="patch",
        findings=[
            Finding(
                rule="secret",
                severity=Severity.HIGH,
                title='token "quoted" here',
                fix='load it from "the vault"',
                path="app/x.py",
                line=3,
                evidence='TOKEN = "abc"',
            )
        ],
    )
    review.score, review.verdict = compute_score(review)
    text = render_html(review)
    assert 'token "quoted" here' not in text
    assert "token &quot;quoted&quot; here" in text
    assert 'data-search="' in text
    assert 'data-sev="high"' in text


def test_html_score_ring_arc_tracks_the_score():
    clean = review_patch(build_patch({"docs/note.md": "Just prose, nothing runs.\n"}))
    assert clean.score > 0
    expected = f"{RING_CIRCUMFERENCE * clean.score / 100:.2f} {RING_CIRCUMFERENCE:.2f}"
    assert 'stroke-dasharray="' + expected + '"' in render_html(clean)
    # A zero score draws no arc: a round cap on a zero-length dash paints a dot.
    zero = example_review()
    assert zero.score == 0
    assert "stroke-dasharray" not in render_html(zero)


def test_html_empty_review_shows_the_clean_state():
    review = review_patch(build_patch({"docs/guide.md": "A page of prose, no code.\n"}))
    text = render_html(review)
    assert "No findings. Every rule passed." in text
    assert "Showing 0 of 0" in text
    assert 'id="none"' not in text


def test_html_is_deterministic():
    review = example_review()
    assert render_html(review) == render_html(review)


def test_html_keeps_unicode_intact():
    review = review_patch(build_patch({"src/app.py": "print('héllo 世界 🚀')\n"}))
    assert review.findings
    text = render_html(review)
    assert "🚀" in text
    assert "héllo 世界" in text
    assert render_html(review) == text


def test_search_text_covers_rule_path_and_fix():
    finding = Finding(
        rule="secret",
        severity=Severity.CRITICAL,
        title="GitHub token committed",
        fix="Rotate the credential.",
        path="app/auth/session.py",
        line=6,
        evidence="TOKEN = 'ghp_...'",
    )
    haystack = search_text(finding)
    assert "secret" in haystack
    assert "app/auth/session.py" in haystack
    assert "rotate the credential." in haystack
    assert "critical" in haystack


def test_html_impact_panel_renders_dependents():
    review = Review(target="main...HEAD", mode="branch", files=1, added=1, removed=0)
    review.impact = [
        ImpactEntry(
            path="app/core.py", dependents=("app/auth/session", "app/billing/charge"), max_depth=2
        )
    ]
    review.score, review.verdict = compute_score(review)
    text = render_html(review)
    assert "Impact map" in text
    assert "app/core.py" in text
    assert "2 dependent(s)" in text
    assert "depth 2" in text
    assert "app/auth/session" in text


def test_html_notes_panel_renders():
    review = Review(target="main...HEAD", mode="branch", notes=["PR title not supplied"])
    review.score, review.verdict = compute_score(review)
    text = render_html(review)
    assert "PR title not supplied" in text
    assert '<ul class="notes">' in text
