"""NETCONF mock datastore lifecycle and drift detection tests."""

from __future__ import annotations

import pytest

from naf.diff_engine import compute_interface_drift
from naf.mock_netconf import MockNetconfError
from naf.template_renderer import render_interfaces_netconf


@pytest.mark.netconf
def test_apply_and_commit_desired_config_eliminates_drift(empty_mock_client, desired_interfaces):
    initial_drift = compute_interface_drift(desired_interfaces, empty_mock_client.get_running_interfaces())
    assert initial_drift.has_drift
    assert len(initial_drift.missing) == len(desired_interfaces)

    xml_payload = render_interfaces_netconf(desired_interfaces)
    empty_mock_client.apply_config(xml_payload, commit=True)

    post_drift = compute_interface_drift(desired_interfaces, empty_mock_client.get_running_interfaces())
    assert not post_drift.has_drift


@pytest.mark.netconf
def test_uncommitted_changes_can_be_discarded(mock_client, desired_interfaces):
    change_xml = render_interfaces_netconf(
        [{"name": "GigabitEthernet0/0/1", "mtu": 1500, "operation": "merge"}]
    )
    mock_client.apply_config(change_xml, commit=False)
    mock_client.discard_changes()

    drift = compute_interface_drift(desired_interfaces, mock_client.get_running_interfaces())
    assert not drift.has_drift


@pytest.mark.netconf
def test_rollback_restores_previous_running_state(mock_client, desired_interfaces):
    change_xml = render_interfaces_netconf(
        [{"name": "GigabitEthernet0/0/1", "mtu": 1600, "operation": "merge"}]
    )
    mock_client.apply_config(change_xml, commit=True)

    drift_after_change = compute_interface_drift(desired_interfaces, mock_client.get_running_interfaces())
    assert drift_after_change.has_drift
    assert drift_after_change.modified["GigabitEthernet0/0/1"]["mtu"] == {
        "desired": 9000,
        "running": 1600,
    }

    mock_client.rollback()
    drift_after_rollback = compute_interface_drift(desired_interfaces, mock_client.get_running_interfaces())
    assert not drift_after_rollback.has_drift


@pytest.mark.netconf
def test_delete_operation_removes_interface(mock_client):
    delete_xml = render_interfaces_netconf([{"name": "Loopback0", "operation": "delete"}])
    mock_client.apply_config(delete_xml, commit=True)
    names = [item["name"] for item in mock_client.get_running_interfaces()]
    assert "Loopback0" not in names


@pytest.mark.netconf
def test_invalid_edit_config_is_rejected(mock_client):
    bad_xml = render_interfaces_netconf([{"name": "GigabitEthernet0/0/1", "mtu": 42}])
    with pytest.raises(MockNetconfError, match="Invalid config payload"):
        mock_client.apply_config(bad_xml, commit=True)
