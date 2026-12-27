*** Settings ***
Documentation     End-to-end NETCONF, YANG, Drift Detection, Rollback, and Compliance suite (Robot Framework only).
Library           ../libraries/NetworkKeywords.py
Suite Setup       Open Netconf Session
Suite Teardown    Close Netconf Session

*** Test Cases ***
Validate Telecom YANG Schema
    [Documentation]    Runs pyang --strict against telecom-interfaces.yang.
    [Tags]    smoke    yang
    Validate Yang Model    yang/telecom-interfaces.yang

Verify NETCONF Server Capabilities
    [Documentation]    Queries NETCONF <hello> capabilities from the device or mock datastore.
    [Tags]    smoke    netconf
    Verify Netconf Capabilities

Render And Validate Desired NETCONF XML Payload
    [Documentation]    Renders YAML desired state through Jinja2 and checks YANG constraints.
    [Tags]    smoke    yang    netconf
    Load And Render Desired State    data/desired_interfaces.yaml
    Validate Rendered Xml

Push Desired Config And Verify Zero Drift
    [Documentation]    Applies <edit-config>, validates, commits, and checks zero config drift.
    [Tags]    netconf    regression
    Push And Commit Config
    Verify Zero Config Drift

Verify Discard Uncommitted Changes
    [Documentation]    Applies a candidate change without commit and discards it cleanly.
    [Tags]    netconf    regression
    Verify Discard Uncommitted Changes

Verify Config Rollback Restores Previous State
    [Documentation]    Commits a temporary MTU drift, verifies drift, rolls back, and confirms clean state.
    [Tags]    netconf    regression
    Verify Config Rollback

Verify Invalid NETCONF Payload Is Rejected
    [Documentation]    Confirms an invalid MTU (< 68) edit-config payload is rejected by validation.
    [Tags]    netconf    negative
    Verify Invalid Payload Is Rejected

Verify Negative YANG Constraints Reject Bad MTU VLAN And IP
    [Documentation]    Verifies out-of-range MTU, invalid VLAN ID, and non-CIDR IPv4 are flagged.
    [Tags]    yang    negative
    Verify Invalid Xml Constraints    50       100     10.10.1.1/30
    Verify Invalid Xml Constraints    1500     5000    10.10.1.1/30
    Verify Invalid Xml Constraints    1500     100     10.10.1.1

Verify Interface Policy Compliance And Export Reports
    [Documentation]    Evaluates YAML policy rules on running interfaces and exports CSV & Excel reports.
    [Tags]    compliance    regression
    Run Compliance Checks    data/compliance_rules.yaml
    ${csv_path}=     Save Compliance Report    reports/compliance_robot.csv
    ${xlsx_path}=    Save Compliance Report    reports/compliance_robot.xlsx
    Should Not Be Empty    ${csv_path}
    Should Not Be Empty    ${xlsx_path}
