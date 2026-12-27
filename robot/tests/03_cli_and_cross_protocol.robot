*** Settings ***
Documentation     CLI validation suite covering device health, hardware inventory/cards, VLANs,
...               OSPF/BGP routing neighbors, and cross-protocol CLI <-> NETCONF consistency checks.
Library           ../libraries/NetworkKeywords.py
Suite Setup       Open Device Sessions

*** Test Cases ***
Validate Device System Info Via CLI Show Version
    [Documentation]    Executes 'show version' and confirms hostname, platform, and OS version.
    [Tags]    smoke    cli    system
    Run Cli Command And Verify    show version    CORE-RTR-01
    Run Cli Command And Verify    show version    IOS XE

Validate Hardware Inventory And Line Cards Via CLI
    [Documentation]    Executes 'show inventory' and validates Chassis, Supervisor, Line Card, PSU, and SFP status OK.
    [Tags]    cli    inventory    hardware
    Run Cli Command And Verify    show inventory    Chassis
    Run Cli Command And Verify    show inventory    Supervisor 0
    Run Cli Command And Verify    show inventory    Line Card
    Run Cli Command And Verify    show inventory    Power Supply 0
    Run Cli Command And Verify    show inventory    SFP Gi0/0/1

Validate Interfaces Brief Status Via CLI
    [Documentation]    Executes 'show ip interface brief' and verifies core interfaces are up.
    [Tags]    cli    interfaces
    Run Cli Command And Verify    show ip interface brief    GigabitEthernet0/0/1
    Run Cli Command And Verify    show ip interface brief    GigabitEthernet0/0/2
    Run Cli Command And Verify    show ip interface brief    Loopback0

Validate VLAN Database Via CLI
    [Documentation]    Executes 'show vlan brief' and verifies active VLANs 100, 200, and 300.
    [Tags]    cli    vlan
    Run Cli Command And Verify    show vlan brief    CORE_UPLINK
    Run Cli Command And Verify    show vlan brief    MGMT_ACCESS
    Run Cli Command And Verify    show vlan brief    VOICE_VLAN

Validate OSPF Neighbor Adjacencies Via CLI
    [Documentation]    Executes 'show ip ospf neighbor' and verifies neighbors are in FULL state.
    [Tags]    cli    routing    ospf
    Run Cli Command And Verify    show ip ospf neighbor    FULL/DR
    Run Cli Command And Verify    show ip ospf neighbor    FULL/BDR

Validate BGP Peer Sessions Via CLI
    [Documentation]    Executes 'show ip bgp summary' and verifies peers are Established.
    [Tags]    cli    routing    bgp
    Run Cli Command And Verify    show ip bgp summary    Established
    Run Cli Command And Verify    show ip bgp summary    65002

Cross Protocol Edit Via CLI And Validate Via NETCONF GET
    [Documentation]    Configures Loopback300 using CLI commands, logs notification, validates via NETCONF <get-config>, then cleans up.
    [Tags]    cli    netconf    cross-protocol
    Run Cli Config And Notify    interface Loopback300    description CREATED-VIA-CLI    mtu 1500    ip address 203.0.113.1/32    no shutdown
    Validate Interface Via Get Config    Loopback300    expected_exists=true    expected_description=CREATED-VIA-CLI    expected_mtu=1500    expected_ipv4=203.0.113.1/32    expected_enabled=true
    Run Cli Config And Notify    no interface Loopback300
    Validate Interface Via Get Config    Loopback300    expected_exists=false

Cross Protocol Edit Via NETCONF And Validate Via CLI Show Running
    [Documentation]    Creates Loopback400 via NETCONF, validates via CLI 'show running-config interface', then removes via NETCONF.
    [Tags]    cli    netconf    cross-protocol
    Netconf Edit Interface    create    Loopback400    description=CREATED-VIA-NETCONF-CHECK-CLI    mtu=1500    ipv4_address=203.0.113.2/32    enabled=true
    Run Cli Command And Verify    show running-config interface Loopback400    CREATED-VIA-NETCONF-CHECK-CLI
    Run Cli Command And Verify    show running-config interface Loopback400    203.0.113.2 255.255.255.255
    Netconf Edit Interface    remove    Loopback400
    Validate Interface Via Get Config    Loopback400    expected_exists=false
