"""Render a portable evidence report from CI artifacts using only the standard library."""

import json
import os
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SOURCES = {
    "API and state": [REPORTS / "backend.xml"],
    "Java consumer": sorted((ROOT / "java-client/target/surefire-reports").glob("TEST-*.xml")),
    "Live replay and CLI": [REPORTS / "wiremock.xml"],
}


def results(paths):
    rows = []
    for path in paths:
        if path.is_file():
            for test in ElementTree.parse(path).iter("testcase"):
                status = next(
                    (tag for tag in ("failure", "error", "skipped") if test.find(tag) is not None),
                    "passed",
                )
                rows.append((test.get("name", "Unnamed test"), status, float(test.get("time", 0))))
    return rows


def load_report():
    try:
        return json.loads((REPORTS / "contracts.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def pill(status):
    kind = "ok" if status == "passed" else "bad"
    return f'<span class="{kind}">{escape(status.upper())}</span>'


def main():
    REPORTS.mkdir(exist_ok=True)
    suites = {title: results(files) for title, files in SOURCES.items()}
    case_count = sum(map(len, suites.values()))
    passed = sum(status == "passed" for rows in suites.values() for _, status, _ in rows)
    catalog = json.loads((ROOT / "backend/app/contracts.json").read_text())
    expected = {
        (service, key): steps
        for service, spec in catalog.items()
        for key, steps in spec["scenarios"].items()
    }
    report = load_report()
    records = report.get("scenarios", [])
    actual = {(row["service"], row["key"]): row for row in records}
    matched = sum(actual.get(pair, {}).get("status") == "passed" for pair in expected)
    complete = (
        report.get("passed") is True
        and report.get("checked") == len(expected) == len(records) == matched
        and expected.keys() == actual.keys()
        and bool(expected)
    )
    success = all(suites.values()) and passed == case_count and complete
    verdict = "passed" if success else "failed"
    summary = (
        f"{passed}/{case_count} tests passed · {matched}/{len(expected)} seeded scenarios passed"
    )
    print(verdict.upper(), summary)
    if job_summary := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(job_summary, "a") as stream:
            print(f"## Service virtualization · {verdict.upper()}\n\n{summary}\n", file=stream)
            for title, rows in suites.items():
                passed_count = sum(status == "passed" for _, status, _ in rows)
                result = f"{passed_count}/{len(rows)}" if rows else "Missing results"
                print(f"- {title} — {result}", file=stream)
            if not complete:
                print("\nContract evidence failed or was incomplete.", file=stream)

    cards = []
    for title, rows in suites.items():
        n = sum(status == "passed" for _, status, _ in rows)
        elapsed = sum(seconds for _, _, seconds in rows)
        details = "".join(
            f"<li><code>{escape(name)}</code>{pill(status)}</li>" for name, status, _ in rows
        )
        score = f"{n} / {len(rows)}" if rows else "Missing"
        cards.append(f"""<details><summary>{title}<b>{score}</b>
            <small>{elapsed:.2f} s · View cases</small></summary>
            <ol>{details or "<li>No results available</li>"}</ol></details>""")

    table = []
    for service, key in sorted(set(expected) | set(actual)):
        row = actual.get((service, key), {})
        statuses = " → ".join(str(step["status"]) for step in expected.get((service, key), []))
        errors = escape(" · ".join(row.get("errors", [])))
        version = "v" + str(row["version"]) if "version" in row else "—"
        table.append(f"""<tr><td>{escape(service)}</td><td><code>{escape(key)}</code><small>{errors}</small></td>
          <td>{version}</td><td>{statuses or "—"}</td><td>{pill(row.get("status", "missing"))}</td></tr>""")

    stamp = datetime.now(UTC).strftime("%d %b %Y · %H:%M UTC")
    sha = escape(os.getenv("GITHUB_SHA", "")[:10])
    run = escape(os.getenv("GITHUB_RUN_ID", ""))
    repo = escape(os.getenv("GITHUB_REPOSITORY", ""))
    source = (
        f'<a href="https://github.com/{repo}/actions/runs/{run}">GitHub Actions · {sha}</a>'
        if run
        else "Local run"
    )
    template = (ROOT / "scripts/report.html").read_text()
    output = (
        template.replace("{{stamp}}", stamp)
        .replace("{{source}}", source)
        .replace("{{summary}}", summary)
    )
    warning = (
        ""
        if complete
        else "<p>Contract data was missing, inconsistent or outside the expected catalog.</p>"
    )
    output = output.replace("{{verdict}}", pill(verdict)).replace("{{cards}}", "".join(cards))
    output = output.replace("{{warning}}", warning).replace("{{rows}}", "".join(table))
    (REPORTS / "virtualization-report.html").write_text(output)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
