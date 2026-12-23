"""Interactive HTML report renderer.

One ``Review`` in, one self-contained HTML file out: inline CSS, inline vanilla
JavaScript, no external fonts and no network requests, so the report opens
offline and can be uploaded as a CI artefact unchanged.

The page carries the same numbers as the terminal card, the Markdown comment,
the JSON payload and the SARIF log because all five renderers read the same
``Review`` object. On top of that it adds two things a terminal cannot: the
severity tiles double as a filter, and a text box filters every finding by rule
id, path, evidence or fix text.

Every value from the diff is HTML-escaped before it reaches the document, so a
patch that contains ``<script>`` cannot break the report.
"""

from __future__ import annotations

import html

from .model import Finding, Review, Severity

SEVERITY_ORDER: tuple[Severity, ...] = (
    Severity.CRITICAL,
    Severity.HIGH,
    Severity.MEDIUM,
    Severity.LOW,
    Severity.INFO,
)

#: Accent colour per severity, mirrored in the terminal palette and the SARIF levels.
SEVERITY_COLOR: dict[Severity, str] = {
    Severity.CRITICAL: "#f43f5e",
    Severity.HIGH: "#fb923c",
    Severity.MEDIUM: "#facc15",
    Severity.LOW: "#38bdf8",
    Severity.INFO: "#94a3b8",
}

#: Ring colour by score band, aligned with scoring.VERDICTS.
SCORE_BANDS: tuple[tuple[int, str], ...] = (
    (90, "#4ade80"),
    (75, "#a3e635"),
    (55, "#facc15"),
    (30, "#fb923c"),
    (0, "#f43f5e"),
)

RING_RADIUS = 52
RING_CIRCUMFERENCE = 2 * 3.141592653589793 * RING_RADIUS


def esc(text: str) -> str:
    """HTML-escape text so diff content cannot inject markup."""
    return html.escape(text, quote=True)


def score_color(score: int) -> str:
    """Colour of the score ring for a 0..100 score."""
    for floor, color in SCORE_BANDS:
        if score >= floor:
            return color
    return SCORE_BANDS[-1][1]


def _version() -> str:
    """Current package version (imported lazily to avoid an import cycle)."""
    from . import __version__

    return __version__


def search_text(finding: Finding) -> str:
    """Lower-cased haystack the client-side filter matches against."""
    parts = [
        finding.severity.value,
        finding.rule,
        finding.title,
        finding.path or "",
        finding.location,
        finding.evidence,
        finding.fix,
    ]
    return " ".join(part for part in parts if part).lower().replace("\n", " ")


def render_ring(review: Review) -> str:
    """SVG score ring: the filled arc is score/100 of the circle."""
    color = score_color(review.score)
    filled = RING_CIRCUMFERENCE * max(0, min(100, review.score)) / 100
    # A zero-length dash with a round cap still paints a dot, so the arc is only
    # drawn when there is something to draw.
    arc = ""
    if filled > 0:
        arc = (
            '<circle cx="60" cy="60" r="'
            + str(RING_RADIUS)
            + '" fill="none" stroke="'
            + color
            + '" stroke-width="10" stroke-linecap="round" stroke-dasharray="'
            + f"{filled:.2f} {RING_CIRCUMFERENCE:.2f}"
            + '" transform="rotate(-90 60 60)"/>'
        )
    return (
        '<svg class="ring" viewBox="0 0 120 120" width="132" height="132" role="img" '
        'aria-label="Review readiness score '
        + str(review.score)
        + ' out of 100">'
        '<circle cx="60" cy="60" r="'
        + str(RING_RADIUS)
        + '" fill="none" stroke="rgba(148,163,184,.22)" stroke-width="10"/>'
        + arc
        + '<text class="score" x="60" y="64" text-anchor="middle">'
        + str(review.score)
        + "</text>"
        '<text class="sub" x="60" y="82" text-anchor="middle">OUT OF 100</text>'
        "</svg>"
    )


def render_tiles(review: Review) -> str:
    """Severity summary tiles; each one is a filter button for that severity."""
    counts = review.severity_counts()
    tiles: list[str] = []
    for severity in SEVERITY_ORDER:
        count = counts[severity.value]
        css = "tile" + ("" if count else " zero")
        tiles.append(
            '<button type="button" class="'
            + css
            + '" data-filter="'
            + severity.value
            + '" aria-pressed="false" style="--tone:'
            + SEVERITY_COLOR[severity]
            + '"><span class="n">'
            + str(count)
            + '</span><span class="l">'
            + esc(severity.label)
            + "</span></button>"
        )
    return "\n".join(tiles)


