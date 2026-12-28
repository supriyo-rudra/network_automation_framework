"""Parse Robot Framework output.xml into a simple, human-readable HTML email report.

Author: Supriyo Rudra

Outputs:
- reports/email_body.html         (clean email body, natural wording, under Gmail 102 KB clip limit)
- reports/email_subject.txt       (one-line email subject matching actual pass/fail counts)
- reports/robot/index.html        (GitHub Pages landing page with subtle watermark)
- reports/github_step_summary.md  (concise markdown summary for GitHub Actions)

Also adds a subtle 'Supriyo Rudra' diagonal watermark into Robot's report.html & log.html.
"""

from __future__ import annotations

import html
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from robot.api import ExecutionResult

WATERMARK_TEXT = "Supriyo Rudra"
IST = timezone(timedelta(hours=5, minutes=30))
TRACE_PREFIXES = ("COMMAND:", "OUTPUT:", "PAYLOAD:", "NOTIFICATION:", "GET RETRIEVAL:")
WATERMARK_STYLE = (
    '<style id="sr-watermark">'
    'body::before{content:"";position:fixed;inset:0;pointer-events:none;z-index:9999;'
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
    """Walk Robot Framework 7 body items once (avoids duplicating messages via .messages)."""
    logs: list[dict[str, str]] = []
    failure_loc: dict[str, Any] | None = None

    for item in items or []:
        if hasattr(item, "message") and hasattr(item, "level") and not hasattr(item, "body"):
            if entry := _extract_log_entry(parent_kw, item.level, item.message):
                logs.append(entry)
            continue

        kw_name = getattr(item, "name", parent_kw or "step")
        body = getattr(item, "body", None)
        if body is not None:
            child_logs, child_fail = _collect_keyword_trace(body, parent_kw=kw_name)
            logs.extend(child_logs)
            if child_fail and not failure_loc:
                failure_loc = child_fail
        else:
            for msg in getattr(item, "messages", []):
                if entry := _extract_log_entry(kw_name, msg.level, msg.message):
                    logs.append(entry)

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


def _format_run_time() -> str:
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    return f"{now_ist.strftime('%d %b %Y, %I:%M %p IST')} ({now_utc.strftime('%H:%M UTC')})"


def _common_context() -> dict[str, str]:
    repo = os.getenv("GITHUB_REPOSITORY", "supriyo-rudra/network_automation_framework")
    owner, repo_name = repo.split("/", 1) if "/" in repo else ("supriyo-rudra", repo)
    run_id = os.getenv("GITHUB_RUN_ID", "")
    run_url = os.getenv("GITHUB_RUN_URL") or (
        f"https://github.com/{repo}/actions/runs/{run_id}" if run_id else f"https://github.com/{repo}/actions"
    )
    pages_base = os.getenv("PAGES_BASE_URL", f"https://{owner}.github.io/{repo_name}").rstrip("/")
    return {
        "branch": os.getenv("GITHUB_REF_NAME", "main"),
        "event_name": os.getenv("GITHUB_EVENT_NAME", "local"),
        "mode": os.getenv("NAF_DEVICE_MODE", "mock"),
        "run_date": _format_run_time(),
        "report_url": f"{pages_base}/report.html",
        "log_url": f"{pages_base}/log.html",
        "docs_url": f"{pages_base}/docs/",
        "run_url": run_url,
        "prefix": os.getenv("MAIL_SUBJECT_PREFIX", "").strip() or "Network Automation Run",
    }


def _render_missing_output_html(ctx: dict[str, str], reason: str, with_watermark: bool = False) -> str:
    head_extra = WATERMARK_STYLE if with_watermark else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Network Automation Run Failed — {WATERMARK_TEXT}</title>{head_extra}</head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;color:#1e293b;font-size:14px;line-height:1.5;margin:0;padding:24px;background:#fff;">
  <div style="max-width:760px;margin:0 auto;">
    <p>Hi Supriyo,</p>
    <p>
      The latest {_trigger_label(ctx['event_name'])} on <strong>{html.escape(ctx['branch'])}</strong>
      ({html.escape(ctx['mode'])} mode, {html.escape(ctx['run_date'])}) stopped before Robot Framework finished.
    </p>
    <p style="padding:10px 12px;border-left:3px solid #b91c1c;background:#fef2f2;color:#991b1b;font-family:Consolas,Menlo,monospace;font-size:12px;white-space:pre-wrap;">{html.escape(reason)}</p>
    <p style="font-size:13px;">
      <strong>Links:</strong>
      <a href="{ctx['run_url']}" style="color:#0052cc;">View GitHub Actions Logs</a> &nbsp;|&nbsp;
      <a href="{ctx['docs_url']}" style="color:#0052cc;">Documentation</a>
    </p>
    <p style="margin-top:20px;font-size:13px;">Regards,<br/><strong>{WATERMARK_TEXT}</strong><br/><span style="color:#94a3b8;font-size:11px;">Network Automation Framework · © {WATERMARK_TEXT}</span></p>
  </div>
</body>
</html>
"""


def _render_html(
    *,
    stats: Any,
    tests: list[dict[str, Any]],
    duration_s: float,
    ctx: dict[str, str],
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
                f"<span style='color:#b91c1c'>{html.escape(t['message'][:400])}</span>"
            )
        rows.append(
            f"<tr>"
            f"<td class='c'>{idx}</td>"
            f"<td class='c'>{html.escape(t['name'])}</td>"
            f"<td class='c' style='color:{status_color};font-weight:600'>{t['status']}</td>"
            f"<td class='c' style='text-align:right;color:#475569'>{t['elapsed_s']}s</td>"
            f"<td class='c' style='font-size:12px'>{note}</td>"
            f"</tr>"
        )

        if t["logs"]:
            blocks = []
            for entry in t["logs"]:
                cls = "l err" if entry["level"] in {"FAIL", "ERROR"} else "l"
                blocks.append(f"<div class='{cls}'>{html.escape(entry['message'][:1400])}</div>")
            details.append(
                f"<div style='margin:12px 0'>"
                f"<div style='font-size:13px;font-weight:600;margin-bottom:3px'>"
                f"{idx}. {html.escape(t['name'])} "
                f"<span style='color:{status_color};font-weight:normal'>({t['status']}, {t['elapsed_s']}s)</span>"
                f"</div>{''.join(blocks)}</div>"
            )

    summary_line = (
        f"All {stats.total} tests passed in {duration_s}s."
        if stats.failed == 0
        else f"{stats.failed} of {stats.total} tests failed ({stats.passed} passed) in {duration_s}s."
    )
    head_extra = WATERMARK_STYLE if with_watermark else ""
    compact_css = (
        "<style>"
        "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;color:#1e293b;font-size:14px;line-height:1.5;margin:0;padding:24px;background:#fff}"
        "table.t{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:20px}"
        "table.t th{padding:6px 8px;border:1px solid #e2e8f0;background:#f1f5f9;text-align:left}"
        "td.c{padding:6px 8px;border:1px solid #e2e8f0}"
        "div.l{margin:3px 0;padding:5px 8px;border-left:2px solid #cbd5e1;background:#f8fafc;font-family:Consolas,Menlo,monospace;font-size:11.5px;white-space:pre-wrap;word-break:break-word;color:#1e293b}"
        "div.err{border-left-color:#b91c1c;background:#fef2f2;color:#991b1b}"
        "h3{font-size:15px;margin:18px 0 8px;border-bottom:1px solid #cbd5e1;padding-bottom:4px}"
        "</style>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>Network Automation Run Report — {WATERMARK_TEXT}</title>{compact_css}{head_extra}</head>
<body>
  <div style="max-width:860px;margin:0 auto">
    <p style="margin:0 0 12px">Hi Supriyo,</p>
    <p style="margin:0 0 14px">
      Here are the results from the latest {_trigger_label(ctx['event_name'])} on <strong>{html.escape(ctx['branch'])}</strong>
      ({html.escape(ctx['mode'])} mode, {html.escape(ctx['run_date'])}).<br/>
      <strong>{summary_line}</strong>
    </p>
    <p style="margin:0 0 18px;font-size:13px">
      <strong>Quick links:</strong>
      <a href="{ctx['report_url']}" style="color:#0052cc">Report (report.html)</a> &nbsp;|&nbsp;
      <a href="{ctx['log_url']}" style="color:#0052cc">Execution Log (log.html)</a> &nbsp;|&nbsp;
      <a href="{ctx['docs_url']}" style="color:#0052cc">Documentation</a> &nbsp;|&nbsp;
      <a href="{ctx['run_url']}" style="color:#0052cc">GitHub Actions Run</a>
    </p>
    <h3>Test Results ({stats.passed}/{stats.total} passed)</h3>
    <table class="t">
      <thead><tr><th>#</th><th>Test Case</th><th>Result</th><th style="text-align:right">Time</th><th>Failure Details</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
    <h3>Commands, Outputs, Notifications &amp; GET Checks</h3>
    {''.join(details)}
    <p style="margin:22px 0 8px;font-size:13px;color:#475569">
      I've attached <code>report.html</code> and <code>log.html</code> directly if you want to open them offline.
    </p>
    <p style="margin:12px 0 0;font-size:13px">
      Regards,<br/><strong>{WATERMARK_TEXT}</strong><br/>
      <span style="color:#94a3b8;font-size:11px">Network Automation Framework · © {WATERMARK_TEXT}</span>
    </p>
  </div>
</body>
</html>
"""


def build_email_html(
    output_xml: Path = Path("reports/robot/output.xml"),
    email_out: Path = Path("reports/email_body.html"),
    subject_out: Path = Path("reports/email_subject.txt"),
    summary_md_out: Path = Path("reports/github_step_summary.md"),
) -> None:
    ctx = _common_context()
    email_out.parent.mkdir(parents=True, exist_ok=True)
    output_xml.parent.mkdir(parents=True, exist_ok=True)

    # Edge case: pyang or dependency step failed before Robot produced output.xml
    if not output_xml.exists():
        reason = f"Robot Framework output file was not created ({output_xml}). Check the GitHub Actions run logs (for example, pyang YANG validation or dependency install failed)."
        email_out.write_text(_render_missing_output_html(ctx, reason, with_watermark=False), encoding="utf-8")
        (output_xml.parent / "index.html").write_text(_render_missing_output_html(ctx, reason, with_watermark=True), encoding="utf-8")
        subject_out.write_text(f"{ctx['prefix']} — Failed before tests ({ctx['branch']})", encoding="utf-8")
        summary_md_out.write_text(
            f"## Network Automation Run — **FAILED BEFORE TESTS**\n\n{reason}\n\n[View run logs]({ctx['run_url']})\n",
            encoding="utf-8",
        )
        print(f"Warning: {output_xml} missing; generated fallback failure email report.")
        return

    try:
        result = ExecutionResult(str(output_xml))
    except Exception as exc:
        reason = f"Could not parse {output_xml}: {exc}"
        email_out.write_text(_render_missing_output_html(ctx, reason, with_watermark=False), encoding="utf-8")
        (output_xml.parent / "index.html").write_text(_render_missing_output_html(ctx, reason, with_watermark=True), encoding="utf-8")
        subject_out.write_text(f"{ctx['prefix']} — Parse error ({ctx['branch']})", encoding="utf-8")
        summary_md_out.write_text(f"## Network Automation Run — **PARSE ERROR**\n\n{reason}\n", encoding="utf-8")
        print(f"Warning: failed to parse {output_xml}: {exc}")
        return

    stats = result.statistics.total
    tests = _collect_tests(result.suite)
    overall_status = "PASS" if stats.failed == 0 else "FAIL"
    duration_s = round(result.suite.elapsedtime / 1000.0, 2)

    subject = (
        f"{ctx['prefix']} — {stats.passed}/{stats.total} passed ({ctx['branch']})"
        if stats.failed == 0
        else f"{ctx['prefix']} — {stats.failed} failed ({ctx['branch']})"
    )
    subject_out.write_text(subject, encoding="utf-8")
    email_out.write_text(_render_html(stats=stats, tests=tests, duration_s=duration_s, ctx=ctx, with_watermark=False), encoding="utf-8")

    pages_index = output_xml.parent / "index.html"
    pages_index.write_text(_render_html(stats=stats, tests=tests, duration_s=duration_s, ctx=ctx, with_watermark=True), encoding="utf-8")

    _inject_watermark(output_xml.parent / "report.html")
    _inject_watermark(output_xml.parent / "log.html")

    md_lines = [
        f"## Network Automation Run — **{overall_status}** ({stats.passed}/{stats.total} passed, {duration_s}s)",
        "",
        f"Time: {ctx['run_date']} · Branch: `{ctx['branch']}` · Mode: `{ctx['mode']}` · Trigger: `{ctx['event_name']}` · Author: **{WATERMARK_TEXT}**",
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
    print(f"Generated {email_out} ({email_out.stat().st_size} bytes), {subject_out}, {pages_index}, and {summary_md_out}")


if __name__ == "__main__":
    build_email_html()
