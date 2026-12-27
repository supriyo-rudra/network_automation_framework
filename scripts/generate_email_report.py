"""Parse Robot Framework output.xml and build a detailed HTML email report.

Features:
- Lists every test case (status, duration, tags, error message).
- Pinpoints the exact failing keyword, script file path, and line number.
- Captures every COMMAND and OUTPUT log line executed in each test.
- Includes direct clickable links to GitHub Pages report.html, log.html,
  and the GitHub Actions run page (no zip file required).
"""

from __future__ import annotations

import html
import os
from pathlib import Path
from typing import Any

from robot.api import ExecutionResult


def _rel_source(source: Any) -> str:
    if not source:
        return "unknown"
    src_str = str(source)
    cwd = str(Path.cwd())
    if src_str.startswith(cwd):
        return src_str[len(cwd):].lstrip("/")
    return src_str


def _collect_keyword_trace(keywords: Any, test_failed: bool, parent_kw: str = "") -> tuple[list[dict[str, str]], dict[str, Any] | None]:
    """Recursively collect command/output logs and the failing keyword location."""
    logs: list[dict[str, str]] = []
    failure_loc: dict[str, Any] | None = None

    for item in keywords or []:
        # Robot Framework 7+ stores Message objects directly inside .body
        if hasattr(item, "message") and hasattr(item, "level") and not hasattr(item, "body"):
            text = (item.message or "").strip()
            if text and (
                text.startswith(("COMMAND:", "OUTPUT:", "PAYLOAD:", "NOTIFICATION:", "GET RETRIEVAL:"))
                or item.level in {"FAIL", "ERROR"}
            ):
                logs.append(
                    {
                        "keyword": parent_kw or "step",
                        "level": item.level,
                        "message": text,
                    }
                )
            continue

        kw_name = getattr(item, "name", parent_kw or "step")
        for msg in getattr(item, "messages", []):
            text = (msg.message or "").strip()
            if text and (
                text.startswith(("COMMAND:", "OUTPUT:", "PAYLOAD:", "NOTIFICATION:", "GET RETRIEVAL:"))
                or msg.level in {"FAIL", "ERROR"}
            ):
                logs.append(
                    {
                        "keyword": kw_name,
                        "level": msg.level,
                        "message": text,
                    }
                )

        child_logs, child_fail = _collect_keyword_trace(getattr(item, "body", []), test_failed, parent_kw=kw_name)
        logs.extend(child_logs)
        if child_fail and not failure_loc:
            failure_loc = child_fail

        if getattr(item, "status", None) == "FAIL" and not failure_loc:
            parent_source = getattr(item.parent, "source", None) if hasattr(item, "parent") else None
            failure_loc = {
                "keyword": kw_name,
                "source": _rel_source(getattr(item, "source", None) or parent_source),
                "lineno": getattr(item, "lineno", None) or "?",
                "message": (getattr(item, "message", "") or "").strip(),
            }

    return logs, failure_loc


def _collect_tests(suite: Any) -> list[dict[str, Any]]:
    tests: list[dict[str, Any]] = []
    for test in getattr(suite, "tests", []):
        logs, failure_loc = _collect_keyword_trace(getattr(test, "body", []), test.status == "FAIL")
        if test.status == "FAIL" and not failure_loc:
            failure_loc = {
                "keyword": test.name,
                "source": _rel_source(getattr(test, "source", getattr(suite, "source", None))),
                "lineno": getattr(test, "lineno", None) or "?",
                "message": (test.message or "").strip(),
            }
        tests.append(
            {
                "name": test.name,
                "status": test.status,
                "elapsed_s": round(test.elapsedtime / 1000.0, 2),
                "tags": list(test.tags),
                "source": _rel_source(getattr(test, "source", getattr(suite, "source", None))),
                "lineno": getattr(test, "lineno", None) or "?",
                "message": (test.message or "").strip(),
                "failure_loc": failure_loc,
                "logs": logs,
            }
        )
    for child in getattr(suite, "suites", []):
        tests.extend(_collect_tests(child))
    return tests