def render_finding_html(finding: Finding, index: int) -> str:
    """One finding card: severity rail, title, location, evidence and fix."""
    color = SEVERITY_COLOR[finding.severity]
    parts: list[str] = [
        '<article class="finding" data-sev="'
        + finding.severity.value
        + '" data-search="'
        + esc(search_text(finding))
        + '" style="--tone:'
        + color
        + '">',
        '<span class="pub"></span><div class="inner">',
        '<div class="fhead"><span class="fnum">' + f"{index:02d}" + "</span>",
        '<span class="pill">' + esc(finding.severity.label) + "</span>",
        "<h3>" + esc(finding.title) + "</h3></div>",
        '<div class="fmeta"><code class="loc">' + esc(finding.location) + "</code>",
        '<span class="rule">' + esc(finding.rule) + "</span></div>",
    ]
    if finding.evidence:
        parts.append(
            '<pre class="evidence"><span class="caret">&#8250;</span>'
            + esc(finding.evidence)
            + "</pre>"
        )
    if finding.fix:
        parts.append(
            '<div class="fix"><span class="tag">FIX</span><span>'
            + esc(finding.fix)
            + "</span></div>"
        )
    parts.append("</div></article>")
    return "".join(parts)


def render_impact(review: Review) -> str:
    """Impact map panel; empty string when the review has no import graph."""
    if not review.impact:
        return ""
    biggest = max(len(entry.dependents) for entry in review.impact) or 1
    rows: list[str] = []
    for entry in review.impact[:15]:
        width = max(4, round(100 * len(entry.dependents) / biggest))
        names = " · ".join(entry.dependents[:6])
        if len(entry.dependents) > 6:
            names += " · +" + str(len(entry.dependents) - 6) + " more"
        rows.append(
            '<div class="impRow"><code class="impPath">'
            + esc(entry.path)
            + '</code><span class="bar"><i style="width:'
            + str(width)
            + '%"></i></span><span class="impCount">'
            + str(len(entry.dependents))
            + " dependent(s) · depth "
            + str(entry.max_depth)
            + '</span><div class="impDeps">'
            + esc(names)
            + "</div></div>"
        )
    hidden = ""
    if len(review.impact) > 15:
        hidden = (
            '<div class="sub">+'
            + str(len(review.impact) - 15)
            + " more modules; see --format json for the full map.</div>"
        )
    return (
        '<section class="panel"><h2>Impact map</h2>'
        '<div class="sub">Modules that transitively import a changed file.</div>'
        + "".join(rows)
        + hidden
        + "</section>"
    )


def render_html(review: Review) -> str:
    """Render the whole review as one self-contained HTML document."""
    counts = review.severity_counts()
    findings_html = "\n".join(
        render_finding_html(finding, index) for index, finding in enumerate(review.findings, 1)
    )
    if review.findings:
        body = findings_html + (
            '\n<div class="empty" id="none" hidden>No finding matches the current filter.</div>'
        )
        count_line = "Showing " + str(len(review.findings)) + " of " + str(len(review.findings))
    else:
        body = '<div class="clean">No findings. Every rule passed.</div>'
        count_line = "Showing 0 of 0"
    notes_html = ""
    if review.notes:
        notes_html = (
            '<section class="panel"><h2>Notes</h2><ul class="notes">'
            + "".join("<li>" + esc(note) + "</li>" for note in review.notes)
            + "</ul></section>"
        )
    version = esc(_version())
    title = esc(review.target)
    chips = (
        '<span class="chip"><b>'
        + str(review.files)
        + "</b> files</span>"
        '<span class="chip"><b>+'
        + str(review.added)
        + "</b> added</span>"
        '<span class="chip"><b>-'
        + str(review.removed)
        + "</b> removed</span>"
        '<span class="chip"><b>'
        + str(len(review.findings))
        + "</b> findings</span>"
    )
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>diff-sentinel report - "
        + title
        + "</title><style>"
        + CSS
        + "</style></head><body><main class=\"page\">"
        '<header class="top"><div class="brand"><span class="mark">&#9670;</span>diff-sentinel'
        '<span class="ver">v'
        + version
        + '</span></div><div class="target">'
        + esc(review.mode)
        + " review of <strong>"
        + title
        + "</strong></div></header>"
        '<section class="hero">'
        + render_ring(review)
        + '<div class="heroText"><div class="eyebrow">REVIEW READINESS</div>'
        '<div class="verdict">'
        + esc(review.verdict)
        + '</div><div class="chips">'
        + chips
        + "</div></div></section>"
        '<section class="tiles" aria-label="Filter findings by severity">'
        + render_tiles(review)
        + "</section>"
        '<section class="tools"><input id="q" type="search" autocomplete="off" '
        'placeholder="Filter findings by rule, path, evidence or fix..." '
        'aria-label="Filter findings">'
        '<button type="button" class="reset" id="reset">Reset</button>'
        '<span class="count" id="count">'
        + count_line
        + '</span></section>'
        '<section class="findings" id="findings">'
        + body
        + "</section>"
        + render_impact(review)
        + notes_html
        + '<footer><span>diff-sentinel v'
        + version
        + " - static review, no LLM, no network. Score: 100 minus a fixed penalty "
        "per finding, plus a small bonus for changed test files.</span>"
        "<span>Rule counts: "
        + " / ".join(
            str(counts[severity.value]) + " " + severity.value for severity in SEVERITY_ORDER
        )
        + "</span></footer></main><script>"
        + SCRIPT
        + "</script></body></html>\n"
    )


