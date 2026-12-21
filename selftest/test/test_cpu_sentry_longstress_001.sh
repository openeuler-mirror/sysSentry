#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: long-term stability test
# Author: chuchengkai
# Create: 2024-07-29

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
    echo 1000000 > /sys/module/inspector_test/parameters/g_probability
    dmesg -c > /dev/null
}

function do_test() {
    test_cpu=1
    set_cpu_sentry_param "cpu_list" "${test_cpu}"
    # test.sh set timeout is 300s
    set_cpu_sentry_param "patrol_second" 280
    sentryctl start cpu_sentry
    expect_eq "$?" 0
    state="RUNNING"
    expect_cpu_sentry_task_status_eq "RUNNING"
    while [[ "${state}" == "RUNNING" ]]; do
        wait_cmd_ok "cat /sys/devices/system/cpu/cpu${test_cpu}/online |grep 0" 1 10
        expect_eq "$?" 0
        cpu_online "${test_cpu}"
        sleep 1
        state=$(sentryctl status cpu_sentry | awk '{print $2}')
        [[ "${sysSentry_expects_failed}" -ne 0 ]] && break
    done
    dmesg -T | grep -i 'call trace'
    expect_ne "$?" 0
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