def build_email_html(
    output_xml: Path = Path("reports/robot/output.xml"),
    email_out: Path = Path("reports/email_body.html"),
    summary_md_out: Path = Path("reports/github_step_summary.md"),
) -> None:
    if not output_xml.exists():
        raise FileNotFoundError(f"Robot output.xml not found at {output_xml}")

    result = ExecutionResult(str(output_xml))
    stats = result.statistics.total
    tests = _collect_tests(result.suite)

    overall_status = "PASS" if stats.failed == 0 else "FAIL"
    banner_color = "#16a34a" if overall_status == "PASS" else "#dc2626"
    total_duration_s = round(result.suite.elapsedtime / 1000.0, 2)

    repo = os.getenv("GITHUB_REPOSITORY", "supriyo-rudra/network_automation_framework")
    owner = repo.split("/")[0] if "/" in repo else "supriyo-rudra"
    repo_name = repo.split("/")[1] if "/" in repo else repo
    branch = os.getenv("GITHUB_REF_NAME", "main")
    event_name = os.getenv("GITHUB_EVENT_NAME", "local")
    run_id = os.getenv("GITHUB_RUN_ID", "")
    run_url = os.getenv("GITHUB_RUN_URL") or (
        f"https://github.com/{repo}/actions/runs/{run_id}" if run_id else f"https://github.com/{repo}/actions"
    )
    pages_base = os.getenv("PAGES_BASE_URL", f"https://{owner}.github.io/{repo_name}").rstrip("/")
    report_url = f"{pages_base}/report.html"
    log_url = f"{pages_base}/log.html"
    mode = os.getenv("NAF_DEVICE_MODE", "mock")

    # Build test summary rows
    rows_html: list[str] = []
    details_html: list[str] = []

    for idx, t in enumerate(tests, start=1):
        badge_bg = "#dcfce7" if t["status"] == "PASS" else "#fee2e2"
        badge_fg = "#166534" if t["status"] == "PASS" else "#991b1b"
        tags_str = html.escape(", ".join(t["tags"]))
        loc_text = f"{t['source']}:{t['lineno']}"

        fail_cell = "—"
        if t["status"] == "FAIL" and t["failure_loc"]:
            fl = t["failure_loc"]
            fail_cell = (
                f"<strong>{html.escape(str(fl['source']))}:{html.escape(str(fl['lineno']))}</strong><br/>"
                f"Keyword: <code>{html.escape(fl['keyword'])}</code><br/>"
                f"<span style='color:#991b1b;'>{html.escape(t['message'][:500])}</span>"
            )

        rows_html.append(
            f"<tr>"
            f"<td style='padding:8px;border:1px solid #e5e7eb;'>{idx}</td>"
            f"<td style='padding:8px;border:1px solid #e5e7eb;'><strong>{html.escape(t['name'])}</strong><br/>"
            f"<span style='color:#6b7280;font-size:12px;'>{html.escape(loc_text)} | {tags_str}</span></td>"
            f"<td style='padding:8px;border:1px solid #e5e7eb;text-align:center;'>"
            f"<span style='background:{badge_bg};color:{badge_fg};padding:3px 8px;border-radius:12px;font-weight:bold;font-size:12px;'>{t['status']}</span></td>"
            f"<td style='padding:8px;border:1px solid #e5e7eb;text-align:right;'>{t['elapsed_s']}s</td>"
            f"<td style='padding:8px;border:1px solid #e5e7eb;font-size:12px;'>{fail_cell}</td>"
            f"</tr>"
        )

        # Detailed command & output trace per test
        log_blocks = []
        for entry in t["logs"]:
            msg_text = entry["message"]
            if entry["level"] in {"FAIL", "ERROR"}:
                color, bg = "#991b1b", "#fef2f2"
            elif msg_text.startswith("NOTIFICATION:"):
                color, bg = "#92400e", "#fffbeb"
            elif msg_text.startswith("GET RETRIEVAL:"):
                color, bg = "#0f766e", "#f0fdfa"
            elif msg_text.startswith("COMMAND:"):
                color, bg = "#1d4ed8", "#eff6ff"
            else:
                color, bg = "#111827", "#f9fafb"
            msg_html = html.escape(msg_text[:2000])
            log_blocks.append(
                f"<div style='margin:6px 0;padding:8px;background:{bg};border-left:3px solid {color};font-family:monospace;font-size:12px;white-space:pre-wrap;word-break:break-word;'>"
                f"<strong>[{html.escape(entry['level'])}] {html.escape(entry['keyword'])}</strong>\n{msg_html}</div>"
            )
        if not log_blocks:
            log_blocks.append("<p style='color:#6b7280;font-size:12px;'>No command output logged.</p>")

        details_html.append(
            f"<div style='margin:14px 0;border:1px solid #e5e7eb;border-radius:6px;padding:12px;'>"
            f"<div style='font-weight:bold;font-size:14px;margin-bottom:6px;'>"
            f"{idx}. {html.escape(t['name'])} "
            f"<span style='color:{badge_fg};font-size:12px;'>({t['status']}, {t['elapsed_s']}s)</span>"
            f"</div>"
            f"{''.join(log_blocks)}"
            f"</div>"
        )

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Network Automation Robot Report</title></head>
<body style="font-family:Arial,Helvetica,sans-serif;color:#111827;margin:0;padding:16px;background:#f3f4f6;">
  <div style="max-width:960px;margin:0 auto;background:#ffffff;border-radius:8px;overflow:hidden;border:1px solid #e5e7eb;">
    <div style="background:{banner_color};color:#ffffff;padding:20px 24px;">
      <h1 style="margin:0;font-size:22px;">Network Automation Robot Report — {overall_status}</h1>
      <p style="margin:6px 0 0;font-size:13px;opacity:0.95;">
        Repo: {html.escape(repo)} &nbsp;|&nbsp; Branch: {html.escape(branch)} &nbsp;|&nbsp;
        Trigger: {html.escape(event_name)} &nbsp;|&nbsp; Mode: {html.escape(mode)}
      </p>
    </div>

    <div style="padding:20px 24px;">
      <table style="width:100%;border-collapse:collapse;margin-bottom:18px;text-align:center;">
        <tr>
          <td style="padding:12px;border:1px solid #e5e7eb;background:#f9fafb;"><div style="font-size:22px;font-weight:bold;">{stats.total}</div><div style="font-size:12px;color:#6b7280;">Total</div></td>
          <td style="padding:12px;border:1px solid #e5e7eb;background:#f0fdf4;"><div style="font-size:22px;font-weight:bold;color:#166534;">{stats.passed}</div><div style="font-size:12px;color:#166534;">Passed</div></td>
          <td style="padding:12px;border:1px solid #e5e7eb;background:#fef2f2;"><div style="font-size:22px;font-weight:bold;color:#991b1b;">{stats.failed}</div><div style="font-size:12px;color:#991b1b;">Failed</div></td>
          <td style="padding:12px;border:1px solid #e5e7eb;background:#f9fafb;"><div style="font-size:22px;font-weight:bold;">{total_duration_s}s</div><div style="font-size:12px;color:#6b7280;">Duration</div></td>
        </tr>
      </table>

      <div style="margin:16px 0 24px;">
        <a href="{report_url}" style="display:inline-block;margin:4px 8px 4px 0;padding:10px 16px;background:#2563eb;color:#ffffff;text-decoration:none;border-radius:6px;font-size:13px;font-weight:bold;">Open Detailed Report (report.html)</a>
        <a href="{log_url}" style="display:inline-block;margin:4px 8px 4px 0;padding:10px 16px;background:#0f766e;color:#ffffff;text-decoration:none;border-radius:6px;font-size:13px;font-weight:bold;">Open Execution Logs (log.html)</a>
        <a href="{pages_base}/docs/" style="display:inline-block;margin:4px 8px 4px 0;padding:10px 16px;background:#4f46e5;color:#ffffff;text-decoration:none;border-radius:6px;font-size:13px;font-weight:bold;">Open Documentation Hub</a>
        <a href="{run_url}" style="display:inline-block;margin:4px 0;padding:10px 16px;background:#374151;color:#ffffff;text-decoration:none;border-radius:6px;font-size:13px;font-weight:bold;">View GitHub Actions Run</a>
      </div>

      <h2 style="font-size:16px;border-bottom:2px solid #e5e7eb;padding-bottom:6px;">Test Case Summary</h2>
      <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:24px;">
        <thead>
          <tr style="background:#f3f4f6;">
            <th style="padding:8px;border:1px solid #e5e7eb;text-align:left;">#</th>
            <th style="padding:8px;border:1px solid #e5e7eb;text-align:left;">Test Case (File:Line &amp; Tags)</th>
            <th style="padding:8px;border:1px solid #e5e7eb;text-align:center;">Status</th>
            <th style="padding:8px;border:1px solid #e5e7eb;text-align:right;">Time</th>
            <th style="padding:8px;border:1px solid #e5e7eb;text-align:left;">Failure Location &amp; Reason</th>
          </tr>
        </thead>
        <tbody>
          {''.join(rows_html)}
        </tbody>
      </table>

      <h2 style="font-size:16px;border-bottom:2px solid #e5e7eb;padding-bottom:6px;">Executed Commands &amp; Outputs</h2>
      {''.join(details_html)}

      <p style="font-size:12px;color:#6b7280;margin-top:24px;">
        Full interactive <code>report.html</code> and <code>log.html</code> are attached directly to this email (not zipped) and hosted live on GitHub Pages.
      </p>
    </div>
  </div>
