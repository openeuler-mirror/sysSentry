#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test cpu_list param 
# Author: chuchengkai
# Create: 2024-07-22

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    valid_list=("1" "1,3" "1-3")
    invalid_list=("9999", "1;2" "1.1" "abcd" "#$%" "")
    # check valid value for cpu_list
    for arg in "${valid_list[@]}"; do
        set_cpu_sentry_param "cpu_list" "${arg}"
        
        sentryctl start cpu_sentry
        expect_eq "$?" 0 "valid arg ${arg} test fail, start task failed"
        
        wait_cmd_ok "ps -ef | grep -w 'cat-cli' | grep '\-l ${arg}'" 1 5
        expect_eq "$?" 0 "valid arg ${arg} test fail, check cat-cli exist failed"

        expect_cpu_sentry_task_status_eq "RUNNING" "valid arg ${arg} test fail, task status should be running, but it's not"
        
        sentryctl stop cpu_sentry
        expect_eq "$?" 0 "valid arg ${arg} test fail, stop task failed"
        
        wait_cmd_nok "ps -ef | grep -w 'cat-cli' | grep -v 'grep'" 1 5
        expect_eq "$?" 0 "valid arg ${arg} test fail, check cat-cli do not exist failed"
    done

    # check invalid value for cpu_test
    for arg in "${invalid_list[@]}"; do
        set_cpu_sentry_param "cpu_list" "${arg}"
        sentryctl start cpu_sentry
        expect_eq "$?" 0
        
        wait_cmd_nok "ps -ef | grep -w 'cat-cli' | grep -v 'grep'" 1 5
        expect_eq "$?" 0 "invalid arg ${arg} test fail, check cat-cli process"

        wait_cmd_nok "ps -ef | grep -w 'cpu_sentry' | grep -v 'grep'" 1 5
        expect_eq "$?" 0 "invalid arg ${arg} test fail, check cp_sentry process"
    done

    # cpu_list do not set
    sed -i "s/cpu_list = .*//g" /etc/sysSentry/plugins/cpu_sentry.ini
    sentryctl start cpu_sentry
    expect_eq "$?" 0

    expect_cpu_sentry_task_status_eq "RUNNING" "cpu_list test failed, don't set it in cpu_sentry.ini"

    sentryctl stop cpu_sentry
    expect_eq "$?" 0
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

