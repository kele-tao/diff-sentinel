# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-23

### Added

- `--format html`: a self-contained interactive report. Inline CSS and vanilla
  JavaScript, no external fonts or requests. The severity tiles are filter
  buttons, a text box searches rule id, path, line, evidence and fix across every
  finding, and the score ring, tiles and counter always agree with the other
  output formats because they render the same `Review` object.
- `--format sarif`: SARIF 2.1.0 output for GitHub code scanning. One `result`
  per finding, one `reportingDescriptor` per rule that fired, `ruleIndex`
  pointing at the descriptor, levels `error` (critical, high), `warning`
  (medium) and `note` (low, info), plus `properties["security-severity"]` for
  the GitHub security tab. Diff-wide findings without a file are emitted without
  `locations`.
- `examples/verify.py` now also checks both new renderers against the example
  patch, so the published samples cannot drift.

### Fixed

- `examples/make_patch.py` and `examples/branch_review.py` shared the
  `.demo-work` scratch directory. Running the CI order (make the patch, then
  review the branch) made the branch review reuse the patch generator's
  repository, where the change sits on `main`, so it reported an empty diff.
  Each script now owns a sub-directory (`.demo-work/patch-repo`,
  `.demo-work/branch-repo`) and the fixture copier skips `__pycache__`, which
  also broke the test fixture when a stray `.pyc` sat in `examples/`.
  CI now asserts the branch review prints the impact map and the verdict, so
  the regression cannot come back silently.

### Changed

- `docs/sample-review.html` and `docs/sample-review.sarif` are committed next to
  the Markdown and JSON samples; `docs/screenshot.png` is now a real render of
  the HTML report and the terminal render moved to `docs/terminal-card.png`.
- The stray `review.json` that the CI smoke step writes is no longer tracked and
  is listed in `.gitignore`.

## [1.0.0] - 2026-02-14

### Added

- Unified diff parser (`--patch`, `--staged`, stdin) that accepts git, GNU diff
  and GitHub output, including renames, binary markers and CRLF patches.
- Git-backed review (`--base REF`) with merge-base resolution, commit metadata
  and PR-hygiene checks.
- 19 rules across nine analysers: change risk, missing tests, deleted
  assertions, migration hazards, dependency additions, secrets, debug
  leftovers, large/unrelated changes and PR hygiene.
- Transitive change-impact map built from a stdlib Python `ast` import graph
  plus a regex scanner for JavaScript and TypeScript.
- 0-100 review-readiness score with `--fail-on SEVERITY` exit-code gate.
- Output formats: terminal review card, Markdown for PR comments, JSON, and a
  ready-to-commit GitHub Actions workflow (`--emit-ci`).
- `rules` subcommand that lists the catalogue from a single source of truth.
- Tests offline and deterministic; benchmarks that write their own tables.

### Known limitations

- The import graph is best effort: dynamic imports, `importlib`, path aliases
  (tsconfig/webpack) and monorepo workspaces are not resolved.
- Licence detection uses a bundled table of ~50 popular packages; unknown
  packages are reported as unknown rather than guessed.
- Only Python and JavaScript/TypeScript participate in the impact map; other
  languages are still reviewed by the rules, just without dependents.

[1.1.0]: https://github.com/kele-tao/diff-sentinel/releases/tag/v1.1.0
[1.0.0]: https://github.com/kele-tao/diff-sentinel/releases/tag/v1.0.0
