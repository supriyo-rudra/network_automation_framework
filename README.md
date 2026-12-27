# Network Automation & NETCONF/YANG Validation Framework (Robot Framework)

A modular **Robot Framework** test automation framework for validating telecom network device configurations using **NETCONF**, **YANG 1.1**, **YAML**, and **Jinja2**.

It runs **offline by default** using an in-memory mock NETCONF datastore (`candidate`/`running`, `edit-config`, `validate`, `commit`, `discard-changes`, and `rollback`), and connects to a **live Cisco DevNet Always-On Sandbox** (or any real NETCONF router/switch) via `ncclient` when configured with environment variables / GitHub Secrets.

## Architecture

```mermaid
flowchart LR
    YAML["YAML Desired State & Rules"] --> J2["Jinja2 Template Renderer"]
    J2 --> XML["NETCONF XML Payload"]
    YANG["telecom-interfaces.yang"] --> VAL["pyang & XML Validator"]
    XML --> VAL
    VAL --> RF["Robot Framework Suite"]
    RF --> NC["Unified NetconfClient"]
    NC --> MOCK["Mock NETCONF Datastore (CI / Offline)"]
    NC --> LIVE["Live Sandbox / Device (ncclient)"]
    RF --> PARSER["generate_email_report.py (output.xml)"]
    PARSER --> PAGES["GitHub Pages (report.html / log.html)"]
    PARSER --> MAIL["Detailed HTML Email (Commands + Line Numbers)"]
```

## Test Suite (`robot/tests/network_validation.robot`)

- `Validate Telecom YANG Schema` (`pyang --strict`)
- `Verify NETCONF Server Capabilities` (`<hello>` capabilities)
- `Render And Validate Desired NETCONF XML Payload`
- `Push Desired Config And Verify Zero Drift`
- `Verify Discard Uncommitted Changes`
- `Verify Config Rollback Restores Previous State`
- `Verify Invalid NETCONF Payload Is Rejected`
- `Verify Negative YANG Constraints Reject Bad MTU VLAN And IP`
- `Verify Interface Policy Compliance And Export Reports` (CSV & Excel)

Every keyword logs the exact **`COMMAND:`** executed and its **`OUTPUT:`** into both `log.html` and the emailed HTML report. On failure, the exact **`.robot` file path, line number, keyword, and error message** are highlighted automatically.

## Quick Start (Local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

pyang --strict yang/telecom-interfaces.yang
robot --outputdir reports/robot robot/tests
python3 scripts/generate_email_report.py
```

Open:
- `reports/robot/report.html` — Robot Framework detailed report
- `reports/robot/log.html` — full execution log with every command and output
- `reports/email_body.html` — preview of the HTML email sent by CI

### Run with Docker
```bash
docker build -t network-automation-framework .
docker run --rm -v "$(pwd)/reports:/app/reports" network-automation-framework
```

## Connecting a Real-Time Cisco DevNet Sandbox

Cisco DevNet provides free **Always-On Sandboxes** (no VPN required) at [developer.cisco.com/sandbox](https://developer.cisco.com/sandbox):
- **Catalyst 8000v Always On (IOS XE):** `devnetsandboxiosxec8k.cisco.com` (NETCONF port `830`, SSH port `22`)
- **NX-OS Always On (Nexus 9000v):** `sbx-nxos-mgmt.cisco.com` (NETCONF port `830`, SSH port `22`)

> **Note:** Cisco generates **unique per-session credentials** when you launch an Always-On sandbox in the portal. They expire after your chosen reservation window, so CI defaults to `mock` mode unless you provide active credentials via GitHub Secrets:

```bash
export NAF_DEVICE_MODE=live
export NAF_DEVICE_HOST=devnetsandboxiosxec8k.cisco.com
export NAF_DEVICE_USERNAME=<your-sandbox-username>
export NAF_DEVICE_PASSWORD=<your-sandbox-password>
export NAF_NETCONF_PORT=830
```

## Nightly Pipeline (12:00 AM IST), Hosted Reports & HTML Email

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs on:
- Every push/PR to `main`
- **Nightly schedule:** `30 18 * * *` (**12:00 AM IST / 18:30 UTC daily**)
- Manual trigger via **Actions → Network Automation Robot CI → Run workflow**

### Live Report Links (GitHub Pages)
On each run on `main`, the workflow pushes `reports/robot/` to the `gh-pages` branch so the email links open directly in any browser:
- `https://<username>.github.io/network_automation_framework/report.html`
- `https://<username>.github.io/network_automation_framework/log.html`

*(Enable once in GitHub: **Settings → Pages → Build and deployment → Deploy from a branch → `gh-pages` / `(root)`**.)*

### Email Notifications (No Zip File)
Add these secrets in **Settings → Secrets and variables → Actions**:
- `SMTP_USERNAME` — your Gmail address
- `SMTP_PASSWORD` — your 16-character Gmail App Password
- `NOTIFY_EMAIL` *(optional)* — recipient address (defaults to `SMTP_USERNAME`)

Every run emails a **detailed HTML summary** directly in the message body (test table, executed commands & outputs, failing script line numbers, and clickable links to `report.html` & `log.html`) plus plain **`report.html` and `log.html` attachments** (not zipped).
