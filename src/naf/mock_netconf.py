"""In-memory mock NETCONF server session for offline testing and CI."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from lxml import etree

from naf.template_renderer import render_interfaces_netconf
from naf.yang_validator import NETCONF_NS, TELECOM_NS, validate_interfaces_xml


class MockNetconfError(RuntimeError):
    """Raised when a simulated NETCONF RPC fails validation or datastore rules."""


class MockNetconfSession:
    """Simulates a NETCONF device supporting candidate/running datastores and rollback."""

    def __init__(self, initial_interfaces: list[dict[str, Any]] | None = None) -> None:
        self._running: dict[str, dict[str, Any]] = {}
        for iface in initial_interfaces or []:
            self._running[iface["name"]] = deepcopy(iface)
        self._candidate: dict[str, dict[str, Any]] = deepcopy(self._running)
        self._history: list[dict[str, dict[str, Any]]] = []
        self.connected = True

    def _ensure_connected(self) -> None:
        if not self.connected:
            raise MockNetconfError("NETCONF session is closed.")

    def close_session(self) -> None:
        self.connected = False

    def get_interfaces(self, source: str = "running") -> list[dict[str, Any]]:
        """Return interface dictionaries from the chosen datastore."""
        self._ensure_connected()
        store = self._select_store(source)
        return [deepcopy(store[name]) for name in sorted(store)]

    def get_config_xml(self, source: str = "running") -> str:
        """Return the datastore configuration rendered as NETCONF XML."""
        interfaces = self.get_interfaces(source=source)
        if not interfaces:
            return (
                f'<config xmlns="{NETCONF_NS}">'
                f'<interfaces xmlns="{TELECOM_NS}"/>'
                f"</config>"
            )
        return render_interfaces_netconf(interfaces)

    def edit_config(self, config_xml: str, target: str = "candidate") -> None:
        """Apply a NETCONF <edit-config> XML payload to the target datastore."""
        self._ensure_connected()
        validation = validate_interfaces_xml(config_xml)
        if not validation.valid:
            raise MockNetconfError(f"Invalid config payload: {'; '.join(validation.errors)}")

        store = self._select_store(target)
        root = etree.fromstring(config_xml.encode("utf-8"))
        ns = {"nc": NETCONF_NS, "tif": TELECOM_NS}
        interfaces_node = root.find("tif:interfaces", ns)
        assert interfaces_node is not None

        for node in interfaces_node.findall("tif:interface", ns):
            name = node.findtext("tif:name", namespaces=ns)
            assert name is not None
            operation = node.get(f"{{{NETCONF_NS}}}operation", "merge")

            if operation == "delete":
                store.pop(name, None)
                continue

            entry = deepcopy(store.get(name, {"name": name})) if operation == "merge" else {"name": name}
            desc = node.find("tif:description", ns)
            if desc is not None and desc.text is not None:
                entry["description"] = desc.text
            enabled = node.find("tif:enabled", ns)
            if enabled is not None and enabled.text is not None:
                entry["enabled"] = enabled.text.strip() == "true"
            mtu = node.find("tif:mtu", ns)
            if mtu is not None and mtu.text is not None:
                entry["mtu"] = int(mtu.text.strip())
            ip_addr = node.find("tif:ipv4-address", ns)
            if ip_addr is not None and ip_addr.text is not None:
                entry["ipv4_address"] = ip_addr.text.strip()
            vlan_id = node.find("tif:vlan-id", ns)
            if vlan_id is not None and vlan_id.text is not None:
                entry["vlan_id"] = int(vlan_id.text.strip())

            store[name] = entry

    def validate(self, source: str = "candidate") -> bool:
        """Validate the XML representation of the target datastore."""
        xml = self.get_config_xml(source=source)
        store = self._select_store(source)
        if not store:
            return True
        result = validate_interfaces_xml(xml)
        if not result.valid:
            raise MockNetconfError(f"Datastore validation failed: {'; '.join(result.errors)}")
        return True

    def commit(self) -> None:
        """Validate and commit candidate datastore into running, saving rollback snapshot."""
        self._ensure_connected()
        self.validate(source="candidate")
        self._history.append(deepcopy(self._running))
        self._running = deepcopy(self._candidate)

    def discard_changes(self) -> None:
        """Discard uncommitted candidate changes."""
        self._ensure_connected()
        self._candidate = deepcopy(self._running)

    def rollback(self) -> None:
        """Roll back running and candidate datastores to the previous committed state."""
        self._ensure_connected()
        if not self._history:
            raise MockNetconfError("No previous committed state available for rollback.")
        previous = self._history.pop()
        self._running = deepcopy(previous)
        self._candidate = deepcopy(previous)

    def _select_store(self, name: str) -> dict[str, dict[str, Any]]:
        if name == "running":
            return self._running
        if name == "candidate":
            return self._candidate
        raise MockNetconfError(f"Unsupported datastore: {name}")