#: Stylesheet. Kept as one constant so the report is a single file with no requests.
CSS = """
:root{--bg:#0b0f17;--panel:#111827;--panel2:#0d1420;--line:#1f2937;--line2:#2a3648;
--text:#e5e7eb;--muted:#8b9bb4;--accent:#22d3ee;--ok:#4ade80;color-scheme:dark}
@media (prefers-color-scheme: light){:root{--bg:#eef2f8;--panel:#ffffff;--panel2:#f6f8fc;
--line:#dfe6f0;--line2:#cdd8e8;--text:#0f172a;--muted:#5b6b82;--ok:#16a34a;color-scheme:light}}
*{box-sizing:border-box}
html,body{margin:0}
body{background:radial-gradient(1100px 520px at 12% -12%,rgba(34,211,238,.10),transparent 60%),
var(--bg);color:var(--text);
font:14px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;
-webkit-font-smoothing:antialiased}
code,pre,.mono{font-family:ui-monospace,SFMono-Regular,Consolas,"Cascadia Mono",monospace}
.page{max-width:1080px;margin:0 auto;padding:26px 24px 36px}
.top{display:flex;align-items:baseline;justify-content:space-between;gap:16px;flex-wrap:wrap;
margin-bottom:18px}
.brand{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:700;letter-spacing:.2px}
.brand .mark{color:var(--accent);font-size:13px}
.brand .ver{color:var(--muted);font-weight:500;font-size:12px;border:1px solid var(--line2);
border-radius:999px;padding:1px 8px}
.target{color:var(--muted);font-size:13px}
.target strong{color:var(--text);font-weight:600}
.hero{display:flex;gap:22px;align-items:center;background:linear-gradient(180deg,var(--panel),var(--panel2));
border:1px solid var(--line);border-radius:18px;padding:18px 22px}
.ring{flex:0 0 auto}
.ring .score{font-size:34px;font-weight:800;fill:var(--text)}
.ring .sub{font-size:9px;font-weight:700;fill:var(--muted);letter-spacing:.14em}
.eyebrow{font-size:11px;font-weight:700;letter-spacing:.16em;color:var(--muted)}
.verdict{font-size:24px;font-weight:750;letter-spacing:-.01em;margin:4px 0 10px}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.chip{background:var(--panel2);border:1px solid var(--line2);border-radius:999px;padding:3px 11px;
font-size:12px;color:var(--muted)}
.chip b{color:var(--text);font-weight:650}
.tiles{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin-top:14px}
.tile{appearance:none;cursor:pointer;text-align:left;background:var(--panel);color:var(--text);
border:1px solid var(--line);border-top:3px solid var(--tone);border-radius:12px;padding:9px 12px;
transition:transform .15s,box-shadow .15s;font:inherit}
.tile:hover{transform:translateY(-1px)}
.tile[aria-pressed="true"]{box-shadow:0 0 0 1px var(--tone) inset;border-color:var(--tone)}
.tile.zero{opacity:.5}
.tile .n{display:block;font-size:22px;font-weight:800;line-height:1.15}
.tile .l{font-size:10.5px;font-weight:700;letter-spacing:.12em;color:var(--muted)}
.tools{display:flex;gap:10px;align-items:center;margin:16px 0 10px;flex-wrap:wrap}
#q{flex:1 1 260px;min-width:220px;background:var(--panel);border:1px solid var(--line2);
color:var(--text);border-radius:10px;padding:9px 12px;font:inherit;font-size:13px}
#q:focus{outline:2px solid rgba(34,211,238,.35);outline-offset:1px;border-color:var(--accent)}
.reset{cursor:pointer;background:var(--panel);border:1px solid var(--line2);color:var(--muted);
border-radius:10px;padding:9px 14px;font:inherit;font-size:13px}
.reset:hover{color:var(--text)}
.tools .count{color:var(--muted);font-size:12px;margin-left:auto}
.findings{display:flex;flex-direction:column;gap:10px}
.finding{display:flex;background:var(--panel);border:1px solid var(--line);border-radius:12px;
overflow:hidden}
.finding[hidden]{display:none}
.finding .pub{flex:0 0 4px;width:4px;background:var(--tone)}
.finding .inner{flex:1;min-width:0;padding:12px 16px 13px}
.fhead{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
.fnum{min-width:20px;color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.pill{font-size:10.5px;font-weight:800;letter-spacing:.1em;color:#0b0f17;background:var(--tone);
border-radius:5px;padding:2px 7px}
.fhead h3{margin:0;font-size:14.5px;font-weight:650;letter-spacing:-.005em}
.fmeta{display:flex;gap:10px;align-items:center;margin:6px 0 0;flex-wrap:wrap;font-size:12.5px}
.loc{color:var(--accent)}
.rule{color:var(--muted);border:1px solid var(--line2);border-radius:6px;padding:1px 7px;
font-size:11.5px}
.evidence{margin:9px 0 0;background:var(--panel2);border:1px solid var(--line);border-radius:8px;
padding:8px 11px;font-size:12.5px;color:var(--text);white-space:pre-wrap;word-break:break-word}
.evidence .caret{color:var(--tone);font-weight:700;margin-right:8px}
.fix{display:flex;gap:9px;align-items:baseline;margin-top:8px;font-size:12.5px;
color:var(--muted)}
.fix .tag{flex:0 0 auto;font-size:10px;font-weight:800;letter-spacing:.12em;color:var(--ok);
border:1px solid rgba(74,222,128,.35);background:rgba(74,222,128,.08);border-radius:5px;
padding:1px 6px}
.clean{background:rgba(74,222,128,.08);border:1px solid rgba(74,222,128,.35);color:var(--ok);
border-radius:12px;padding:16px 18px;font-weight:600}
.empty{color:var(--muted);text-align:center;padding:22px;border:1px dashed var(--line2);
border-radius:12px}
.panel{margin-top:18px;background:var(--panel);border:1px solid var(--line);border-radius:14px;
padding:16px 18px}
.panel h2{margin:0;font-size:14px;font-weight:700}
.panel .sub{color:var(--muted);font-size:12px;margin:2px 0 10px}
.impRow{display:grid;grid-template-columns:minmax(140px,1fr) minmax(80px,1.4fr) auto;gap:4px 12px;
align-items:center;font-size:12.5px;padding:6px 0;border-top:1px solid var(--line)}
.impPath{color:var(--accent)}
.bar{height:7px;border-radius:999px;background:var(--line);overflow:hidden}
.bar i{display:block;height:100%;border-radius:999px;
background:linear-gradient(90deg,#22d3ee,#818cf8)}
.impCount{color:var(--muted);font-size:12px;white-space:nowrap}
.impDeps{grid-column:1/-1;color:var(--muted);font-size:11.5px}
.notes{margin:6px 0 0;padding-left:18px;color:var(--muted);font-size:12.5px}
footer{margin-top:22px;color:var(--muted);font-size:11.5px;display:flex;justify-content:space-between;
gap:12px;flex-wrap:wrap}
@media (max-width:720px){.tiles{grid-template-columns:repeat(2,1fr)}
.hero{flex-direction:column;align-items:flex-start}}
"""

