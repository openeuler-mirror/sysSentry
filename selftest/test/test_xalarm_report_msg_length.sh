#!/bin/bash
# Copyright (c), 2026, Huawei Tech. Co., Ltd.

source "libs/expect.sh"
source "libs/lib.sh"
source "libs/wait.sh"
source "libs/shopt.sh"
set +e

XALARM_LOG="/var/log/sysSentry/xalarm.log"
DEMO_PID=""

function pre_test() {
    [ ! -f /usr/include/xalarm/register_xalarm.h ] && yum install libxalarm-devel -y

    rm -rf ./checklog test/xalarm/send_demo test/xalarm/get_event_demo test/xalarm/get_event_check
    gcc test/xalarm/send_demo.c -o test/xalarm/send_demo -lxalarm
    expect_eq $? 0 "build send_demo"
    gcc -Wall -Werror test/xalarm/get_event_demo.c -o test/xalarm/get_event_demo -lxalarm
    expect_eq $? 0 "build get_event_demo"
    gcc -Wall -Werror test/xalarm/get_event_check.c -o test/xalarm/get_event_check -lxalarm
    expect_eq $? 0 "build get_event_check"
    systemctl stop xalarmd.socket xalarmd.service
    sleep 1
    systemctl start xalarmd.socket xalarmd.service
    for i in $(seq 1 10); do
        if [ "$(systemctl is-active xalarmd.service)" = "active" ]; then
            break
        fi
        sleep 1
    done
    sleep 1
}

function send_frame_without_terminator() {
    python3 - "$1" "$2" <<'EOF'
import socket
import struct
import sys
import time

alarm_id = int(sys.argv[1])
payload = sys.argv[2].encode("utf-8")
frame = struct.pack("@HBBll8192s", alarm_id, 2, 1, int(time.time()), 0, payload)
socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(frame, "/var/run/xalarm/report")
EOF
}

function do_test() {
    local ascii_max cn_max no_term

    ascii_max=$(printf 'a%.0s' $(seq 1 8191))
    cn_max=$(printf '内%.0s' $(seq 1 2730))
    no_term="no-term:$(printf 'b%.0s' $(seq 1 8184))"

    ./test/xalarm/get_event_demo 1001 >> checklog 2>&1 &
    DEMO_PID=$!
    wait_cmd_ok "grep -q 'get_event_demo registered' ./checklog" 1 5
    expect_eq $? 0 "subscriber registered"
    sleep 1

    ./test/xalarm/send_demo 1001 2 1 "$ascii_max" >> checklog 2>&1
    wait_cmd_ok "grep -qF '[alarmid:1001] [msg_len:8191] [msg:${ascii_max}]' ./checklog" 1 5
    expect_eq $? 0 "ascii message of 8191 bytes is delivered intact"

    ./test/xalarm/send_demo 1001 2 1 "$cn_max" >> checklog 2>&1
    wait_cmd_ok "grep -qF '[alarmid:1001] [msg_len:8190] [msg:${cn_max}]' ./checklog" 1 5
    expect_eq $? 0 "chinese message of 8190 bytes is delivered intact"

    ./test/xalarm/send_demo 1001 2 1 "${ascii_max}a" >> checklog 2>&1
    ./test/xalarm/send_demo 1001 2 1 "${cn_max}内" >> checklog 2>&1
    expect_eq "$(grep -c 'xalarm_Report: alarm info invalid' ./checklog)" 2 \
        "ascii message of 8192 bytes and chinese message of 8193 bytes are rejected"

    echo > "$XALARM_LOG"
    send_frame_without_terminator 1001 "$no_term"
    wait_cmd_ok "grep -q 'without null-terminated alarm msg, alarm_id: 1001' $XALARM_LOG" 1 5
    expect_eq $? 0 "xalarmd drops the message without terminating null"
    sleep 2
    expect_eq "$(grep -c 'get_event_demo: \[alarmid:1001\]' ./checklog)" 2 \
        "message without terminating null is not broadcast"

    ./test/xalarm/get_event_check >> checklog 2>&1
    expect_eq $? 0 "xalarm_get_event delivers terminated messages and drops the one without terminating null"
}

function post_test() {
    [ -n "$DEMO_PID" ] && kill -9 "$DEMO_PID" 2>/dev/null
    systemctl stop xalarmd.socket xalarmd.service
    sleep 1
    cut -c1-200 ./checklog 2>/dev/null
    rm -rf ./checklog test/xalarm/send_demo test/xalarm/get_event_demo test/xalarm/get_event_check
    systemctl stop xalarmd.socket xalarmd.service
    sleep 1
}

run_testcase
