#!/bin/bash
# Copyright (c), 2026, Huawei Tech. Co., Ltd.
# Description: test the bmc power-off (acpi power notifier) reporting path.
#
# Exercises the acpi_power_notifier_callback() ACPI-power-notifier callback via
# the sentry_event_test kernel module. This is the BMC下电 (BMC power-off)
# event. The callback hardcodes ack=true, so it BLOCKS up to ~reboot_timeout_ms
# waiting for a userspace ack -- sentry_msg_monitor reads /dev/sentry_msg_helper
# and acks. RA_mock subscribes to ALARM_REBOOT_EVENT (1003), which makes xalarmd
# auto-enable the /proc/sentry_reporter/power_off switch; when RA_mock exits the
# switch is auto-disabled.
#
# Create: 2026-11-21

source "libs/lib.sh"
source "libs/expect.sh"
source "test/sentry_event_test/sentry_event_test_lib.sh"

set +e

function pre_test() {
    sentry_event_test_pre
}

function do_test() {
    sentry_event_test_load_reporter
    if [ $? -ne 0 ]; then
        return 0
    fi

    # args: event_name event_switch alarm_id kernel_dmesg_pattern kernel_msgid_pattern
    sentry_event_test_run \
        "poweroff" \
        "power_off" \
        1003 \
        '\[sentry\]\[reporter\]: send sentry reboot message' \
        '\[sentry\]\[message_helper\]: smh_message_send:\ ([0-9]+)\ start'
}

function post_test() {
    sentry_event_test_post
}

run_testcase
