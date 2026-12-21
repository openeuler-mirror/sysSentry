#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test time jump
# Author: chuchengkai
# Create: 2024-07-22

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    test_time=10
    set_cpu_sentry_param "patrol_second" "${test_time}"
    sentryctl start cpu_sentry
    expect_eq "$?" 0
    expect_cpu_sentry_task_status_eq "RUNNING"
    # time jump after 1000min
    date -s "1000 minute"
    expect_cpu_sentry_task_status_eq "RUNNING" "after the time changes for 1000min, check status failed"
    wait_cmd_ok "ps -ef | grep -w 'cat-cli' | grep -v 'grep'" 1 5
    expect_eq "$?" 0 "after the time changes for 1000min, check cat-cli failed"
    # time recovery
    hwclock -s
    expect_cpu_sentry_task_status_eq "RUNNING" "after the time is restored, check status failed"
    wait_cmd_ok "ps -ef | grep -w 'cat-cli' | grep -v 'grep'" 1 5
    expect_eq "$?" 0 "after the time is restored, check cat-cli failed"
    # the run time of the task is not affected
    sleep ${test_time}
    expect_cpu_sentry_task_status_eq "EXITED"
    wait_cmd_nok "ps -ef | grep -w 'cat-cli' | grep -v 'grep'" 1 5
    expect_eq "$?" 0 "after sleeping, task is not complete" 
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

