#!/bin/bash
# Copyright (C), 2024-2025, Huawei Tech. Co., Ltd.
# Description: concurrent cpu_sentry is not supported
# Author: chuchengkai
# Create: 2024-07-29

source "libs/lib.sh"
source "libs/cpu_sentry_lib.sh"

function pre_test() {
    pre_cpu_sentry
}

function do_test() {
    sentryctl start cpu_sentry
    expect_eq "$?" 0
    expect_cpu_sentry_task_status_eq "RUNNING"
    # cpu_sentry已经在运行，重复启动会失败，sentryctl退出码为-1
    info=$(sentryctl start cpu_sentry)
    expect_eq "$?" 255
    echo "${info}" | grep "task is running, please wait"
    expect_eq "$?" 0
    # 'cat-cli' cmd can not be concurrently executed
    info=$(cat-cli -m 0x0001 --cpulist 0 --patrol_second 60)
    expect_ne "$?" 0
    echo "${info}" |grep "AN cpu patrol instance is already running"
    expect_eq "$?" 0
    # the kernel interface can not be invoked concurrently
    echo 1 > /sys/devices/system/cpu/cpuinspect/start_patrol
    expect_ne "$?" 0

    sentryctl stop cpu_sentry
    # cpu_sentry信号处理函数中直接raise异常，不属于正常退出
    expect_cpu_sentry_task_status_eq "NONZERO_EXITED"
}

function post_test() {
    clean_cpu_sentry
}

run_testcase

