"""Policy compliance validation and audit report export (CSV / Excel).

Author: Supriyo Rudra
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import Workbook

FIELDNAMES = ("interface", "rule", "status", "detail")


@dataclass
class ComplianceFinding:
    """Single compliance check outcome for an interface."""

    interface: str
    rule: str
    status: str  # "PASS" or "FAIL"
    detail: str


def evaluate_compliance(
    interfaces: list[dict[str, Any]],
    rules_config: dict[str, Any],
) -> list[ComplianceFinding]:
    """Evaluate interface configurations against YAML compliance policy rules."""
    rules = rules_config.get("rules", rules_config)
    findings: list[ComplianceFinding] = []

    require_desc = bool(rules.get("require_description", True))
    mtu_range = rules.get("allowed_mtu_range", {"min": 1500, "max": 9216})
    uplink_prefixes = tuple(rules.get("uplink_prefixes", ["UPLINK-"]))
    require_uplinks_enabled = bool(rules.get("require_uplinks_enabled", True))
    uplink_min_mtu = int(rules.get("uplink_min_mtu", 9000))
    reserved_vlans = set(rules.get("reserved_vlan_ids", [1]))

    for iface in interfaces:
        name = iface["name"]
        desc = str(iface.get("description") or "").strip()
        enabled = bool(iface.get("enabled", True))
        mtu = int(iface.get("mtu", 1500))
        vlan_id = iface.get("vlan_id")

        if require_desc:
            ok = bool(desc)
            findings.append(
                ComplianceFinding(
                    interface=name,
                    rule="require_description",
                    status="PASS" if ok else "FAIL",
                    detail=desc if ok else "Interface is missing a description.",
                )
            )

        mtu_ok = int(mtu_range["min"]) <= mtu <= int(mtu_range["max"])
        findings.append(
            ComplianceFinding(
                interface=name,
                rule="allowed_mtu_range",
                status="PASS" if mtu_ok else "FAIL",
                detail=f"mtu={mtu} (allowed {mtu_range['min']}..{mtu_range['max']})",
            )
        )

        if vlan_id is not None:
            vlan_ok = int(vlan_id) not in reserved_vlans
            findings.append(
                ComplianceFinding(
                    interface=name,
                    rule="reserved_vlan_ids",
                    status="PASS" if vlan_ok else "FAIL",
                    detail=f"vlan_id={vlan_id}" if vlan_ok else f"vlan_id={vlan_id} is reserved.",
                )
            )

        if uplink_prefixes and desc.startswith(uplink_prefixes):
            if require_uplinks_enabled:
                findings.append(
                    ComplianceFinding(
                        interface=name,
                        rule="uplink_enabled",
                        status="PASS" if enabled else "FAIL",
                        detail=f"enabled={enabled}",
                    )
                )
            uplink_mtu_ok = mtu >= uplink_min_mtu
            findings.append(
                ComplianceFinding(
                    interface=name,
                    rule="uplink_min_mtu",
                    status="PASS" if uplink_mtu_ok else "FAIL",
                    detail=f"mtu={mtu} (uplink min {uplink_min_mtu})",
                )
            )

    return findings


def export_compliance_report(findings: list[ComplianceFinding], output_path: str | Path) -> Path:
    """Export compliance findings to CSV or Excel (.xlsx) without heavy pandas dependency."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.suffix.lower() == ".xlsx":
        wb = Workbook()
        wb.properties.creator = "Supriyo Rudra"
        wb.properties.lastModifiedBy = "Supriyo Rudra"
        wb.properties.title = "Network Compliance Audit Report"
        ws = wb.active
        ws.title = "Compliance"
        ws.append(list(FIELDNAMES))
        for f in findings:
            ws.append([f.interface, f.rule, f.status, f.detail])
        ws.oddFooter.center.text = "Supriyo Rudra | Network Automation Framework"
        wb.save(out)
    else:
        with out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
            writer.writeheader()
            for f in findings:
                writer.writerow(f.__dict__)
    return out
