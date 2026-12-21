#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: test cat-cli cmd --patrol_module param
# Author: chuchengkai
# Create: 2024-07-19

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    valid_list=("0x0001")
    invalid_list=("0x0000", "0x0002" "1234" "1.1" "abcd" "#$%" "")
    # check valid value for --patrol_module
    for arg in "${valid_list[@]}"; do
        cat-cli -m "${arg}" --cpulist 0 --patrol_second 1
        expect_eq "$?" 0 "valid arg ${arg} test fail"

        cat-cli --patrol_module "${arg}" --cpulist 0 --patrol_second 1
        expect_eq "$?" 0 "valid arg ${arg} test fail"
    done

    # check invalid value for --patrol_module
    for arg in "${invalid_list[@]}"; do
        cat-cli -m "${arg}" --cpulist 0 --patrol_second 1
        expect_ne "$?" 0 "invalid arg ${arg} test fail"

        cat-cli --patrol_module "${arg}" --cpulist 0 --patrol_second 1
        expect_ne "$?" 0 "invalid arg ${arg} test fail"
    done

    # --patrol_module not set
    cat-cli -l 0 --patrol_second 1
    expect_ne "$?" 0 "not set --patrol_module, test failed"
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

