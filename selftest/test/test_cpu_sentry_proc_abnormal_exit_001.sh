#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test process abnormal exit
# Author: chuchengkai
# Create: 2024-09-05

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    test_with_sig 2 "FAILED. config may be incorrect or the command may be invalid/killed!"
    test_with_sig 15 "FAILED. config may be incorrect or the command may be invalid/killed!"
    test_with_sig 9
}

function test_with_sig() {
    local sig="$1"
    local msg="$2"
    sentryctl start cpu_sentry
    expect_eq "$?" 0

    wait_cmd_ok "ps -ef | grep 'cpu_sentry' | grep -v 'grep'" 1 6
    wait_cmd_ok "ps -ef | grep 'cat-cli' | grep -v 'grep'" 1 6

    expect_cpu_sentry_task_status_eq "RUNNING"

    kill -"${sig}" "$(pgrep cpu_sentry)"
    wait_cmd_ok "sentryctl get_result cpu_sentry | grep 'error_msg' | grep '\"${msg}\"'" 1 5
    expect_eq "$?" 0 "check result failed"

    wait_cmd_nok "ps -ef | grep 'cpu_sentry' | grep -v 'grep'" 1 6
    wait_cmd_nok "ps -ef | grep 'cat-cli' | grep -v 'grep'" 1 6
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

