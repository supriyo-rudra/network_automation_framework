"""Parse Robot Framework output.xml into a simple, human-readable HTML email report.

Author: Supriyo Rudra

Outputs:
- reports/email_body.html         (clean email body, natural wording, plain styling)
- reports/robot/index.html        (GitHub Pages landing page with subtle watermark)
- reports/github_step_summary.md  (concise markdown summary for GitHub Actions)

Also adds a subtle 'Supriyo Rudra' diagonal watermark into Robot's report.html & log.html.
"""

from __future__ import annotations

import html
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from robot.api import ExecutionResult

WATERMARK_TEXT = "Supriyo Rudra"
TRACE_PREFIXES = ("COMMAND:", "OUTPUT:", "PAYLOAD:", "NOTIFICATION:", "GET RETRIEVAL:")
WATERMARK_STYLE = (
    "<style id=\"sr-watermark\">"
    "body::before{content:\"\";position:fixed;inset:0;pointer-events:none;z-index:9999;"
    "background-image:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' "
    "width='320' height='200'%3E%3Ctext x='50%25' y='50%25' dominant-baseline='middle' "
    "text-anchor='middle' transform='rotate(-24 160 100)' fill='%23172b4d' fill-opacity='0.045' "
    "font-family='Arial,sans-serif' font-size='20' font-weight='700' letter-spacing='2'%3E"
    "Supriyo%20Rudra%3C/text%3E%3C/svg%3E\");background-repeat:repeat;}"
    "</style>"
)


def _rel_source(source: Any) -> str:
    if not source:
        return "unknown"
    src_str = str(source)
    cwd = str(Path.cwd())
    return src_str[len(cwd):].lstrip("/") if src_str.startswith(cwd) else src_str


def _extract_log_entry(keyword: str, level: str, raw_message: str) -> dict[str, str] | None:
    text = (raw_message or "").strip()
    if text and (text.startswith(TRACE_PREFIXES) or level in {"FAIL", "ERROR"}):
        return {"keyword": keyword or "step", "level": level, "message": text}
    return None


def _collect_keyword_trace(items: Any, parent_kw: str = "") -> tuple[list[dict[str, str]], dict[str, Any] | None]:
    logs: list[dict[str, str]] = []
    failure_loc: dict[str, Any] | None = None

    for item in items or []:
        if hasattr(item, "message") and hasattr(item, "level") and not hasattr(item, "body"):
            if entry := _extract_log_entry(parent_kw, item.level, item.message):
                logs.append(entry)
            continue

        kw_name = getattr(item, "name", parent_kw or "step")
        for msg in getattr(item, "messages", []):
            if entry := _extract_log_entry(kw_name, msg.level, msg.message):
                logs.append(entry)

        child_logs, child_fail = _collect_keyword_trace(getattr(item, "body", []), parent_kw=kw_name)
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
        logs, failure_loc = _collect_keyword_trace(getattr(test, "body", []))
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


def _inject_watermark(html_path: Path) -> None:
    if not html_path.exists():
        return
    content = html_path.read_text(encoding="utf-8")
    if 'id="sr-watermark"' in content:
        return
    if "</head>" in content:
        html_path.write_text(content.replace("</head>", f"{WATERMARK_STYLE}</head>", 1), encoding="utf-8")


def _trigger_label(event_name: str) -> str:
    return {
        "schedule": "nightly scheduled run",
        "pull_request": "pull request run",
        "push": "push to main",
        "workflow_dispatch": "manual run",
    }.get(event_name, f"{event_name} run")


