# Network Automation & NETCONF/YANG Validation Framework (Robot Framework)

A modular **Robot Framework** test automation framework validating telecom network devices using **NETCONF (RFC 6241)**, **YANG 1.1**, **CLI**, **YAML**, and **Jinja2**.

Runs **100% offline by default** with a shared in-memory device datastore (both CLI and NETCONF stay synchronized), and switches to live **Cisco DevNet Always-On Sandboxes** via `ncclient` + `netmiko` when configured.

## 📚 Documentation Hub (Confluence-Style Pages)

Browse the full hosted documentation on GitHub Pages — every functionality has its own clickable page detailing **what is validated**, **expected outputs**, and **exact allowed/rejected ranges**:

- **[Overview & Test Matrix](https://supriyo-rudra.github.io/network_automation_framework/docs/)** (`docs/index.html`) — architecture diagram, 4 suites, 28 tests
- **[YANG Schema & Ranges](https://supriyo-rudra.github.io/network_automation_framework/docs/yang-validation.html)** (`docs/yang-validation.html`) — `pyang --strict`, `name` (1–64), `description` (0–255), `mtu` (**68–9216**), `vlan-id` (**1–4094**), IPv4 CIDR
- **[NETCONF Operations (CRUD+)](https://supriyo-rudra.github.io/network_automation_framework/docs/netconf-operations.html)** (`docs/netconf-operations.html`) — `create`, `merge`, `replace`, `delete`, `remove`, RFC 6470 notifications, rollback & post-edit `<get-config>`
- **[CLI & Hardware Inventory](https://supriyo-rudra.github.io/network_automation_framework/docs/cli-and-inventory.html)** (`docs/cli-and-inventory.html`) — `show version`, `show inventory` (Chassis, Supervisor, Line Card, PSU, SFP), VLANs, OSPF/BGP neighbors, CLI ↔ NETCONF sync
- **[Compliance Policy & Ranges](https://supriyo-rudra.github.io/network_automation_framework/docs/compliance-and-ranges.html)** (`docs/compliance-and-ranges.html`) — `allowed_mtu_range` (**1500–9216**), `uplink_min_mtu` (**9000**), forbidden VLAN `1`, CSV/Excel exports
- **[CI/CD, Nightly & Email Reports](https://supriyo-rudra.github.io/network_automation_framework/docs/cicd-and-reports.html)** (`docs/cicd-and-reports.html`) — daily **12:00 AM IST** schedule, PR triggers, GitHub Pages deploy, DevNet sandboxes, and email setup

## 📊 Live Deployed Reports

- **[Reports Hub](https://supriyo-rudra.github.io/network_automation_framework/)**
- **[Detailed Robot Report (`report.html`)](https://supriyo-rudra.github.io/network_automation_framework/report.html)**
- **[Execution Logs (`log.html`)](https://supriyo-rudra.github.io/network_automation_framework/log.html)**

## Test Suites (28 Automated Tests)

| Suite File | Tests | Scope |
|---|---|---|
| `robot/tests/01_yang_validation.robot` | 5 | YANG 1.1 `pyang --strict`, Jinja2 XML rendering, negative MTU/VLAN/IPv4 checks |
| `robot/tests/02_netconf_operations.robot` | 13 | Capabilities, baseline drift, `create`, `merge`, `replace`, `delete`, `remove`, `data-exists`, `data-missing`, discard, rollback |
| `robot/tests/03_cli_and_cross_protocol.robot` | 8 | `show version`, `show inventory` (cards/SFPs), interfaces, VLANs, OSPF, BGP, CLI ↔ NETCONF consistency |
| `robot/tests/04_compliance_and_reports.robot` | 2 | Policy compliance evaluation & CSV/Excel report export |

Every edit logs color-coded **`COMMAND:`**, **`OUTPUT:`**, **`NOTIFICATION:`** (RFC 6470 `<netconf-config-change>`), and **`GET RETRIEVAL:`** (`<get-config>`) blocks in both `log.html` and the emailed HTML report.

## Quick Start (Local)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

pyang --strict yang/telecom-interfaces.yang
robot --outputdir reports/robot robot/tests
python3 scripts/generate_email_report.py
```

Open `reports/robot/report.html`, `reports/robot/log.html`, or `docs/index.html` in your browser.

### Run with Docker
```bash
docker build -t network-automation-framework .
docker run --rm -v "$(pwd)/reports:/app/reports" network-automation-framework
```

## Connecting a Real-Time Cisco DevNet Sandbox

Sandbox endpoints are pre-populated in `config/devices.yaml` (`devnetsandboxiosxec8k.cisco.com`, `sbx-nxos-mgmt.cisco.com`). Because Cisco rotates per-session credentials, override them via environment variables or GitHub Secrets:

```bash
export NAF_DEVICE_MODE=live
export NAF_DEVICE_HOST=devnetsandboxiosxec8k.cisco.com
export NAF_DEVICE_USERNAME=<your-sandbox-username>
export NAF_DEVICE_PASSWORD=<your-sandbox-password>
export NAF_NETCONF_PORT=830
```

## Automated Daily Runs & Email Notifications

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs automatically on:
- **Daily nightly run:** `cron: "30 18 * * *"` (**12:00 AM IST / 18:30 UTC every day**)
- **Every Pull Request** targeting `main`
- **Every push** to `main`
- **Manual dispatch** via Actions → Network Automation Robot CI → Run workflow

Every run sends a clean, human-readable HTML summary email (no zip file) with plain `report.html` and `log.html` attachments, links to the live report & docs hub, full command/output/notification traces, and exact failing script `file:line`.

---

<sub>© 2026 **Supriyo Rudra** — Network Automation & NETCONF/YANG Validation Framework</sub>
