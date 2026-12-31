#!/bin/bash
# Copyright (c), 2023-2026, Huawei Tech. Co., Ltd.
# Description:

source "libs/wait.sh"
source "libs/expect.sh"

DEFAULT_PATROL_SECOND=60
DEFAULT_CPU_UTILITY=100
DEFAULT_PATROL_TIMES=1


function pre_cpu_sentry() {
    [ ! -f /etc/sysSentry/plugins/cpu_sentry.ini ] && yum install cpu_sentry -y

    cp /etc/sysSentry/plugins/cpu_sentry.ini /etc/sysSentry/plugins/cpu_sentry.ini_bak

    cpu_num=$(nproc)
    expect_ge "${cpu_num}" 4 "check cpu number, the number in the test environment must be greater than 4"


    systemctl start xalarmd.socket xalarmd.service
    systemctl start sysSentry.socket sysSentry.service
    sleep 2

    expect_service_status_eq xalarmd active
    expect_service_status_eq sysSentry active

    pre_cpu_sentry_ko
    expect_eq "$?" 0 "insmod inspector_test.ko failed"

    echo 0 > /sys/module/inspector_test/parameters/g_probability
    expect_eq "$?" 0 "set /sys/module/inspector_test/parameters/g_probability failed"
}

function clean_cpu_sentry() {
    mv /etc/sysSentry/plugins/cpu_sentry.ini_bak /etc/sysSentry/plugins/cpu_sentry.ini -f
    # online cpu
    cpu_num=$(ls /sys/devices/system/cpu/ | grep -oP 'cpu\d+' | wc -l)
    for ((i=1; i<cpu_num; i++))
    do
        cpu_status=$(cat /sys/devices/system/cpu/cpu$i/online)
        if [ ${cpu_status} -eq 0 ]; then
            echo 1 > /sys/devices/system/cpu/cpu$i/online
        fi
    done

    systemctl stop sysSentry.socket sysSentry.service 2>/dev/null
    systemctl stop xalarmd.socket xalarmd.service 2>/dev/null

    rm_cpu_sentry_ko
}

function check_cpu_offline() {
    local cpu_list="$1"
    IFS="," read -ra addr <<< "${cpu_list}"
    for cpu in "${addr[@]}"; do
        echo "${cpu}" | grep "-"
        if [[ "$?" -eq 0 ]]; then
            cpu=$(echo "${cpu}" | sed 's/-/ /')
            for cpu_2 in $(eval seq "${cpu}"); do
                status=$(cat /sys/devices/system/cpu/cpu"${cpu_2}"/online)
                expect_eq "${status}" 0 "cpu ${cpu} status is offline"
            done
        else
            status=$(cat /sys/devices/system/cpu/cpu"${cpu}"/online)
            expect_eq "${status}" 0 "cpu ${cpu} status is offline"
        fi
    done
}

function cpu_online() {
    local cpu_list="$1"
    IFS=","read-raaddr<<<"${cpu_list}"
    for cpu in "${addr[@]}"; do
        echo "${cpu}" |grep "-"
        if [[ "$?" -eq 0 ]]; then
            cpu=$(echo "${cpu}" | sed 's/-/ /')
            for cpu_2 in $(eval seq "${cpu}"); do
                echo 1 > /sys/devices/system/cpu/cpu"${cpu_2}"/online
                expect_eq "$?" 0 "cpu ${cpu} online"
            done
        else
            echo 1 > /sys/devices/system/cpu/cpu"${cpu}"/online
            expect_eq "$?" 0 "cpu ${cpu} online"
        fi
    done
}

function pre_cpu_sentry_ko() {
    modprobe cpu_inspect || return 1
    if [[ ! -e test/inspector_test/inspector_test.ko ]]; then
        local kernel_devel="kernel-devel-$(uname -r)"
        if ! rpm -qa kernel-devel | grep -qF "${kernel_devel}"; then
            if ! yum install "${kernel_devel}" -y >/dev/null 2>&1; then
                return 1
            fi
        fi
        cd test/inspector_test/
        make || return 1
        cd -
    fi
    if lsmod | grep -q "^inspector_test"; then
        rmmod inspector_test || return 1
    fi
    insmod test/inspector_test/inspector_test.ko || return 1
}

function rm_cpu_sentry_ko() {
    rmmod inspector_test
    rmmod cpu_inspect
}

function set_cpu_sentry_param() {
    local param_name="$1"
    local value="$2"
    sed -i "s/${param_name} = .*/${param_name} = ${value}/g" /etc/sysSentry/plugins/cpu_sentry.ini
}

function expect_cpu_sentry_task_status_eq() {
    local task_name="cpu_sentry"
    local expect_status="$1"
    expect_task_status_eq "${task_name}" "${expect_status}"
}

