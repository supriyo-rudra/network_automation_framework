"""Custom Robot Framework keyword library wrapping the naf package.

Every keyword logs the exact command / RPC executed and its output via
robot.api.logger so that both log.html and the HTML email report show
complete execution traces and exact failing script lines.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from robot.api import logger

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from naf.compliance import evaluate_compliance, export_compliance_report  # noqa: E402
from naf.config_loader import (  # noqa: E402
    PROJECT_ROOT,
    load_compliance_rules,
    load_desired_state,
    load_device_config,
)
from naf.diff_engine import compute_interface_drift  # noqa: E402
from naf.mock_netconf import MockNetconfError  # noqa: E402
from naf.netconf_client import NetconfClient  # noqa: E402
from naf.template_renderer import render_interfaces_netconf  # noqa: E402
from naf.yang_validator import validate_interfaces_xml, validate_yang_file  # noqa: E402


class NetworkKeywords:
    """Reusable Robot Framework keywords for NETCONF/YANG validation."""

    ROBOT_LIBRARY_SCOPE = "SUITE"

    def __init__(self) -> None:
        self._client: NetconfClient | None = None
        self._device_cfg: dict[str, Any] = {}
        self._desired: list[dict[str, Any]] = []
        self._xml_payload: str = ""
        self._findings: list[Any] = []

    def validate_yang_model(self, relative_path: str = "yang/telecom-interfaces.yang") -> None:
        yang_file = PROJECT_ROOT / relative_path
        cmd = f"pyang --strict {relative_path}"
        logger.info(f"COMMAND: {cmd}")
        result = validate_yang_file(yang_file)
        if result.valid:
            logger.info("OUTPUT: YANG validation passed (0 errors, 0 warnings).")
            return
        output = "\n".join(result.errors)
        logger.error(f"OUTPUT: YANG validation failed:\n{output}")
        raise AssertionError(f"Command '{cmd}' failed:\n{output}")

    def open_netconf_session(self) -> str:
        self._device_cfg = load_device_config()
        mode = str(self._device_cfg.get("mode", "mock")).lower()
        host = self._device_cfg.get("host") or "in-memory-mock"
        port = self._device_cfg.get("netconf_port", 830)
        logger.info(f"COMMAND: netconf.connect(mode={mode}, host={host}, port={port})")
        self._client = NetconfClient(device_config=self._device_cfg)
        self._client.connect()
        logger.info(f"OUTPUT: Connected successfully in '{mode}' mode to {host}:{port}.")
        return mode

    def verify_netconf_capabilities(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        logger.info("COMMAND: <hello> / fetch server_capabilities")
        caps = self._client.get_capabilities()
        logger.info(f"OUTPUT ({len(caps)} capabilities):\n" + "\n".join(caps))
        if not caps:
            raise AssertionError("No NETCONF capabilities returned by device.")

    def load_and_render_desired_state(self, relative_path: str = "data/desired_interfaces.yaml") -> str:
        logger.info(f"COMMAND: render_interfaces_netconf(source={relative_path})")
        self._desired = load_desired_state(PROJECT_ROOT / relative_path)["interfaces"]
        self._xml_payload = render_interfaces_netconf(self._desired)
        logger.info(f"OUTPUT (rendered NETCONF XML):\n{self._xml_payload}")
        return self._xml_payload

    def validate_rendered_xml(self) -> None:
        logger.info("COMMAND: validate_interfaces_xml(payload)")
        result = validate_interfaces_xml(self._xml_payload)
        if result.valid:
            logger.info("OUTPUT: XML payload matches telecom-interfaces YANG constraints.")
            return
        output = "\n".join(result.errors)
        logger.error(f"OUTPUT: XML validation failed:\n{output}")
        raise AssertionError(f"XML validation failed:\n{output}")

    def push_and_commit_config(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        logger.info(
            "COMMAND: <edit-config target='candidate'> + <validate> + <commit>\n"
            f"PAYLOAD:\n{self._xml_payload}"
        )
        self._client.apply_config(self._xml_payload, commit=True)
        running_xml = self._client.get_config_xml(source="running")
        logger.info(f"OUTPUT (committed running datastore):\n{running_xml}")

    def verify_zero_config_drift(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        logger.info("COMMAND: <get-config source='running'> -> compute_interface_drift()")
        running = self._client.get_running_interfaces()
        drift = compute_interface_drift(self._desired, running)
        logger.info(
            "OUTPUT: "
            f"has_drift={drift.has_drift}, missing={drift.missing}, "
            f"unexpected={drift.unexpected}, modified={drift.modified}"
        )
        if drift.has_drift:
            raise AssertionError(
                f"Config drift detected: missing={drift.missing}, "
                f"unexpected={drift.unexpected}, modified={drift.modified}"
            )

    def verify_discard_uncommitted_changes(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        if self._client.mode != "mock":
            logger.info("OUTPUT: Skipping destructive discard-changes test on live sandbox.")
            return
        test_xml = render_interfaces_netconf(
            [{"name": "GigabitEthernet0/0/1", "mtu": 1500, "operation": "merge"}]
        )
        logger.info(f"COMMAND: <edit-config target='candidate' commit=False> + <discard-changes>\n{test_xml}")
        self._client.apply_config(test_xml, commit=False)
        self._client.discard_changes()
        drift = compute_interface_drift(self._desired, self._client.get_running_interfaces())
        logger.info(f"OUTPUT: After discard-changes, has_drift={drift.has_drift}")
        if drift.has_drift:
            raise AssertionError(f"Uncommitted change leaked into running config: {drift.modified}")

    def verify_config_rollback(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        if self._client.mode != "mock":
            logger.info("OUTPUT: Skipping destructive rollback test on live sandbox.")
            return
        change_xml = render_interfaces_netconf(
            [{"name": "GigabitEthernet0/0/1", "mtu": 1600, "operation": "merge"}]
        )
        logger.info(f"COMMAND: <edit-config mtu=1600> + <commit> + <rollback>\n{change_xml}")
        self._client.apply_config(change_xml, commit=True)
        drift_before = compute_interface_drift(self._desired, self._client.get_running_interfaces())
        logger.info(f"OUTPUT (before rollback): modified={drift_before.modified}")
        if not drift_before.has_drift:
            raise AssertionError("Expected temporary MTU change to introduce drift before rollback.")
        self._client.rollback()
        drift_after = compute_interface_drift(self._desired, self._client.get_running_interfaces())
        logger.info(f"OUTPUT (after rollback): has_drift={drift_after.has_drift}")
        if drift_after.has_drift:
            raise AssertionError(f"Rollback did not restore running state: {drift_after.modified}")

    def verify_invalid_payload_is_rejected(self) -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        if self._client.mode != "mock":
            logger.info("OUTPUT: Skipping negative edit-config test on live sandbox.")
            return
        bad_xml = render_interfaces_netconf([{"name": "GigabitEthernet0/0/1", "mtu": 42}])
        logger.info(f"COMMAND: <edit-config invalid mtu=42>\n{bad_xml}")
        try:
            self._client.apply_config(bad_xml, commit=True)
        except MockNetconfError as exc:
            logger.info(f"OUTPUT (expected rejection): {exc}")
            return
        raise AssertionError("Invalid NETCONF payload (mtu=42) was unexpectedly accepted.")

    def verify_invalid_xml_constraints(self, mtu: str, vlan_id: str, ipv4_address: str) -> None:
        iface = {
            "name": "GigabitEthernet0/0/1",
            "description": "NEGATIVE-TEST",
            "enabled": True,
            "mtu": int(mtu),
            "vlan_id": int(vlan_id),
            "ipv4_address": ipv4_address,
        }
        xml_payload = render_interfaces_netconf([iface])
        logger.info(f"COMMAND: validate_interfaces_xml(mtu={mtu}, vlan_id={vlan_id}, ipv4={ipv4_address})")
        result = validate_interfaces_xml(xml_payload)
        logger.info(f"OUTPUT: valid={result.valid}, errors={result.errors}")
        if result.valid:
            raise AssertionError(f"Expected invalid interface values to fail validation: {iface}")

    def run_compliance_checks(self, relative_rules_path: str = "data/compliance_rules.yaml") -> None:
        assert self._client is not None, "Call 'Open Netconf Session' first."
        logger.info(f"COMMAND: evaluate_compliance(rules={relative_rules_path})")
        rules = load_compliance_rules(PROJECT_ROOT / relative_rules_path)
        self._findings = evaluate_compliance(self._client.get_running_interfaces(), rules)
        lines = [f"[{f.status}] {f.interface} :: {f.rule} -> {f.detail}" for f in self._findings]
        logger.info("OUTPUT:\n" + "\n".join(lines))
        failures = [f for f in self._findings if f.status == "FAIL"]
        if failures:
            raise AssertionError(f"Compliance failures detected:\n" + "\n".join(lines))

    def save_compliance_report(self, relative_output: str = "reports/compliance_robot.csv") -> str:
        logger.info(f"COMMAND: export_compliance_report(output={relative_output})")
        out = export_compliance_report(self._findings, PROJECT_ROOT / relative_output)
        logger.info(f"OUTPUT: Saved compliance report to {out}")
        return str(out)

    def close_netconf_session(self) -> None:
        if self._client is not None:
            logger.info("COMMAND: <close-session>")
            self._client.close()
            self._client = None
            logger.info("OUTPUT: NETCONF session closed cleanly.")
