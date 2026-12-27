*** Settings ***
Documentation     Policy compliance validation and CSV/Excel audit report export suite.
Library           ../libraries/NetworkKeywords.py
Suite Setup       Open Device Sessions
Suite Teardown    Close Device Sessions

*** Test Cases ***
Validate Running Interfaces Against Compliance Policies
    [Documentation]    Evaluates YAML compliance rules (descriptions, MTU, uplinks, reserved VLANs) on running interfaces.
    [Tags]    compliance    regression
    Run Compliance Checks    data/compliance_rules.yaml

Export Compliance Audit Reports To CSV And Excel
    [Documentation]    Exports compliance findings to both CSV and Excel (.xlsx) report files.
    [Tags]    compliance    reports
    ${csv_path}=     Save Compliance Report    reports/compliance_robot.csv
    ${xlsx_path}=    Save Compliance Report    reports/compliance_robot.xlsx
    Should Not Be Empty    ${csv_path}
    Should Not Be Empty    ${xlsx_path}