#: Client-side filtering. No framework, no network, works when opened from disk.
SCRIPT = """
(function(){
  var cards = Array.prototype.slice.call(document.querySelectorAll('.finding'));
  var tiles = Array.prototype.slice.call(document.querySelectorAll('.tile'));
  var input = document.getElementById('q');
  var count = document.getElementById('count');
  var none = document.getElementById('none');
  var reset = document.getElementById('reset');
  var active = 'all';
  function apply(){
    var term = ((input && input.value) || '').trim().toLowerCase();
    var shown = 0;
    cards.forEach(function(card){
      var sev = card.getAttribute('data-sev');
      var hay = card.getAttribute('data-search') || '';
      var hit = (active === 'all' || sev === active) && (term === '' || hay.indexOf(term) !== -1);
      if (hit) { card.removeAttribute('hidden'); shown++; }
      else { card.setAttribute('hidden', ''); }
    });
    if (count) { count.textContent = 'Showing ' + shown + ' of ' + cards.length; }
    if (none) {
      if (shown === 0 && cards.length) { none.removeAttribute('hidden'); }
      else { none.setAttribute('hidden', ''); }
    }
  }
  tiles.forEach(function(tile){
    tile.addEventListener('click', function(){
      var sev = tile.getAttribute('data-filter');
      active = active === sev ? 'all' : sev;
      tiles.forEach(function(other){
        other.setAttribute('aria-pressed',
          other.getAttribute('data-filter') === active ? 'true' : 'false');
      });
      apply();
    });
  });
  if (input) { input.addEventListener('input', apply); }
  if (reset) {
    reset.addEventListener('click', function(){
      active = 'all';
      tiles.forEach(function(other){ other.setAttribute('aria-pressed', 'false'); });
      if (input) { input.value = ''; }
      apply();
    });
  }
})();
"""
