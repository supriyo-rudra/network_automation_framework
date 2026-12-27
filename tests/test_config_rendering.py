"""Jinja2 template rendering tests for NETCONF XML configuration payloads."""

from __future__ import annotations

import pytest
from lxml import etree

from naf.template_renderer import render_interfaces_netconf
from naf.yang_validator import TELECOM_NS


@pytest.mark.smoke
def test_render_interfaces_netconf_produces_expected_elements(desired_interfaces):
    xml_str = render_interfaces_netconf(desired_interfaces)
    root = etree.fromstring(xml_str.encode("utf-8"))
    ns = {"tif": TELECOM_NS}
    names = [el.text for el in root.findall(".//tif:interface/tif:name", ns)]
    assert names == [item["name"] for item in desired_interfaces]


@pytest.mark.smoke
def test_render_includes_netconf_operation_attribute():
    xml_str = render_interfaces_netconf(
        [{"name": "GigabitEthernet0/0/9", "operation": "delete"}]
    )
    assert 'nc:operation="delete"' in xml_str


@pytest.mark.smoke
def test_render_rejects_empty_list():
    with pytest.raises(ValueError, match="must not be empty"):
        render_interfaces_netconf([])


@pytest.mark.smoke
def test_render_rejects_missing_interface_name():
    with pytest.raises(ValueError, match="missing required key 'name'"):
        render_interfaces_netconf([{"description": "No name"}])
