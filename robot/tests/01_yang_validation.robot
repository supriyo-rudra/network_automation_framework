*** Settings ***
Documentation     YANG 1.1 schema validation and negative XML payload constraint tests.
Library           ../libraries/NetworkKeywords.py

*** Test Cases ***
Validate Telecom Interfaces YANG Model With pyang Strict
    [Documentation]    Runs pyang --strict against yang/telecom-interfaces.yang and verifies zero errors/warnings.
    [Tags]    smoke    yang
    Validate Yang Model    yang/telecom-interfaces.yang

Render And Validate Desired Interface NETCONF XML
    [Documentation]    Renders YAML desired state through Jinja2 and validates resulting NETCONF XML payload.
    [Tags]    smoke    yang    netconf
    Load And Render Desired State    data/desired_interfaces.yaml
    Validate Rendered Xml

Reject Out Of Range MTU Below Minimum
    [Documentation]    Confirms MTU=50 (below allowed range 68..9216) fails YANG XML validation.
    [Tags]    yang    negative
    Verify Invalid Xml Constraints    50    100    10.10.1.1/30

Reject Out Of Range VLAN ID Above 4094
    [Documentation]    Confirms VLAN ID=5000 (above allowed range 1..4094) fails YANG XML validation.
    [Tags]    yang    negative
    Verify Invalid Xml Constraints    1500    5000    10.10.1.1/30

Reject IPv4 Address Missing CIDR Prefix
    [Documentation]    Confirms non-CIDR IPv4 address '10.10.1.1' fails YANG XML validation.
    [Tags]    yang    negative
    Verify Invalid Xml Constraints    1500    100    10.10.1.1
