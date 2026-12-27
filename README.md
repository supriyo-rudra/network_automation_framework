# Network Automation & NETCONF/YANG Validation Framework

A modular Python test automation framework for validating telecom network device configurations using **NETCONF**, **YANG 1.1**, **YAML**, **Jinja2**, **Pytest**, and **Robot Framework**.

It runs **100% offline out of the box** using an in-memory mock NETCONF datastore (candidate/running datastores, `edit-config`, `validate`, `commit`, `discard-changes`, and `rollback`), and switches to real devices via `ncclient` when configured with environment variables.

## Architecture

```mermaid
flowchart LR
    YAML["YAML Desired State & Rules"] --> J2["Jinja2 Template Renderer"]
    J2 --> XML["NETCONF XML Payload"]
    YANG["telecom-interfaces.yang"] --> VAL["pyang & XML Validator"]
    XML --> VAL
    VAL --> NC["Unified NetconfClient"]
    NC --> MOCK["Mock NETCONF Datastore (CI / Offline)"]
    NC --> LIVE["Live Device via ncclient (SSH/830)"]
    MOCK --> DIFF["Drift Detection & Compliance Engine"]
    LIVE --> DIFF
    DIFF --> RPT["Pytest HTML, Robot & CSV/XLSX Reports"]
```

## Key Features

- **YANG 1.1 Schema Validation (`pyang --strict`)**: Validates module syntax, data types, IPv4 CIDR patterns, MTU (`68..9216`), and VLAN (`1..4094`) constraints.
- **Template-Driven NETCONF Payloads (`Jinja2`)**: Generates `<config>` XML payloads for `merge`, `replace`, and `delete` operations with strict undefined-variable checks.
- **Mock + Live NETCONF Client (`ncclient`)**: Full `candidate` / `running` datastore simulation for CI without physical hardware; override with `NAF_DEVICE_MODE=live` and credentials via environment variables.
- **Configuration Drift Detection**: Compares desired YAML state against running device state to flag missing, unexpected, or modified interface attributes.
- **Compliance Checks & Audit Reports (`pandas` / `openpyxl`)**: Enforces policy rules (descriptions, MTU ranges, uplink state/MTU, reserved VLANs) and exports findings to CSV and Excel.
- **Dual Test Runners**:
  - **Pytest** suite with markers (`smoke`, `yang`, `netconf`, `compliance`) and self-contained HTML reports.
  - **Robot Framework** E2E suite backed by a reusable custom Python keyword library (`robot/libraries/NetworkKeywords.py`).
- **Docker & GitHub Actions CI**: Automated `pyang`, `pytest`, and `robot` execution with uploaded report artifacts on every push and PR.

## Project Structure

```text
network_automation_framework/
├── .github/workflows/ci.yml        # CI pipeline (pyang + pytest + robot + artifacts)
├── config/
│   ├── devices.yaml                # Device inventory defaults (mock mode by default)
│   ├── logging.yaml                # Logging configuration
│   └── settings.yaml               # Framework settings
├── data/
│   ├── compliance_rules.yaml       # Policy compliance rules
│   └── desired_interfaces.yaml     # Sample desired interface state
├── robot/
│   ├── libraries/NetworkKeywords.py
│   └── tests/network_validation.robot
├── src/naf/
│   ├── compliance.py               # Compliance evaluator & CSV/XLSX exporter
│   ├── config_loader.py            # YAML loader with env-var overrides
│   ├── diff_engine.py              # Desired vs running drift detector
│   ├── logger.py                   # Structured file + console logger
│   ├── mock_netconf.py             # Offline NETCONF datastore simulator
│   ├── netconf_client.py           # Unified mock / live ncclient wrapper
│   ├── template_renderer.py        # Jinja2 -> NETCONF XML renderer
│   └── yang_validator.py           # pyang + lxml payload validator
├── templates/
│   └── interfaces_netconf.xml.j2
├── tests/
│   ├── conftest.py
│   ├── test_compliance.py
│   ├── test_config_rendering.py
│   ├── test_environment.py
│   ├── test_netconf_operations.py
│   └── test_yang_validation.py
├── yang/
│   └── telecom-interfaces.yang
├── Dockerfile
├── pytest.ini
└── requirements.txt
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 1. Validate YANG Model
```bash
pyang --strict yang/telecom-interfaces.yang
```

### 2. Run Pytest Suite (with HTML Report)
```bash
pytest --html=reports/pytest_report.html --self-contained-html
```

Run specific markers:
```bash
pytest -m yang
pytest -m netconf
pytest -m compliance
```

### 3. Run Robot Framework Suite
```bash
robot --outputdir reports/robot robot/tests
```

### 4. Run with Docker
```bash
docker build -t network-automation-framework .
docker run --rm -v "$(pwd)/reports:/app/reports" network-automation-framework
```

## Switching to a Live NETCONF Device

Set environment variables (never commit credentials to Git):

```bash
export NAF_DEVICE_MODE=live
export NAF_DEVICE_HOST=192.0.2.10
export NAF_DEVICE_USERNAME=admin
export NAF_DEVICE_PASSWORD=your_password
export NAF_NETCONF_PORT=830
```

## CI/CD, Nightly Pipeline & Reports

The GitHub Actions workflow (`.github/workflows/ci.yml`) runs automatically on:
- Every push and pull request to `main` / `master`
- **Nightly schedule:** `30 18 * * *` (**12:00 AM IST / 18:30 UTC daily**)
- Manual trigger via **Actions → Network Automation CI → Run workflow**

### Viewing Reports
1. Open the **Actions** tab on GitHub and click any workflow run.
2. Check the **Summary** table directly on the run page for quick pass/fail results.
3. Scroll to **Artifacts** and download **`network-automation-reports`** (kept for 30 days). Unzip it to open:
   - `pytest_report.html` — self-contained Pytest HTML report
   - `robot/report.html` & `robot/log.html` — Robot Framework report and detailed execution log
   - `compliance_robot.csv` — policy compliance audit table
   - `pytest_junit.xml` — JUnit XML results

### Email Notifications After Each Run
To receive an HTML summary email with attached reports (`pytest_report.html`, `robot/report.html`, `compliance_robot.csv`) after every CI run:

1. Enable 2-Step Verification on your Gmail account and generate an **App Password**.
2. In GitHub, go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `SMTP_USERNAME` — your Gmail address (e.g. `you@gmail.com`)
   - `SMTP_PASSWORD` — the 16-character Gmail App Password
   - `NOTIFY_EMAIL` *(optional)* — recipient email address (defaults to `SMTP_USERNAME` if omitted)

If these secrets are not set yet, the email step skips cleanly with a notice so CI stays green.

