#!/bin/bash
# Copyright (c), 2026, Huawei Tech. Co., Ltd.
# Description: common helpers for sentry_event_test shell test cases.
#
# Drives the full event-reporting path for one abnormal event end-to-end:
#
#   RA_mock (subscribe)  -->  xalarmd auto-enables kernel switch
#   -->  sentry_event_test.ko injects the event
#   -->  kernel sentry driver callback runs (key log in dmesg)
#   -->  sentry_msg_monitor reads /dev/sentry_msg_helper (sentry_msg_monitor.log)
#   -->  xalarmd broadcasts to RA_mock (xalarm.log)
#   -->  RA_mock killed  -->  xalarmd auto-disables kernel switch
#
# The auto-enable/disable is driven by RA_mock subscribing (via
# xalarm_register_event) to the alarm IDs hardcoded in RA_mock_delay.c
# (ALARM_REBOOT_EVENT and ALARM_OOM_EVENT; RA_mock takes no arguments): xalarmd
# receives the "register_events" JSON and calls
# set_sentry_reporter_proc(switch, "on");
# when RA_mock exits the socket closes and xalarmd calls
# set_sentry_reporter_proc(switch, "off"). See xalarm_events.py.
#
# dmesg checks target the KERNEL sentry driver's key logs (prefixed
# "[sentry][reporter]:"), NOT the test module's own "sentry_event_test:" logs.
#
# The msgid of the injected event must be the same in kernel and userspace: the
# msgid the kernel logs in dmesg for the injected event (kernel_msgid_pat) must
# be one of the msgids sentry_msg_monitor logs when it receives messages
# ("convert_smh_msg_to_str success, msgid is <msgid>"). Events reported in the
# meantime (e.g. frequent oom events) only add msgids on the userspace side and
# do not fail the check.
#
# panic and reboot events are NOT covered: they live in
# sentry_remote_reporter.ko and need cna/eid + a reachable peer, and eid cannot
# be configured outside a UB environment.

source "libs/expect.sh"
source "libs/log.sh"
source "libs/wait.sh"

RA_MOCK_DIR="test/RA_mock"
RA_MOCK_SRC="${RA_MOCK_DIR}/RA_mock_delay.c"
RA_MOCK_BIN="${RA_MOCK_DIR}/RA_mock"
RA_MOCK_LOG="test/RA_mock/RA_mock.log"

SENTRY_EVENT_TEST_DIR="test/sentry_event_test"
SENTRY_EVENT_TEST_KO="${SENTRY_EVENT_TEST_DIR}/sentry_event_test.ko"
SENTRY_TEST_PROC="/proc/sentry_test/test_event"
SENTRY_REPORTER_PROC="/proc/sentry_reporter"

XALARM_LOG="/var/log/sysSentry/xalarm.log"
SENTRY_MSG_MONITOR_LOG="/var/log/sysSentry/sentry_msg_monitor.log"

# how long to wait (seconds) for xalarmd to enable/disable the switch after
# RA_mock subscribe/unsubscribe
SWITCH_WAIT_INTERVAL=1
SWITCH_WAIT_COUNT=10

# Build RA_mock if the binary is not present.
# Returns 0 on success (or already built), non-zero on build failure.
function sentry_event_test_build_ra_mock() {
    if [ -x "${RA_MOCK_BIN}" ]; then
        return 0
    fi
    if [ ! -f /usr/include/xalarm/register_xalarm.h ]; then
        yum install libxalarm-devel -y >/dev/null 2>&1
    fi
    if ! gcc "${RA_MOCK_SRC}" -Wall -O2 -lxalarm -o "${RA_MOCK_BIN}" 2>&1; then
        log_error "build RA_mock failed (need libxalarm-devel?)"
        return 1
    fi
    return 0
}

# Build the sentry_event_test kernel module if the .ko is not present.
function sentry_event_test_build_ko() {
    local kernel_devel="kernel-devel-$(uname -r)"
    if [ -f "${SENTRY_EVENT_TEST_KO}" ]; then
        return 0
    fi
    if ! rpm -qa kernel-devel | grep -qF "${kernel_devel}"; then
        if ! yum install "${kernel_devel}" -y >/dev/null 2>&1; then
            log_warn "install ${kernel_devel} failed, try building anyway"
        fi
    fi
    cd "${SENTRY_EVENT_TEST_DIR}"
    if ! make 2>&1; then
        log_error "build sentry_event_test.ko failed (need kernel-devel?)"
        cd -
        return 1
    fi
    cd -
    return 0
}

