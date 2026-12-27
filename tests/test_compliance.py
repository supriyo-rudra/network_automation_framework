"""Pre-check/post-check compliance validation and audit report export tests."""

from __future__ import annotations

import pandas as pd
import pytest

from naf.compliance import evaluate_compliance, export_compliance_report


@pytest.mark.compliance
def test_desired_interfaces_are_fully_compliant(mock_client, compliance_rules):
    running = mock_client.get_running_interfaces()
    findings = evaluate_compliance(running, compliance_rules)
    failures = [f for f in findings if f.status == "FAIL"]
    assert not failures, f"Unexpected compliance failures: {failures}"


@pytest.mark.compliance
def test_non_compliant_uplink_is_flagged(compliance_rules):
    bad_interfaces = [
        {
            "name": "GigabitEthernet0/0/1",
            "description": "UPLINK-DEGRADED",
            "enabled": False,
            "mtu": 1400,
            "vlan_id": 1,
        }
    ]
    findings = evaluate_compliance(bad_interfaces, compliance_rules)
    failed_rules = {f.rule for f in findings if f.status == "FAIL"}
    assert {"allowed_mtu_range", "reserved_vlan_ids", "uplink_enabled", "uplink_min_mtu"} <= failed_rules


@pytest.mark.compliance
def test_export_compliance_report_csv_and_xlsx(mock_client, compliance_rules, tmp_path):
    findings = evaluate_compliance(mock_client.get_running_interfaces(), compliance_rules)

    csv_path = export_compliance_report(findings, tmp_path / "audit.csv")
    xlsx_path = export_compliance_report(findings, tmp_path / "audit.xlsx")

    assert csv_path.exists()
    assert xlsx_path.exists()

    df_csv = pd.read_csv(csv_path)
    df_xlsx = pd.read_excel(xlsx_path)
    assert len(df_csv) == len(findings)
    assert len(df_xlsx) == len(findings)
    assert set(df_csv["status"]) == {"PASS"}
