"""Custom Robot Framework keyword library wrapping the naf package."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from naf.compliance import evaluate_compliance, export_compliance_report  # noqa: E402
from naf.config_loader import (  # noqa: E402
    PROJECT_ROOT,
    load_compliance_rules,
    load_desired_state,
)
from naf.diff_engine import compute_interface_drift  # noqa: E402
from naf.netconf_client import NetconfClient  # noqa: E402
from naf.template_renderer import render_interfaces_netconf  # noqa: E402
from naf.yang_validator import validate_interfaces_xml, validate_yang_file  # noqa: E402


class NetworkKeywords:
    """Reusable Robot Framework keywords for NETCONF/YANG validation."""

    ROBOT_LIBRARY_SCOPE = "SUITE"

    def __init__(self) -> None:
        self._client: NetconfClient | None = None
        self._desired: list[dict] = []
        self._xml_payload: str = ""
        self._findings: list = []

    def validate_yang_model(self, relative_path: str = "yang/telecom-interfaces.yang") -> None:
        result = validate_yang_file(PROJECT_ROOT / relative_path)
        if not result.valid:
            raise AssertionError(f"YANG validation failed: {result.errors}")

    def load_and_render_desired_state(self, relative_path: str = "data/desired_interfaces.yaml") -> str:
        self._desired = load_desired_state(PROJECT_ROOT / relative_path)["interfaces"]
        self._xml_payload = render_interfaces_netconf(self._desired)
        return self._xml_payload

    def validate_rendered_xml(self) -> None:
        result = validate_interfaces_xml(self._xml_payload)
        if not result.valid:
            raise AssertionError(f"XML validation failed: {result.errors}")

    def open_mock_netconf_session(self) -> None:
        self._client = NetconfClient(device_config={"mode": "mock"})
        self._client.connect()

    def push_and_commit_config(self) -> None:
        assert self._client is not None, "Call 'Open Mock Netconf Session' first."
        self._client.apply_config(self._xml_payload, commit=True)

    def verify_zero_config_drift(self) -> None:
        assert self._client is not None, "Call 'Open Mock Netconf Session' first."
        drift = compute_interface_drift(self._desired, self._client.get_running_interfaces())
        if drift.has_drift:
            raise AssertionError(
                f"Config drift detected: missing={drift.missing}, unexpected={drift.unexpected}, modified={drift.modified}"
            )

    def run_compliance_checks(self, relative_rules_path: str = "data/compliance_rules.yaml") -> None:
        assert self._client is not None, "Call 'Open Mock Netconf Session' first."
        rules = load_compliance_rules(PROJECT_ROOT / relative_rules_path)
        self._findings = evaluate_compliance(self._client.get_running_interfaces(), rules)
        failures = [f for f in self._findings if f.status == "FAIL"]
        if failures:
            raise AssertionError(f"Compliance failures detected: {failures}")

    def save_compliance_report(self, relative_output: str = "reports/compliance_robot.csv") -> str:
        out = export_compliance_report(self._findings, PROJECT_ROOT / relative_output)
        return str(out)

    def close_netconf_session(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None
