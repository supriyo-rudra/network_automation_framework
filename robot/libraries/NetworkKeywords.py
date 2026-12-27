"""Custom Robot Framework keyword library for NETCONF, YANG, and CLI validation.

Every edit keyword logs:
  - COMMAND:       exact NETCONF XML RPC or CLI command executed
  - OUTPUT:        RPC reply or CLI command output
  - NOTIFICATION:  RFC 6470 <netconf-config-change> event emitted
  - GET RETRIEVAL: follow-up <get-config> / show running-config check & validation
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from robot.api import logger

SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from naf.cli_client import CliClient  # noqa: E402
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
    """Reusable Robot Framework keywords for NETCONF, YANG, CLI, and compliance."""

    ROBOT_LIBRARY_SCOPE = "GLOBAL"

    def __init__(self) -> None:
        self._netconf: NetconfClient | None = None
        self._cli: CliClient | None = None
        self._device_cfg: dict[str, Any] = {}
        self._desired: list[dict[str, Any]] = []
        self._xml_payload: str = ""
        self._findings: list[Any] = []

    # ------------------------------------------------------------------
    # Session management (shared datastore for cross-protocol testing)
    # ------------------------------------------------------------------
    def open_device_sessions(self) -> None:
        if self._netconf is not None and self._cli is not None:
            return
        self._device_cfg = load_device_config()
        mode = str(self._device_cfg.get("mode", "mock")).lower()
        host = self._device_cfg.get("host") or "in-memory-mock"
        nc_port = self._device_cfg.get("netconf_port", 830)
        ssh_port = self._device_cfg.get("ssh_port", 22)

        logger.info(
            f"COMMAND: connect(mode={mode}, host={host}, netconf_port={nc_port}, ssh_port={ssh_port})"
        )
        self._netconf = NetconfClient(device_config=self._device_cfg)
        self._netconf.connect()
        self._cli = CliClient(
            device_config=self._device_cfg,
            shared_mock_store=self._netconf.mock_session,
        )
        self._cli.connect()
        logger.info(
            f"OUTPUT: Connected both NETCONF ({nc_port}) and CLI/SSH ({ssh_port}) in '{mode}' mode."
        )

    def close_device_sessions(self) -> None:
        if self._cli is not None:
            self._cli.close()
            self._cli = None
        if self._netconf is not None:
            self._netconf.close()
            self._netconf = None
        logger.info("COMMAND: <close-session> & CLI disconnect")
        logger.info("OUTPUT: Device sessions closed cleanly.")

    # ------------------------------------------------------------------
    # Helper logging for notifications + follow-up GET validation
    # ------------------------------------------------------------------
    def _log_notifications(self, notifications: list[dict[str, Any]]) -> None:
        if not notifications:
            logger.info("NOTIFICATION: (no notification emitted)")
            return
        for n in notifications:
            logger.info(
                f"NOTIFICATION: event=netconf-config-change | datastore={n['datastore']} | "
                f"op={n['operation']} | target={n['target']} | user={n['changed_by']} | time={n['event_time']}\n"
                f"{n['xml']}"
            )

    def _get_and_log_interface(self, name: str) -> dict[str, Any] | None:
        assert self._netconf is not None
        xml = self._netconf.get_config_xml(source="running", interface_name=name)
        entry = self._netconf.get_running_interface(name)
        logger.info(
            f"GET RETRIEVAL: <get-config source='running' filter='interface/{name}'>\n{xml}"
        )
        return entry

    # ------------------------------------------------------------------
    # YANG validation
    # ------------------------------------------------------------------
    def validate_yang_model(self, relative_path: str = "yang/telecom-interfaces.yang") -> None:
        cmd = f"pyang --strict {relative_path}"
        logger.info(f"COMMAND: {cmd}")
        result = validate_yang_file(PROJECT_ROOT / relative_path)
        if result.valid:
            logger.info("OUTPUT: YANG validation passed (0 errors, 0 warnings).")
            return
        output = "\n".join(result.errors)
        logger.error(f"OUTPUT: YANG validation failed:\n{output}")
        raise AssertionError(f"Command '{cmd}' failed:\n{output}")

    def load_and_render_desired_state(self, relative_path: str = "data/desired_interfaces.yaml") -> str:
        logger.info(f"COMMAND: render_interfaces_netconf(source={relative_path})")
        self._desired = load_desired_state(PROJECT_ROOT / relative_path)["interfaces"]
        self._xml_payload = render_interfaces_netconf(self._desired)
        logger.info(f"OUTPUT:\n{self._xml_payload}")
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

    # ------------------------------------------------------------------
    # NETCONF Capabilities & Full Baseline Push
    # ------------------------------------------------------------------
    def verify_netconf_capabilities(self) -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        logger.info("COMMAND: <hello> / fetch server_capabilities")
        caps = self._netconf.get_capabilities()
        logger.info(f"OUTPUT ({len(caps)} capabilities):\n" + "\n".join(caps))
        if not caps:
            raise AssertionError("No NETCONF capabilities returned by device.")

    def push_desired_baseline_config(self) -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        if not self._xml_payload:
            self.load_and_render_desired_state()
        logger.info(f"COMMAND: <edit-config target='candidate' op='merge'> + <commit>\n{self._xml_payload}")
        res = self._netconf.apply_config(self._xml_payload, commit=True)
        logger.info(f"OUTPUT: {res['rpc_reply']}")
        self._log_notifications(res["notifications"])

        running_xml = self._netconf.get_config_xml(source="running")
        logger.info(f"GET RETRIEVAL: <get-config source='running'>\n{running_xml}")
        drift = compute_interface_drift(self._desired, self._netconf.get_running_interfaces())
        if drift.has_drift:
            raise AssertionError(
                f"Config drift detected: missing={drift.missing}, unexpected={drift.unexpected}, modified={drift.modified}"
            )

    # ------------------------------------------------------------------
    # Individual RFC 6241 NETCONF Edit Operations (with Notification + GET)
    # ------------------------------------------------------------------
    def netconf_edit_interface(
        self,
        operation: str,
        name: str,
        description: str = "",
        mtu: str = "",
        ipv4_address: str = "",
        vlan_id: str = "",
        enabled: str = "",
    ) -> dict[str, Any]:
        self.open_device_sessions()
        assert self._netconf is not None
        iface: dict[str, Any] = {"name": name, "operation": operation}
        if description != "":
            iface["description"] = description
        if mtu != "":
            iface["mtu"] = int(mtu)
        if ipv4_address != "":
            iface["ipv4_address"] = ipv4_address
        if vlan_id != "":
            iface["vlan_id"] = int(vlan_id)
        if enabled != "":
            iface["enabled"] = enabled.lower() == "true"

        xml_payload = render_interfaces_netconf([iface])
        logger.info(f"COMMAND: <edit-config operation='{operation}' target='candidate'> + <commit>\n{xml_payload}")
        res = self._netconf.apply_config(xml_payload, commit=True)
        logger.info(f"OUTPUT: {res['rpc_reply']}")
        self._log_notifications(res["notifications"])
        if not res["notifications"] and self._netconf.mode == "mock":
            raise AssertionError(f"Expected notification for operation='{operation}' on '{name}'.")
        return res

    def validate_interface_via_get_config(
        self,
        name: str,
        expected_exists: str = "true",
        expected_description: str = "",
        expected_mtu: str = "",
        expected_ipv4: str = "",
        expected_vlan: str = "",
        expected_enabled: str = "",
    ) -> None:
        self.open_device_sessions()
        entry = self._get_and_log_interface(name)
        should_exist = expected_exists.lower() == "true"
        if not should_exist:
            if entry is not None:
                raise AssertionError(f"GET validation failed: expected '{name}' to be absent, got {entry}")
            logger.info(f"OUTPUT: Confirmed interface '{name}' is absent in running datastore.")
            return

        if entry is None:
            raise AssertionError(f"GET validation failed: interface '{name}' not found in running datastore.")

        checks = {
            "description": expected_description,
            "mtu": int(expected_mtu) if expected_mtu != "" else "",
            "ipv4_address": expected_ipv4,
            "vlan_id": int(expected_vlan) if expected_vlan != "" else "",
            "enabled": (expected_enabled.lower() == "true") if expected_enabled != "" else "",
        }
        mismatches = []
        for field_name, exp_val in checks.items():
            if exp_val == "":
                continue
            actual = entry.get(field_name)
            if actual != exp_val:
                mismatches.append(f"{field_name}: expected={exp_val!r}, actual={actual!r}")

        if mismatches:
            raise AssertionError(f"GET validation failed for '{name}': " + "; ".join(mismatches))
        logger.info(f"OUTPUT: GET validation PASSED for '{name}': {entry}")

    def validate_field_cleared_via_get_config(self, name: str, field_name: str) -> None:
        """Verify that a NETCONF 'replace' operation cleared an omitted field."""
        entry = self._get_and_log_interface(name)
        if entry is None:
            raise AssertionError(f"Interface '{name}' not found after replace.")
        if field_name in entry and entry[field_name] is not None:
            raise AssertionError(
                f"Expected field '{field_name}' to be cleared by replace on '{name}', got {entry[field_name]!r}"
            )
        logger.info(f"OUTPUT: Confirmed field '{field_name}' was cleared on '{name}' by replace.")

    def expect_netconf_error_on_edit(self, operation: str, name: str, expected_error_tag: str, mtu: str = "") -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        iface: dict[str, Any] = {"name": name, "operation": operation}
        if mtu != "":
            iface["mtu"] = int(mtu)
        xml_payload = render_interfaces_netconf([iface])
        logger.info(f"COMMAND: <edit-config operation='{operation}' name='{name}' (expect {expected_error_tag})>\n{xml_payload}")
        try:
            self._netconf.apply_config(xml_payload, commit=True)
        except MockNetconfError as exc:
            err = str(exc)
            logger.info(f"OUTPUT (expected rpc-error): {err}")
            if expected_error_tag not in err:
                raise AssertionError(f"Expected error '{expected_error_tag}', got: {err}")
            return
        raise AssertionError(f"Expected rpc-error '{expected_error_tag}' for op='{operation}' on '{name}', but succeeded.")

    def verify_discard_uncommitted_changes(self) -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        if self._netconf.mode != "mock":
            logger.info("OUTPUT: Skipping destructive discard-changes test on live sandbox.")
            return
        change_xml = render_interfaces_netconf(
            [{"name": "GigabitEthernet0/0/1", "mtu": 1500, "operation": "merge"}]
        )
        logger.info(f"COMMAND: <edit-config target='candidate' commit=False> + <discard-changes>\n{change_xml}")
        res = self._netconf.apply_config(change_xml, commit=False)
        discard_reply = self._netconf.discard_changes()
        logger.info(f"OUTPUT: {discard_reply}")
        self._log_notifications(res["notifications"])
        entry = self._get_and_log_interface("GigabitEthernet0/0/1")
        if not entry or entry.get("mtu") != 9000:
            raise AssertionError(f"Uncommitted change leaked! Got: {entry}")

    def verify_config_rollback(self) -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        if self._netconf.mode != "mock":
            logger.info("OUTPUT: Skipping destructive rollback test on live sandbox.")
            return
        change_xml = render_interfaces_netconf(
            [{"name": "GigabitEthernet0/0/1", "mtu": 1600, "operation": "merge"}]
        )
        logger.info(f"COMMAND: <edit-config mtu=1600> + <commit>\n{change_xml}")
        res = self._netconf.apply_config(change_xml, commit=True)
        self._log_notifications(res["notifications"])
        before = self._get_and_log_interface("GigabitEthernet0/0/1")
        if not before or before.get("mtu") != 1600:
            raise AssertionError(f"Expected mtu=1600 before rollback, got {before}")

        logger.info("COMMAND: <rollback>")
        reply = self._netconf.rollback()
        logger.info(f"OUTPUT: {reply}")
        after = self._get_and_log_interface("GigabitEthernet0/0/1")
        if not after or after.get("mtu") != 9000:
            raise AssertionError(f"Rollback failed to restore mtu=9000, got {after}")

    # ------------------------------------------------------------------
    # CLI Validation & Cross-Protocol Checks
    # ------------------------------------------------------------------
    def run_cli_command_and_verify(self, command: str, expected_text: str) -> str:
        self.open_device_sessions()
        assert self._cli is not None
        logger.info(f"COMMAND: CLI> {command}")
        output = self._cli.send_command(command)
        logger.info(f"OUTPUT:\n{output}")
        if expected_text not in output:
            raise AssertionError(f"CLI command '{command}' output missing expected text '{expected_text}'.")
        return output

    def run_cli_config_and_notify(self, *commands: str) -> str:
        self.open_device_sessions()
        assert self._cli is not None
        cmd_list = list(commands)
        logger.info("COMMAND: CLI(config)>\n" + "\n".join(cmd_list))
        res = self._cli.send_config_set(cmd_list)
        logger.info(f"OUTPUT:\n{res['output']}")
        self._log_notifications(res["notifications"])
        return res["output"]

    # ------------------------------------------------------------------
    # Compliance & Reports
    # ------------------------------------------------------------------
    def run_compliance_checks(self, relative_rules_path: str = "data/compliance_rules.yaml") -> None:
        self.open_device_sessions()
        assert self._netconf is not None
        logger.info(f"COMMAND: evaluate_compliance(rules={relative_rules_path})")
        rules = load_compliance_rules(PROJECT_ROOT / relative_rules_path)
        self._findings = evaluate_compliance(self._netconf.get_running_interfaces(), rules)
        lines = [f"[{f.status}] {f.interface} :: {f.rule} -> {f.detail}" for f in self._findings]
        logger.info("OUTPUT:\n" + "\n".join(lines))
        failures = [f for f in self._findings if f.status == "FAIL"]
        if failures:
            raise AssertionError("Compliance failures detected:\n" + "\n".join(lines))

    def save_compliance_report(self, relative_output: str = "reports/compliance_robot.csv") -> str:
        logger.info(f"COMMAND: export_compliance_report(output={relative_output})")
        out = export_compliance_report(self._findings, PROJECT_ROOT / relative_output)
        logger.info(f"OUTPUT: Saved compliance report to {out}")
        return str(out)
