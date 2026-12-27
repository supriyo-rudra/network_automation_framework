*** Settings ***
Documentation     End-to-end NETCONF, YANG, Drift Detection, and Compliance suite.
Library           ../libraries/NetworkKeywords.py
Suite Setup       Open Mock Netconf Session
Suite Teardown    Close Netconf Session

*** Test Cases ***
Validate Telecom YANG Schema
    [Tags]    smoke    yang
    Validate Yang Model    yang/telecom-interfaces.yang

Render And Validate Desired NETCONF XML Payload
    [Tags]    smoke    yang    netconf
    Load And Render Desired State    data/desired_interfaces.yaml
    Validate Rendered Xml

Push Desired Config And Verify Zero Drift
    [Tags]    netconf    regression
    Push And Commit Config
    Verify Zero Config Drift

Verify Interface Policy Compliance And Export Report
    [Tags]    compliance    regression
    Run Compliance Checks    data/compliance_rules.yaml
    ${report_path}=    Save Compliance Report    reports/compliance_robot.csv
    Should Not Be Empty    ${report_path}
