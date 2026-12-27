*** Settings ***
Documentation     Detailed RFC 6241 NETCONF operations suite (create, merge, replace, delete, remove).
...               Every edit logs COMMAND, OUTPUT, RFC 6470 NOTIFICATION, and performs a GET retrieval validation.
Library           ../libraries/NetworkKeywords.py
Suite Setup       Open Device Sessions

*** Test Cases ***
Verify NETCONF Server Capabilities
    [Documentation]    Queries NETCONF <hello> server capabilities including candidate, validate, and notification.
    [Tags]    smoke    netconf
    Verify Netconf Capabilities

Push Baseline Desired State And Validate Zero Drift
    [Documentation]    Pushes baseline desired interfaces via <edit-config> + <commit> and validates via <get-config>.
    [Tags]    smoke    netconf    baseline
    Load And Render Desired State    data/desired_interfaces.yaml
    Push Desired Baseline Config

NETCONF CREATE New Interface And Validate Via GET
    [Documentation]    Creates Loopback100 using nc:operation='create', checks notification, and validates via <get-config>.
    [Tags]    netconf    create
    Netconf Edit Interface    create    Loopback100    description=CREATED-BY-NETCONF    mtu=1500    ipv4_address=198.51.100.1/32    vlan_id=300    enabled=true
    Validate Interface Via Get Config    Loopback100    expected_exists=true    expected_description=CREATED-BY-NETCONF    expected_mtu=1500    expected_ipv4=198.51.100.1/32    expected_vlan=300    expected_enabled=true

NETCONF CREATE Existing Interface Fails With data-exists
    [Documentation]    Verifies RFC 6241 data-exists error when using nc:operation='create' on an existing interface.
    [Tags]    netconf    create    negative
    Expect Netconf Error On Edit    create    Loopback100    data-exists

NETCONF MERGE Updates Partial Fields And Preserves Existing Fields
    [Documentation]    Updates only description and MTU via nc:operation='merge' and confirms IPv4/VLAN remain preserved.
    [Tags]    netconf    merge
    Netconf Edit Interface    merge    Loopback100    description=MERGED-DESCRIPTION    mtu=1600
    Validate Interface Via Get Config    Loopback100    expected_exists=true    expected_description=MERGED-DESCRIPTION    expected_mtu=1600    expected_ipv4=198.51.100.1/32    expected_vlan=300

NETCONF REPLACE Overwrites Entry And Clears Omitted Fields
    [Documentation]    Replaces Loopback100 via nc:operation='replace' with only description and MTU; verifies omitted VLAN is cleared.
    [Tags]    netconf    replace
    Netconf Edit Interface    replace    Loopback100    description=REPLACED-ENTRY    mtu=1500    enabled=true
    Validate Interface Via Get Config    Loopback100    expected_exists=true    expected_description=REPLACED-ENTRY    expected_mtu=1500    expected_enabled=true
    Validate Field Cleared Via Get Config    Loopback100    vlan_id

NETCONF DELETE Existing Interface And Validate Absence Via GET
    [Documentation]    Deletes Loopback100 using nc:operation='delete', checks notification, and confirms absence via <get-config>.
    [Tags]    netconf    delete
    Netconf Edit Interface    delete    Loopback100
    Validate Interface Via Get Config    Loopback100    expected_exists=false

NETCONF DELETE Missing Interface Fails With data-missing
    [Documentation]    Verifies RFC 6241 data-missing error when deleting an interface that does not exist.
    [Tags]    netconf    delete    negative
    Expect Netconf Error On Edit    delete    Loopback999    data-missing

NETCONF REMOVE Existing Interface And Validate Absence Via GET
    [Documentation]    Creates Loopback200, then removes it using nc:operation='remove' and confirms absence via <get-config>.
    [Tags]    netconf    remove
    Netconf Edit Interface    create    Loopback200    description=TEMP-FOR-REMOVE    mtu=1500    enabled=true
    Netconf Edit Interface    remove    Loopback200
    Validate Interface Via Get Config    Loopback200    expected_exists=false

NETCONF REMOVE Missing Interface Succeeds Idempotently
    [Documentation]    Verifies nc:operation='remove' succeeds silently when target interface is already absent.
    [Tags]    netconf    remove
    Netconf Edit Interface    remove    Loopback999
    Validate Interface Via Get Config    Loopback999    expected_exists=false

Verify Discard Uncommitted Candidate Changes
    [Documentation]    Applies candidate change without commit, calls <discard-changes>, and verifies running state unchanged.
    [Tags]    netconf    candidate
    Verify Discard Uncommitted Changes

Verify Config Rollback Restores Previous Running State
    [Documentation]    Commits temporary MTU change, verifies drift via GET, executes rollback, and verifies restoration.
    [Tags]    netconf    rollback
    Verify Config Rollback

Verify Invalid NETCONF Edit Payload Is Rejected
    [Documentation]    Sends MTU=42 via <edit-config> and verifies device rejects invalid payload.
    [Tags]    netconf    negative
    Expect Netconf Error On Edit    merge    GigabitEthernet0/0/1    Invalid config payload    mtu=42
