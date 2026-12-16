#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test cat-cli cmd --cpu_utility param
# Author: chuchengkai
# Create: 2024-07-19

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    valid_list=("1" "100" "50")
    invalid_list=("0", "101" "-1" "1.1" "abcd" "#$%" "")
    # check valid value for --cpu_utility
    for arg in "${valid_list[@]}"; do
        cat-cli -m 0x0001 --cpulist 0 --patrol_second 1 --cpu_utility "${arg}"
        expect_eq "$?" 0 "valid arg ${arg} test fail"

        cat-cli -m 0x0001 --cpulist 0 --patrol_second 1 -u "${arg}"
        expect_eq "$?" 0 "valid arg ${arg} test fail"
    done

    # check invalid value for --cpu_utility
    for arg in "${invalid_list[@]}"; do
        cat-cli -m 0x0001 --cpulist 0 --patrol_second 1 --cpu_utility "${arg}"
        expect_ne "$?" 0 "invalid arg ${arg} test fail"

        cat-cli -m 0x0001 --cpulist 0 --patrol_second 1 -u "${arg}"
        expect_ne "$?" 0 "invalid arg ${arg} test fail"
    done

    # --cpu_utility not set
    cat-cli -m 0x0001 -l 0 -t 1
    expect_eq "$?" 0 "not set --cpu_utility, test failed"
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