</body>
</html>
"""

    email_out.parent.mkdir(parents=True, exist_ok=True)
    email_out.write_text(full_html, encoding="utf-8")

    # Also write index.html for GitHub Pages landing page
    pages_index = output_xml.parent / "index.html"
    pages_index.write_text(full_html, encoding="utf-8")

    # Write concise GitHub Step Summary markdown
    md_lines = [
        f"## Network Automation Robot Report — **{overall_status}**",
        "",
        f"- **Total:** {stats.total} | **Passed:** {stats.passed} | **Failed:** {stats.failed} | **Duration:** {total_duration_s}s",
        f"- **Mode:** `{mode}` | **Branch:** `{branch}` | **Trigger:** `{event_name}`",
        f"- **Hosted Reports:** [Detailed Report (`report.html`)]({report_url}) | [Execution Logs (`log.html`)]({log_url})",
        "",
        "| # | Test Case | Status | Time | Failure Location |",
        "|---|---|---|---|---|",
    ]
    for idx, t in enumerate(tests, start=1):
        loc = "—"
        if t["status"] == "FAIL" and t["failure_loc"]:
            fl = t["failure_loc"]
            loc = f"`{fl['source']}:{fl['lineno']}` ({fl['keyword']})"
        md_lines.append(f"| {idx} | {t['name']} | `{t['status']}` | {t['elapsed_s']}s | {loc} |")
    summary_md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Generated {email_out}, {pages_index}, and {summary_md_out}")


if __name__ == "__main__":
    build_email_html()
