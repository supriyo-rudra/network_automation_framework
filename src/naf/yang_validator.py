"""YANG model validation via pyang and NETCONF XML payload validation."""

from __future__ import annotations

import ipaddress
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

NETCONF_NS = "urn:ietf:params:xml:ns:netconf:base:1.0"
TELECOM_NS = "urn:naf:telecom:interfaces"


@dataclass
class ValidationResult:
    """Result of validating a YANG model or XML payload."""

    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_yang_file(yang_path: str | Path, search_path: str | Path | None = None) -> ValidationResult:
    """Validate a YANG module file using pyang."""
    path = Path(yang_path)
    if not path.exists():
        return ValidationResult(valid=False, errors=[f"YANG file not found: {path}"])

    cmd = [sys.executable, "-m", "pyang", "--strict"]
    if search_path:
        cmd.extend(["-p", str(search_path)])
    cmd.append(str(path))

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    stderr_lines = [line.strip() for line in proc.stderr.splitlines() if line.strip()]
    errors = [line for line in stderr_lines if "error:" in line.lower() or "warning:" not in line.lower()]
    warnings = [line for line in stderr_lines if "warning:" in line.lower()]

    if proc.returncode != 0 and not errors:
        errors = stderr_lines or [f"pyang exited with return code {proc.returncode}"]

    return ValidationResult(valid=(proc.returncode == 0), errors=errors, warnings=warnings)


def validate_interfaces_xml(xml_payload: str) -> ValidationResult:
    """Validate a NETCONF <config> XML payload against telecom-interfaces constraints."""
    errors: list[str] = []

    try:
        root = etree.fromstring(xml_payload.encode("utf-8"))
    except etree.XMLSyntaxError as exc:
        return ValidationResult(valid=False, errors=[f"Malformed XML: {exc}"])

    ns = {"nc": NETCONF_NS, "tif": TELECOM_NS}
    interfaces_node = root if root.tag == f"{{{TELECOM_NS}}}interfaces" else root.find("tif:interfaces", ns)

    if interfaces_node is None:
        return ValidationResult(valid=False, errors=["Missing <interfaces> container in telecom-interfaces namespace."])

    iface_nodes = interfaces_node.findall("tif:interface", ns)
    if not iface_nodes:
        errors.append("No <interface> entries found in payload.")

    seen_names: set[str] = set()
    for idx, node in enumerate(iface_nodes, start=1):
        name_el = node.find("tif:name", ns)
        if name_el is None or not (name_el.text and name_el.text.strip()):
            errors.append(f"Interface #{idx}: missing required <name> element.")
            continue

        name = name_el.text.strip()
        if len(name) > 64:
            errors.append(f"Interface '{name}': name exceeds max length of 64.")
        if name in seen_names:
            errors.append(f"Interface '{name}': duplicate interface key in payload.")
        seen_names.add(name)

        desc_el = node.find("tif:description", ns)
        if desc_el is not None and desc_el.text is not None and len(desc_el.text) > 255:
            errors.append(f"Interface '{name}': description exceeds max length of 255.")

        mtu_el = node.find("tif:mtu", ns)
        if mtu_el is not None and mtu_el.text is not None:
            try:
                mtu = int(mtu_el.text.strip())
                if not (68 <= mtu <= 9216):
                    errors.append(f"Interface '{name}': mtu {mtu} outside allowed range 68..9216.")
            except ValueError:
                errors.append(f"Interface '{name}': invalid integer mtu '{mtu_el.text}'.")

        vlan_el = node.find("tif:vlan-id", ns)
        if vlan_el is not None and vlan_el.text is not None:
            try:
                vlan_id = int(vlan_el.text.strip())
                if not (1 <= vlan_id <= 4094):
                    errors.append(f"Interface '{name}': vlan-id {vlan_id} outside allowed range 1..4094.")
            except ValueError:
                errors.append(f"Interface '{name}': invalid integer vlan-id '{vlan_el.text}'.")

        enabled_el = node.find("tif:enabled", ns)
        if enabled_el is not None and enabled_el.text is not None:
            if enabled_el.text.strip() not in {"true", "false"}:
                errors.append(f"Interface '{name}': enabled must be 'true' or 'false'.")

        ip_el = node.find("tif:ipv4-address", ns)
        if ip_el is not None and ip_el.text is not None and ip_el.text.strip():
            raw_ip = ip_el.text.strip()
            if "/" not in raw_ip:
                errors.append(f"Interface '{name}': ipv4-address '{raw_ip}' must use CIDR notation.")
            else:
                try:
                    ipaddress.IPv4Interface(raw_ip)
                except ValueError:
                    errors.append(f"Interface '{name}': invalid ipv4-address '{raw_ip}'.")

    return ValidationResult(valid=(len(errors) == 0), errors=errors)
