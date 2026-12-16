#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test cat-cli cmd --patrol_second param
# Author: chuchengkai
# Create: 2024-07-19

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    valid_list=("1" "100" "2147483647")
    invalid_list=("0", "2147483648" "-1" "1.1" "abcd" "#$%" "")
    # check valid value for --patrol_second
    for arg in "${valid_list[@]}"; do
        timeout 0.5 cat-cli -m 0x0001 --cpulist 0 -t "${arg}"
        expect_eq "$?" 124 "valid arg ${arg} test fail"

        timeout 0.5 cat-cli -m 0x0001 --cpulist 0 --patrol_second "${arg}"
        expect_eq "$?" 124 "valid arg ${arg} test fail"
    done

    # check invalid value for --patrol_second
    for arg in "${invalid_list[@]}"; do
        cat-cli -m 0x0001 --cpulist 0 -t "${arg}"
        expect_ne "$?" 0 "invalid arg ${arg} test fail"

        cat-cli -m 0x0001 --cpulist 0 --patrol_second "${arg}"
        expect_ne "$?" 0 "invalid arg ${arg} test fail"
    done

    # --patrol_second not set
    cat-cli -m 0x0001 -l 1
    expect_ne "$?" 0 "not set --patrol_second, test failed"
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