def _render_html(
    *,
    stats: Any,
    tests: list[dict[str, Any]],
    duration_s: float,
    branch: str,
    event_name: str,
    mode: str,
    run_date: str,
    report_url: str,
    log_url: str,
    docs_url: str,
    run_url: str,
    with_watermark: bool = False,
) -> str:
    rows = []
    details = []
    for idx, t in enumerate(tests, start=1):
        status_color = "#15803d" if t["status"] == "PASS" else "#b91c1c"
        note = "—"
        if t["status"] == "FAIL" and t["failure_loc"]:
            fl = t["failure_loc"]
            note = (
                f"<strong>{html.escape(str(fl['source']))}:{html.escape(str(fl['lineno']))}</strong> "
                f"({html.escape(fl['keyword'])})<br/>"
                f"<span style='color:#b91c1c;'>{html.escape(t['message'][:400])}</span>"
            )
        rows.append(
            f"<tr>"
            f"<td style='padding:6px 8px;border:1px solid #e2e8f0;color:#64748b;'>{idx}</td>"
            f"<td style='padding:6px 8px;border:1px solid #e2e8f0;'>{html.escape(t['name'])}</td>"
            f"<td style='padding:6px 8px;border:1px solid #e2e8f0;color:{status_color};font-weight:600;'>{t['status']}</td>"
            f"<td style='padding:6px 8px;border:1px solid #e2e8f0;text-align:right;color:#475569;'>{t['elapsed_s']}s</td>"
            f"<td style='padding:6px 8px;border:1px solid #e2e8f0;font-size:12px;'>{note}</td>"
            f"</tr>"
        )

        # Keep command / output / notification / get trace clean and plain
        if t["logs"]:
            lines_html = []
            for entry in t["logs"]:
                border_col = "#b91c1c" if entry["level"] in {"FAIL", "ERROR"} else "#cbd5e1"
                msg_escaped = html.escape(entry["message"][:1600])
                lines_html.append(
                    f"<div style='margin:4px 0;padding:6px 10px;border-left:2px solid {border_col};"
                    f"background:#f8fafc;font-family:Consolas,Menlo,monospace;font-size:11.5px;"
                    f"white-space:pre-wrap;word-break:break-word;color:#1e293b;'>"
                    f"{msg_escaped}</div>"
                )
            details.append(
                f"<div style='margin:14px 0;'>"
                f"<div style='font-size:13px;font-weight:600;margin-bottom:4px;color:#0f172a;'>"
                f"{idx}. {html.escape(t['name'])} "
                f"<span style='color:{status_color};font-weight:normal;'>({t['status']}, {t['elapsed_s']}s)</span>"
                f"</div>{''.join(lines_html)}</div>"
            )

    summary_line = (
        f"All {stats.total} tests passed in {duration_s}s."
        if stats.failed == 0
        else f"{stats.failed} of {stats.total} tests failed ({stats.passed} passed) in {duration_s}s."
    )
    head_extra = WATERMARK_STYLE if with_watermark else ""
    body_style = (
        "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;"
        "color:#1e293b;font-size:14px;line-height:1.5;margin:0;padding:24px;background:#ffffff;"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Network Automation Run Report — {WATERMARK_TEXT}</title>{head_extra}</head>
<body style="{body_style}">
  <div style="max-width:860px;margin:0 auto;">
    <p style="margin:0 0 12px;">Hi Supriyo,</p>
    <p style="margin:0 0 14px;">
      Here are the results from the latest {_trigger_label(event_name)} on <strong>{html.escape(branch)}</strong>
      ({html.escape(mode)} mode, {html.escape(run_date)}).<br/>
      <strong>{summary_line}</strong>
    </p>

    <p style="margin:0 0 18px;font-size:13px;">
      <strong>Quick links:</strong>
      <a href="{report_url}" style="color:#0052cc;">Report (report.html)</a> &nbsp;|&nbsp;
      <a href="{log_url}" style="color:#0052cc;">Execution Log (log.html)</a> &nbsp;|&nbsp;
      <a href="{docs_url}" style="color:#0052cc;">Documentation</a> &nbsp;|&nbsp;
      <a href="{run_url}" style="color:#0052cc;">GitHub Actions Run</a>
    </p>

    <h3 style="font-size:15px;margin:18px 0 8px;border-bottom:1px solid #cbd5e1;padding-bottom:4px;">Test Results ({stats.passed}/{stats.total} passed)</h3>
    <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:20px;">
      <thead>
        <tr style="background:#f1f5f9;">
          <th style="padding:6px 8px;border:1px solid #e2e8f0;text-align:left;">#</th>
          <th style="padding:6px 8px;border:1px solid #e2e8f0;text-align:left;">Test Case</th>
          <th style="padding:6px 8px;border:1px solid #e2e8f0;text-align:left;">Result</th>
          <th style="padding:6px 8px;border:1px solid #e2e8f0;text-align:right;">Time</th>
          <th style="padding:6px 8px;border:1px solid #e2e8f0;text-align:left;">Failure Details</th>
        </tr>
      </thead>
      <tbody>{''.join(rows)}</tbody>
    </table>

    <h3 style="font-size:15px;margin:20px 0 8px;border-bottom:1px solid #cbd5e1;padding-bottom:4px;">Commands, Outputs, Notifications &amp; GET Checks</h3>
    {''.join(details)}

    <p style="margin:22px 0 8px;font-size:13px;color:#475569;">
      I've attached <code>report.html</code> and <code>log.html</code> directly if you want to open them offline.
    </p>
    <p style="margin:12px 0 0;font-size:13px;">
      Regards,<br/>
      <strong>{WATERMARK_TEXT}</strong><br/>
      <span style="color:#94a3b8;font-size:11px;">Network Automation Framework · © {WATERMARK_TEXT}</span>
    </p>
  </div>
</body>
</html>
"""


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
    duration_s = round(result.suite.elapsedtime / 1000.0, 2)
    run_date = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")

    repo = os.getenv("GITHUB_REPOSITORY", "supriyo-rudra/network_automation_framework")
    owner, repo_name = repo.split("/", 1) if "/" in repo else ("supriyo-rudra", repo)
    branch = os.getenv("GITHUB_REF_NAME", "main")
    event_name = os.getenv("GITHUB_EVENT_NAME", "local")
    run_id = os.getenv("GITHUB_RUN_ID", "")
    run_url = os.getenv("GITHUB_RUN_URL") or (
        f"https://github.com/{repo}/actions/runs/{run_id}" if run_id else f"https://github.com/{repo}/actions"
    )
    pages_base = os.getenv("PAGES_BASE_URL", f"https://{owner}.github.io/{repo_name}").rstrip("/")
    ctx = dict(
        stats=stats,
        tests=tests,
        duration_s=duration_s,
        branch=branch,
        event_name=event_name,
        mode=os.getenv("NAF_DEVICE_MODE", "mock"),
        run_date=run_date,
        report_url=f"{pages_base}/report.html",
        log_url=f"{pages_base}/log.html",
        docs_url=f"{pages_base}/docs/",
        run_url=run_url,
    )

    email_out.parent.mkdir(parents=True, exist_ok=True)
    email_out.write_text(_render_html(**ctx, with_watermark=False), encoding="utf-8")

    pages_index = output_xml.parent / "index.html"
    pages_index.write_text(_render_html(**ctx, with_watermark=True), encoding="utf-8")

    # Apply subtle watermark directly inside Robot's report.html and log.html
    _inject_watermark(output_xml.parent / "report.html")
    _inject_watermark(output_xml.parent / "log.html")

    # Concise GitHub Actions step summary
    md_lines = [
        f"## Network Automation Run — **{overall_status}** ({stats.passed}/{stats.total} passed, {duration_s}s)",
        "",
        f"Branch: `{branch}` · Mode: `{ctx['mode']}` · Trigger: `{event_name}` · Author: **{WATERMARK_TEXT}**",
        f"[Report (`report.html`)]({ctx['report_url']}) · [Log (`log.html`)]({ctx['log_url']}) · [Docs]({ctx['docs_url']})",
        "",
        "| # | Test Case | Result | Time | Failure Location |",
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