# Ensure sentry_reporter.ko is loaded (the production module whose callbacks
# are exercised); no-op when it is already loaded or built-in. Returns 1
# without counting a failure when modprobe fails (e.g. the kernel has no
# sentry_reporter module), so the caller can end the test case.
function sentry_event_test_load_reporter() {
    if [ -d "${SENTRY_REPORTER_PROC}" ]; then
        return 0
    fi
    if ! modprobe sentry_reporter; then
        log_warn "modprobe sentry_reporter failed, the sentry_reporter driver is not available on this kernel, end the test"
        return 1
    fi
    if [ ! -d "${SENTRY_REPORTER_PROC}" ]; then
        ((++syssentry_expects_failed))
        log_error "modprobe sentry_reporter succeeded but ${SENTRY_REPORTER_PROC} is absent - $(get_file_line)"
        return 1
    fi
    return 0
}

# Load sentry_event_test.ko (rmmod first if already loaded).
function sentry_event_test_load_ko() {
    if [ ! -d "${SENTRY_REPORTER_PROC}" ]; then
        log_error "sentry_reporter not loaded and ${SENTRY_REPORTER_PROC} absent, skip insmod sentry_event_test.ko"
        return 1
    fi
    if lsmod | grep -q "^sentry_event_test "; then
        rmmod sentry_event_test 2>/dev/null
    fi
    insmod "${SENTRY_EVENT_TEST_KO}"
    return $?
}

# Unload sentry_event_test.ko.
function sentry_event_test_unload_ko() {
    if lsmod | grep -q "^sentry_event_test "; then
        rmmod sentry_event_test 2>/dev/null
    fi
}

# Start RA_mock without arguments, like the other test cases. It subscribes to
# the alarm event IDs hardcoded in RA_mock_delay.c, which makes xalarmd
# auto-enable the kernel switches. Output is appended to ${RA_MOCK_LOG}.
function sentry_event_test_start_ra_mock() {
    : > "${RA_MOCK_LOG}"
    "${RA_MOCK_BIN}" >> "${RA_MOCK_LOG}" 2>&1 &
    RA_MOCK_PID=$!
}

# Stop RA_mock (closes the socket -> xalarmd auto-disables the switches).
function sentry_event_test_stop_ra_mock() {
    if [ -n "${RA_MOCK_PID:-}" ]; then
        kill -9 "${RA_MOCK_PID}" 2>/dev/null
        wait "${RA_MOCK_PID}" 2>/dev/null
        RA_MOCK_PID=""
    fi
    kill -9 $(pgrep -f "RA_mock([[:space:]]|$)") 2>/dev/null
}

# Wait for a proc switch to reach the expected value ("on"/"off").
# $1 = switch name, $2 = expected value
function sentry_event_test_wait_switch() {
    local switch="$1"
    local expected="$2"
    local value
    for ((i = 0; i < SWITCH_WAIT_COUNT; i++)); do
        value=$(cat "${SENTRY_REPORTER_PROC}/${switch}" 2>/dev/null | xargs)
        if [ "${value}" = "${expected}" ]; then
            return 0
        fi
        sleep "${SWITCH_WAIT_INTERVAL}"
    done
    return 1
}

# Read a proc switch value (stripped).
# $1 = switch name
function sentry_event_test_read_switch() {
    local switch="$1"
    cat "${SENTRY_REPORTER_PROC}/${switch}" 2>/dev/null | xargs
}

# Check that dmesg contains a pattern from the KERNEL sentry driver (not the
# test module). The pattern should be a grep -E extended regex.
# $1 = pattern, $2 = failure message
function sentry_event_test_check_dmesg() {
    local pattern="$1"
    local msg="${2:-kernel dmesg pattern not found: ${pattern}}"
    if dmesg | grep -qE "${pattern}"; then
        return 0
    else
        ((++syssentry_expects_failed))
        log_error "${msg} - $(get_file_line)"
        return 1
    fi
}

