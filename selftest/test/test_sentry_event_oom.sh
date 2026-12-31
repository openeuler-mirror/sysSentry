#!/bin/bash
# Copyright (c), 2026, Huawei Tech. Co., Ltd.
# Description: test the oom abnormal-event reporting path of sentry_reporter.
#
# Exercises the lowmem_notifier_callback() reclaim-notifier callback via the
# sentry_event_test kernel module. OOM is a non-blocking, async (ack=false)
# local event. RA_mock subscribes to ALARM_OOM_EVENT (1005), which makes
# xalarmd auto-enable the /proc/sentry_reporter/oom switch; when RA_mock exits
# the switch is auto-disabled.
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
        "oom" \
        "oom" \
        1005 \
        '\[sentry\]\[reporter\]: got lowmem message' \
        '\[sentry\]\[reporter\]: got lowmem message\..*msgid=([0-9]+)'
}

function post_test() {
    sentry_event_test_post
}

run_testcase
