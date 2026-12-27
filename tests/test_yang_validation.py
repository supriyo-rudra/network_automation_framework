"""YANG model and NETCONF XML payload validation tests."""

from __future__ import annotations

import pytest

from naf.template_renderer import render_interfaces_netconf
from naf.yang_validator import validate_interfaces_xml, validate_yang_file


@pytest.mark.yang
def test_telecom_interfaces_yang_is_strictly_valid(project_root):
    yang_file = project_root / "yang" / "telecom-interfaces.yang"
    result = validate_yang_file(yang_file)
    assert result.valid, f"YANG validation failed: {result.errors}"


@pytest.mark.yang
def test_missing_yang_file_returns_invalid(tmp_path):
    result = validate_yang_file(tmp_path / "does_not_exist.yang")
    assert not result.valid
    assert result.errors


@pytest.mark.yang
def test_rendered_desired_xml_passes_validation(desired_interfaces):
    xml_payload = render_interfaces_netconf(desired_interfaces)
    result = validate_interfaces_xml(xml_payload)
    assert result.valid, f"XML validation errors: {result.errors}"


@pytest.mark.yang
@pytest.mark.parametrize(
    "bad_override,expected_fragment",
    [
        ({"mtu": 50}, "mtu"),
        ({"mtu": 10000}, "mtu"),
        ({"vlan_id": 5000}, "vlan-id"),
        ({"ipv4_address": "10.0.0.1"}, "CIDR"),
        ({"ipv4_address": "999.0.0.1/24"}, "invalid ipv4-address"),
    ],
)
def test_invalid_xml_values_are_rejected(bad_override, expected_fragment):
    iface = {
        "name": "GigabitEthernet0/0/1",
        "description": "TEST",
        "enabled": True,
        "mtu": 1500,
        "ipv4_address": "10.10.1.1/30",
        "vlan_id": 100,
    }
    iface.update(bad_override)
    xml_payload = render_interfaces_netconf([iface])
    result = validate_interfaces_xml(xml_payload)
    assert not result.valid
    assert any(expected_fragment in err for err in result.errors)


@pytest.mark.yang
def test_malformed_xml_is_rejected():
    result = validate_interfaces_xml("<config><interfaces></config>")
    assert not result.valid
    assert "Malformed XML" in result.errors[0]