# Check that a log file contains a pattern (grep -E extended regex).
# $1 = log file path, $2 = pattern, $3 = failure message
function sentry_event_test_check_log() {
    local log_file="$1"
    local pattern="$2"
    local msg="${3:-pattern not found in ${log_file}: ${pattern}}"
    if grep -qE "${pattern}" "${log_file}" 2>/dev/null; then
        return 0
    else
        ((++syssentry_expects_failed))
        log_error "${msg} - $(get_file_line)"
        return 1
    fi
}

# Print the msgid the kernel assigned to the injected event: the first capture
# group matched by $2 in a dmesg line logged after the test module's marker for
# the event. Prints nothing if no such line was logged.
# $1 = event name, $2 = extended regex with one capture group for the msgid
function sentry_event_test_get_kernel_msgid() {
    local event_name="$1"
    local pat="$2"
    local marker="sentry_event_test: === firing event '${event_name}' ==="
    local line
    local injected=0
    while read -r line; do
        if [ "${injected}" -eq 0 ]; then
            [[ "${line}" == *"${marker}"* ]] && injected=1
            continue
        fi
        if [[ "${line}" =~ ${pat} ]]; then
            echo "${BASH_REMATCH[1]}"
            return 0
        fi
    done < <(dmesg)
    return 1
}

# Print the msgids sentry_msg_monitor logged when receiving messages, one per
# line (sentry_msg_monitor.log "convert_smh_msg_to_str success, msgid is <msgid>").
function sentry_event_test_get_user_msgids() {
    local pat='convert_smh_msg_to_str success, msgid is ([0-9]+)'
    local line
    while read -r line; do
        if [[ "${line}" =~ ${pat} ]]; then
            echo "${BASH_REMATCH[1]}"
        fi
    done < "${SENTRY_MSG_MONITOR_LOG}"
}

# Check that the msgid of the injected event is the same in the kernel (dmesg)
# and in userspace (sentry_msg_monitor.log).
# $1 = event name, $2 = extended regex with one capture group for the kernel msgid
function sentry_event_test_check_msgid() {
    local event_name="$1"
    local msgid_pat="$2"
    local kernel_msgid user_msgids

    kernel_msgid=$(sentry_event_test_get_kernel_msgid "${event_name}" "${msgid_pat}")
    user_msgids=$(sentry_event_test_get_user_msgids | sort -u | xargs)

    if [ -z "${kernel_msgid}" ]; then
        ((++syssentry_expects_failed))
        log_error "kernel did not log the msgid of the injected ${event_name} event in dmesg - $(get_file_line)"
        return 1
    fi
    if [ -z "${user_msgids}" ]; then
        ((++syssentry_expects_failed))
        log_error "no msgid in ${SENTRY_MSG_MONITOR_LOG} for ${event_name} event - $(get_file_line)"
        return 1
    fi
    if [[ " ${user_msgids} " != *" ${kernel_msgid} "* ]]; then
        ((++syssentry_expects_failed))
        log_error "msgid mismatch for ${event_name} event, kernel: ${kernel_msgid}, userspace: [${user_msgids}] - $(get_file_line)"
        return 1
    fi
    return 0
}

# Common pre-test setup: clear dmesg + logs, build RA_mock and the test .ko,
# start xalarmd + sysSentry (so sentry_msg_monitor runs).
function sentry_event_test_pre() {
    dmesg -C
    : > "${XALARM_LOG}" 2>/dev/null
    : > "${SENTRY_MSG_MONITOR_LOG}" 2>/dev/null

    sentry_event_test_build_ra_mock
    expect_eq "$?" 0 "build RA_mock failed"

    sentry_event_test_build_ko
    expect_eq "$?" 0 "build sentry_event_test.ko failed"

    # start xalarmd (broadcasts events to RA_mock) and sysSentry (runs
    # sentry_msg_monitor which reads /dev/sentry_msg_helper and forwards)
    systemctl start xalarmd.socket xalarmd.service 2>/dev/null
    systemctl start sysSentry.socket sysSentry.service 2>/dev/null
    sleep 2
}

# Common post-test teardown: stop RA_mock, unload test module, clear dmesg.
function sentry_event_test_post() {
    sentry_event_test_stop_ra_mock
    sentry_event_test_unload_ko
}

