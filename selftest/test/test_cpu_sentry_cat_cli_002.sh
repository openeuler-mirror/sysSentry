#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test cat-cli cmd --cpulist param
# Author: chuchengkai
# Create: 2024-07-19

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    valid_list=("1" "1,3" "1-3")
    invalid_list=("9999", "1;2" "1.1" "abcd" "#$%" "")
    # check valid value for --cpulist
    for arg in "${valid_list[@]}"; do
        cat-cli -m 0x0001 -l "${arg}" --patrol_second 1
        expect_eq "$?" 0 "valid arg ${arg} test fail"

        cat-cli -m 0x0001 --cpulist "${arg}" --patrol_second 1
        expect_eq "$?" 0 "valid arg ${arg} test fail"
    done

    # check invalid value for --cpulist
    for arg in "${invalid_list[@]}"; do
        cat-cli -m 0x0001 -l "${arg}" --patrol_second 1
        expect_ne "$?" 0 "invalid arg ${arg} test fail"

        cat-cli -m 0x0001 --cpulist "${arg}" --patrol_second 1
        expect_ne "$?" 0 "invalid arg ${arg} test fail"
    done

    # --cpulist not set
    cat-cli -m 0x0001 --patrol_second 1
    expect_ne "$?" 0 "not set --cpulist, test failed"
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

