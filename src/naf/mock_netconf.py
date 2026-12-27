"""In-memory mock NETCONF server session for offline testing and CI.

Implements RFC 6241 edit-config operations (create, merge, replace, delete, remove),
returns <rpc-reply> XML, and emits RFC 6470 <netconf-config-change> notifications.
Also holds shared device inventory/VLAN/routing state so MockCliSession and
MockNetconfSession stay synchronized for cross-protocol validation.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from lxml import etree

from naf.template_renderer import render_interfaces_netconf
from naf.yang_validator import NETCONF_NS, TELECOM_NS, validate_interfaces_xml

SUPPORTED_OPERATIONS = {"create", "merge", "replace", "delete", "remove"}


class MockNetconfError(RuntimeError):
    """Raised when a simulated NETCONF RPC fails validation or datastore rules."""


def _default_system_info() -> dict[str, Any]:
    return {
        "hostname": "CORE-RTR-01",
        "vendor": "Cisco",
        "model": "C8000V",
        "os_version": "IOS XE 17.12.02",
        "serial": "9A1B2C3D4E5",
        "uptime": "14 days, 6 hours, 22 minutes",
    }


def _default_inventory() -> list[dict[str, str]]:
    return [
        {"name": "Chassis", "description": "Cisco C8000V Virtual Chassis", "pid": "C8000V", "serial": "9A1B2C3D4E5", "status": "OK"},
        {"name": "Supervisor 0", "description": "Route Processor (RP0)", "pid": "C8K-RP0", "serial": "RP00001234", "status": "OK"},
        {"name": "Slot 0 / Line Card", "description": "4x10G Ethernet Line Card", "pid": "C8K-4X10G", "serial": "LC00005678", "status": "OK"},
        {"name": "Power Supply 0", "description": "Redundant AC Power Module", "pid": "PWR-C8K-AC", "serial": "PS00009012", "status": "OK"},
        {"name": "SFP Gi0/0/1", "description": "10GBASE-LR Optical Transceiver", "pid": "SFP-10G-LR", "serial": "SF00003456", "status": "OK"},
    ]


def _default_vlans() -> list[dict[str, Any]]:
    return [
        {"vlan_id": 100, "name": "CORE_UPLINK", "status": "active"},
        {"vlan_id": 200, "name": "MGMT_ACCESS", "status": "active"},
        {"vlan_id": 300, "name": "VOICE_VLAN", "status": "active"},
    ]


def _default_ospf_neighbors() -> list[dict[str, str]]:
    return [
        {"neighbor_id": "192.0.2.2", "priority": "1", "state": "FULL/DR", "address": "10.10.1.2", "interface": "GigabitEthernet0/0/1"},
        {"neighbor_id": "192.0.2.3", "priority": "1", "state": "FULL/BDR", "address": "10.20.1.2", "interface": "GigabitEthernet0/0/2"},
    ]


def _default_bgp_neighbors() -> list[dict[str, Any]]:
    return [
        {"neighbor": "10.10.1.2", "remote_as": 65002, "state": "Established", "prefixes_received": 124},
        {"neighbor": "192.0.2.254", "remote_as": 65010, "state": "Established", "prefixes_received": 48},
    ]


class MockNetconfSession:
    """Simulates a NETCONF device with candidate/running datastores, rollback, and notifications."""

    def __init__(self, initial_interfaces: list[dict[str, Any]] | None = None) -> None:
        self._running: dict[str, dict[str, Any]] = {}
        for iface in initial_interfaces or []:
            self._running[iface["name"]] = deepcopy(iface)
        self._candidate: dict[str, dict[str, Any]] = deepcopy(self._running)
        self._history: list[dict[str, dict[str, Any]]] = []
        self.notifications: list[dict[str, Any]] = []
        self.system_info: dict[str, Any] = _default_system_info()
        self.inventory: list[dict[str, str]] = _default_inventory()
        self.vlans: list[dict[str, Any]] = _default_vlans()
        self.ospf_neighbors: list[dict[str, str]] = _default_ospf_neighbors()
        self.bgp_neighbors: list[dict[str, Any]] = _default_bgp_neighbors()
        self.connected = True

    def _ensure_connected(self) -> None:
        if not self.connected:
            raise MockNetconfError("NETCONF session is closed.")

    def close_session(self) -> None:
        self.connected = False

    def _emit_notification(self, datastore: str, operation: str, target: str, changed_by: str = "netconf-automation") -> dict[str, Any]:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        notif_xml = (
            '<notification xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0">'
            f"<eventTime>{ts}</eventTime>"
            '<netconf-config-change xmlns="urn:ietf:params:xml:ns:yang:ietf-netconf-notifications">'
            f"<changed-by><username>{changed_by}</username></changed-by>"
            f"<datastore>{datastore}</datastore>"
            f"<edit><target>/tif:interfaces/tif:interface[tif:name='{target}']</target>"
            f"<operation>{operation}</operation></edit>"
            "</netconf-config-change>"
            "</notification>"
        )
        event = {
            "event_time": ts,
            "datastore": datastore,
            "operation": operation,
            "target": target,
            "changed_by": changed_by,
            "xml": notif_xml,
        }
        self.notifications.append(event)
        return event

    def get_notifications(self, clear: bool = False) -> list[dict[str, Any]]:
        events = deepcopy(self.notifications)
        if clear:
            self.notifications.clear()
        return events

    def get_interfaces(self, source: str = "running") -> list[dict[str, Any]]:
        """Return interface dictionaries from the chosen datastore."""
        self._ensure_connected()
        store = self._select_store(source)
        return [deepcopy(store[name]) for name in sorted(store)]

    def get_interface(self, name: str, source: str = "running") -> dict[str, Any] | None:
        """Return a single interface dict from the chosen datastore, or None."""
        self._ensure_connected()
        store = self._select_store(source)
        entry = store.get(name)
        return deepcopy(entry) if entry is not None else None

    def get_config_xml(self, source: str = "running", interface_name: str | None = None) -> str:
        """Return the datastore configuration (or a single interface) rendered as NETCONF XML."""
        if interface_name:
            entry = self.get_interface(interface_name, source=source)
            interfaces = [entry] if entry else []
        else:
            interfaces = self.get_interfaces(source=source)
        if not interfaces:
            return (
                f'<data xmlns="{NETCONF_NS}">'
                f'<interfaces xmlns="{TELECOM_NS}"/>'
                f"</data>"
            )
        return render_interfaces_netconf(interfaces)

    def edit_config(
        self,
        config_xml: str,
        target: str = "candidate",
        default_operation: str = "merge",
        changed_by: str = "netconf-automation",
    ) -> dict[str, Any]:
        """Apply a NETCONF <edit-config> XML payload with RFC 6241 operations.

        Returns a dict containing ``rpc_reply`` and emitted ``notifications``.
        """
        self._ensure_connected()
        validation = validate_interfaces_xml(config_xml)
        if not validation.valid:
            raise MockNetconfError(f"Invalid config payload: {'; '.join(validation.errors)}")

        store = self._select_store(target)
        root = etree.fromstring(config_xml.encode("utf-8"))
        ns = {"nc": NETCONF_NS, "tif": TELECOM_NS}
        interfaces_node = root.find("tif:interfaces", ns)
        assert interfaces_node is not None

        # Work on a staging copy so a mid-RPC error leaves datastore untouched (atomic)
        staged = deepcopy(store)
        emitted: list[dict[str, Any]] = []

        for node in interfaces_node.findall("tif:interface", ns):
            name = node.findtext("tif:name", namespaces=ns)
            assert name is not None
            operation = (node.get(f"{{{NETCONF_NS}}}operation") or default_operation).lower()

            if operation not in SUPPORTED_OPERATIONS:
                raise MockNetconfError(f"Unsupported NETCONF operation: '{operation}'")

            if operation == "create":
                if name in staged:
                    raise MockNetconfError(
                        f"rpc-error [data-exists]: Interface '{name}' already exists (operation=create)."
                    )
                staged[name] = self._node_to_dict(node, ns, base={"name": name})
                emitted.append(self._emit_notification(target, "create", name, changed_by=changed_by))

            elif operation == "merge":
                base = deepcopy(staged.get(name, {"name": name}))
                staged[name] = self._node_to_dict(node, ns, base=base)
                emitted.append(self._emit_notification(target, "merge", name, changed_by=changed_by))

            elif operation == "replace":
                # Complete replacement: omitted fields are NOT carried over
                staged[name] = self._node_to_dict(node, ns, base={"name": name})
                emitted.append(self._emit_notification(target, "replace", name, changed_by=changed_by))

            elif operation == "delete":
                if name not in staged:
                    raise MockNetconfError(
                        f"rpc-error [data-missing]: Interface '{name}' does not exist (operation=delete)."
                    )
                staged.pop(name)
                emitted.append(self._emit_notification(target, "delete", name, changed_by=changed_by))

            elif operation == "remove":
                # Idempotent: removes if present, succeeds silently if missing
                staged.pop(name, None)
                emitted.append(self._emit_notification(target, "remove", name, changed_by=changed_by))

        # Commit staged copy into target store
        store.clear()
        store.update(staged)

        return {
            "rpc_reply": f'<rpc-reply xmlns="{NETCONF_NS}"><ok/></rpc-reply>',
            "notifications": emitted,
        }

    def validate(self, source: str = "candidate") -> bool:
        """Validate the XML representation of the target datastore."""
        store = self._select_store(source)
        if not store:
            return True
        xml = self.get_config_xml(source=source)
        result = validate_interfaces_xml(xml)
        if not result.valid:
            raise MockNetconfError(f"Datastore validation failed: {'; '.join(result.errors)}")
        return True

    def commit(self) -> str:
        """Validate and commit candidate datastore into running, saving rollback snapshot."""
        self._ensure_connected()
        self.validate(source="candidate")
        self._history.append(deepcopy(self._running))
        self._running = deepcopy(self._candidate)
        return f'<rpc-reply xmlns="{NETCONF_NS}"><ok/></rpc-reply>'

    def discard_changes(self) -> str:
        """Discard uncommitted candidate changes."""
        self._ensure_connected()
        self._candidate = deepcopy(self._running)
        return f'<rpc-reply xmlns="{NETCONF_NS}"><ok/></rpc-reply>'

    def rollback(self) -> str:
        """Roll back running and candidate datastores to the previous committed state."""
        self._ensure_connected()
        if not self._history:
            raise MockNetconfError("No previous committed state available for rollback.")
        previous = self._history.pop()
        self._running = deepcopy(previous)
        self._candidate = deepcopy(previous)
        return f'<rpc-reply xmlns="{NETCONF_NS}"><ok/></rpc-reply>'

    @staticmethod
    def _node_to_dict(node: etree._Element, ns: dict[str, str], base: dict[str, Any]) -> dict[str, Any]:
        entry = dict(base)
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
        return entry

    def _select_store(self, name: str) -> dict[str, dict[str, Any]]:
        if name == "running":
            return self._running
        if name == "candidate":
            return self._candidate
        raise MockNetconfError(f"Unsupported datastore: {name}")