# Run one full event test end-to-end (RA_mock subscribe -> auto-enable switch ->
# inject event -> verify kernel dmesg, msgid consistency (kernel vs userspace),
# sentry_msg_monitor.log and xalarm.log -> RA_mock exit -> auto-disable switch).
#
# Args:
#   $1 event_name        echo target (oom|poweroff); any other
#                        value prints a warning and the test is not run
#   $2 event_switch      proc switch name (oom|power_off)
#   $3 alarm_id           xalarm event ID to subscribe (1005|1003)
#   $4 kernel_dmesg_pat  kernel driver dmesg pattern (grep -E) on event fire
#                        (pass "" to skip the dmesg check)
#   $5 kernel_msgid_pat  extended regex matching the kernel dmesg line that
#                        carries the msgid of the injected event; its one
#                        capture group is the msgid
function sentry_event_test_run() {
    local event_name="$1"
    local event_switch="$2"
    local alarm_id="$3"
    local kernel_dmesg_pat="$4"
    local kernel_msgid_pat="$5"

    # clear log
    dmesg -C
    echo > ${SENTRY_MSG_MONITOR_LOG}
    echo > ${XALARM_LOG}

    if ! [[ "${event_name}" =~ ^(oom|poweroff)$ ]]; then
        log_warn "unsupported event_name '${event_name}', only oom and poweroff are tested, skip test"
        return 0
    fi

    # 1. start RA_mock -> xalarmd auto-enables the kernel switch
    sentry_event_test_start_ra_mock

    # wait for xalarmd to enable the switch via the subscription
    sentry_event_test_wait_switch "${event_switch}" "on"
    expect_eq "$?" 0 "RA_mock subscribe did not auto-enable ${event_switch} switch"
    local value
    value=$(sentry_event_test_read_switch "${event_switch}")
    expect_str_eq "${value}" "on" "${event_switch} switch is not on after subscribe"

    # 2. load the test module and fire the event
    sentry_event_test_load_ko
    expect_eq "$?" 0 "insmod sentry_event_test.ko failed"
    expect_true "[ -e ${SENTRY_TEST_PROC} ]" "test proc file not found"

    echo "${event_name}" > "${SENTRY_TEST_PROC}"

    # give the kernel driver + sentry_msg_monitor + xalarmd a moment to process
    sleep 2

    # 3. verify the KERNEL sentry driver logged the event (dmesg)
    if [ -n "${kernel_dmesg_pat}" ]; then
        sentry_event_test_check_dmesg "${kernel_dmesg_pat}" \
            "kernel sentry driver did not log ${event_name} event in dmesg"
    fi

    # 4. verify sentry_msg_monitor read + forwarded the event
    sentry_event_test_check_log "${SENTRY_MSG_MONITOR_LOG}" \
        "Send msg success: alarm_type: ${alarm_id}" \
        "sentry_msg_monitor did not forward ${event_name} (alarm_type ${alarm_id})"

    # 5. verify the msgid of the injected event is the same in the kernel
    #    (dmesg) and in userspace (sentry_msg_monitor.log)
    sentry_event_test_check_msgid "${event_name}" "${kernel_msgid_pat}"

    # 6. verify xalarmd broadcast the event to RA_mock
    sentry_event_test_check_log "${XALARM_LOG}" \
        "Broadcast msg success.*alarm_id: ${alarm_id}," \
        "xalarmd did not broadcast ${event_name} event (alarm_id ${alarm_id})"

    # 7. stop RA_mock -> xalarmd auto-disables the kernel switch
    sentry_event_test_stop_ra_mock

    sentry_event_test_wait_switch "${event_switch}" "off"
    expect_eq "$?" 0 "RA_mock exit did not auto-disable ${event_switch} switch"
    local value_after
    value_after=$(sentry_event_test_read_switch "${event_switch}")
    expect_str_eq "${value_after}" "off" \
        "${event_switch} switch is not off after RA_mock exit"

    # 8. check log -> no ERROR log
    expect_false "grep -E -- '- ERROR -' ${SENTRY_MSG_MONITOR_LOG}"
    expect_false "grep -E -- '- ERROR -' ${XALARM_LOG}"
}
