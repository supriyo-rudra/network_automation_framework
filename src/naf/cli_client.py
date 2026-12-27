"""Unified CLI client supporting both offline mock mode and live Netmiko SSH.

In mock mode, MockCliSession shares state directly with MockNetconfSession so
edits performed over NETCONF are immediately visible via CLI `show` commands,
and edits performed over CLI are immediately visible via NETCONF <get-config>.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any

from naf.config_loader import load_device_config
from naf.mock_netconf import MockNetconfSession


class MockCliSession:
    """Simulates Cisco IOS XE-style CLI commands against a shared MockNetconfSession."""

    def __init__(self, datastore: MockNetconfSession) -> None:
        self._store = datastore
        self.connected = True

    def close(self) -> None:
        self.connected = False

    def send_command(self, command: str) -> str:
        cmd = " ".join(command.strip().split())
        low = cmd.lower()

        if low == "show version":
            s = self._store.system_info
            return (
                f"{s['vendor']} IOS XE Software, Version {s['os_version']}\n"
                f"{s['hostname']} uptime is {s['uptime']}\n"
                f"{s['vendor']} {s['model']} chassis, Serial Number: {s['serial']}"
            )

        if low == "show inventory":
            lines = []
            for item in self._store.inventory:
                lines.append(
                    f'NAME: "{item["name"]}", DESCR: "{item["description"]}"\n'
                    f"PID: {item['pid']:<16}  SN: {item['serial']:<16}  STATUS: {item['status']}"
                )
            return "\n\n".join(lines)

        if low == "show ip interface brief":
            header = f"{'Interface':<24} {'IP-Address':<18} {'Status':<10} {'Protocol':<10} {'MTU':<6}"
            rows = [header, "-" * len(header)]
            for iface in self._store.get_interfaces("running"):
                ip = (iface.get("ipv4_address") or "unassigned").split("/")[0]
                status = "up" if iface.get("enabled", True) else "admin down"
                proto = "up" if iface.get("enabled", True) else "down"
                mtu = str(iface.get("mtu", 1500))
                rows.append(f"{iface['name']:<24} {ip:<18} {status:<10} {proto:<10} {mtu:<6}")
            return "\n".join(rows)

        if low.startswith("show running-config interface "):
            target = cmd[len("show running-config interface "):].strip()
            iface = self._store.get_interface(target, source="running")
            if not iface:
                return f"% Invalid input: interface {target} not found"
            lines = [f"interface {iface['name']}"]
            if iface.get("description"):
                lines.append(f" description {iface['description']}")
            if iface.get("mtu") is not None:
                lines.append(f" mtu {iface['mtu']}")
            if iface.get("ipv4_address"):
                net = ipaddress.IPv4Interface(iface["ipv4_address"])
                lines.append(f" ip address {net.ip} {net.netmask}")
            if iface.get("vlan_id") is not None:
                lines.append(f" switchport access vlan {iface['vlan_id']}")
            lines.append(" no shutdown" if iface.get("enabled", True) else " shutdown")
            lines.append("!")
            return "\n".join(lines)

        if low == "show vlan brief":
            header = f"{'VLAN':<6} {'Name':<20} {'Status':<10}"
            rows = [header, "-" * len(header)]
            for v in self._store.vlans:
                rows.append(f"{v['vlan_id']:<6} {v['name']:<20} {v['status']:<10}")
            return "\n".join(rows)

        if low == "show ip ospf neighbor":
            header = f"{'Neighbor ID':<16} {'Pri':<5} {'State':<12} {'Address':<16} {'Interface'}"
            rows = [header, "-" * 72]
            for n in self._store.ospf_neighbors:
                rows.append(f"{n['neighbor_id']:<16} {n['priority']:<5} {n['state']:<12} {n['address']:<16} {n['interface']}")
            return "\n".join(rows)

        if low == "show ip bgp summary":
            header = f"{'Neighbor':<16} {'AS':<8} {'State':<14} {'Prefixes'}"
            rows = [header, "-" * 50]
            for p in self._store.bgp_neighbors:
                rows.append(f"{p['neighbor']:<16} {p['remote_as']:<8} {p['state']:<14} {p['prefixes_received']}")
            return "\n".join(rows)

        raise ValueError(f"Unsupported mock CLI command: '{cmd}'")

    def send_config_set(self, commands: list[str]) -> dict[str, Any]:
        """Execute configuration commands against the shared mock datastore."""
        output_lines = ["Enter configuration commands, one per line.  End with CNTL/Z."]
        notifications: list[dict[str, Any]] = []
        current_iface: str | None = None
        store = self._store._running

        for raw in commands:
            line = raw.strip()
            if not line or line.lower() in {"configure terminal", "conf t", "end", "exit"}:
                continue
            output_lines.append(f"{self._store.system_info['hostname']}(config)# {line}")

            if line.lower().startswith("no interface "):
                name = line[len("no interface "):].strip()
                store.pop(name, None)
                self._store._candidate = {k: dict(v) for k, v in store.items()}
                notifications.append(
                    self._store._emit_notification("running", "delete", name, changed_by="cli-automation")
                )
                current_iface = None
                continue

            if line.lower().startswith("interface "):
                current_iface = line[len("interface "):].strip()
                if current_iface not in store:
                    store[current_iface] = {"name": current_iface, "enabled": True, "mtu": 1500}
                    op = "create"
                else:
                    op = "merge"
                notifications.append(
                    self._store._emit_notification("running", op, current_iface, changed_by="cli-automation")
                )
                continue

            if current_iface is None:
                continue

            entry = store[current_iface]
            if line.lower().startswith("description "):
                entry["description"] = line[len("description "):].strip()
            elif line.lower().startswith("mtu "):
                entry["mtu"] = int(line.split()[1])
            elif line.lower().startswith("ip address "):
                parts = line.split()
                if "/" in parts[2]:
                    entry["ipv4_address"] = parts[2]
                else:
                    net = ipaddress.IPv4Interface(f"{parts[2]}/{parts[3]}")
                    entry["ipv4_address"] = str(net)
            elif re.match(r"^switchport\s+access\s+vlan\s+\d+$", line.lower()):
                entry["vlan_id"] = int(line.split()[-1])
            elif line.lower() == "no shutdown":
                entry["enabled"] = True
            elif line.lower() == "shutdown":
                entry["enabled"] = False

        self._store._candidate = {k: dict(v) for k, v in store.items()}
        output_lines.append(f"{self._store.system_info['hostname']}#")
        return {
            "output": "\n".join(output_lines),
            "notifications": notifications,
        }


class CliClient:
    """Context-managed CLI client supporting offline mock mode and live Netmiko SSH."""

    def __init__(
        self,
        device_config: dict[str, Any] | None = None,
        shared_mock_store: MockNetconfSession | None = None,
    ) -> None:
        self.config = device_config or load_device_config()
        self.mode = str(self.config.get("mode", "mock")).lower()
        self._shared_mock_store = shared_mock_store
        self._conn: Any = None

    def connect(self) -> None:
        if self.mode == "mock":
            store = self._shared_mock_store or MockNetconfSession()
            self._conn = MockCliSession(datastore=store)
            return

        if self.mode == "live":
            from netmiko import ConnectHandler  # lazy import

            self._conn = ConnectHandler(
                device_type="cisco_ios",
                host=self.config["host"],
                port=int(self.config.get("ssh_port", 22)),
                username=self.config.get("username", ""),
                password=self.config.get("password", ""),
            )
            return

        raise ValueError(f"Unsupported CLI mode: {self.mode}")

    def close(self) -> None:
        if self._conn is not None:
            if self.mode == "mock":
                self._conn.close()
            else:
                self._conn.disconnect()
            self._conn = None

    def send_command(self, command: str) -> str:
        if self._conn is None:
            raise RuntimeError("CLI client is not connected.")
        return self._conn.send_command(command)

    def send_config_set(self, commands: list[str]) -> dict[str, Any]:
        if self._conn is None:
            raise RuntimeError("CLI client is not connected.")
        if self.mode == "mock":
            return self._conn.send_config_set(commands)
        out = self._conn.send_config_set(commands)
        return {"output": str(out), "notifications": []}
