/*
 * Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
 * Description: check that xalarm_get_event delivers terminated messages and drops others
 */
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include <xalarm/register_xalarm.h>

#define ALARM_ID 1001

static int get_event_with_frame(const struct alarm_info *info, struct alarm_msg *msg)
{
    struct alarm_register register_info;
    int sv[2];
    int delivered;

    memset(&register_info, 0, sizeof(register_info));
    register_info.alarm_enable_bitmap[ALARM_ID - MIN_ALARM_ID] = 1;
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) {
        return -1;
    }
    register_info.register_fd = sv[0];
    if (write(sv[1], info, sizeof(*info)) != (ssize_t)sizeof(*info)) {
        return -1;
    }
    close(sv[1]);

    memset(msg, 0, sizeof(*msg));
    delivered = xalarm_get_event(msg, &register_info) == 0 ? 1 : 0;
    if (register_info.register_fd >= 0) {
        close(register_info.register_fd);
    }
    return delivered;
}

int main(void)
{
    struct alarm_info info;
    struct alarm_msg msg;
    int ret;

    memset(&info, 0, sizeof(info));
    info.usAlarmId = ALARM_ID;
    memcpy(info.pucParas, "terminated message", strlen("terminated message"));
    ret = get_event_with_frame(&info, &msg);
    if (ret != 1 || strcmp(msg.pucParas, "terminated message") != 0) {
        printf("get_event_check: terminated message is not delivered, ret is %d\n", ret);
        return 1;
    }

    memset(info.pucParas, 'a', ALARM_INFO_MAX_PARAS_LEN - 1);
    ret = get_event_with_frame(&info, &msg);
    if (ret != 1 || strlen(msg.pucParas) != ALARM_INFO_MAX_PARAS_LEN - 1) {
        printf("get_event_check: message of 8191 bytes is not delivered, ret is %d\n", ret);
        return 1;
    }

    memset(info.pucParas, 'x', ALARM_INFO_MAX_PARAS_LEN);
    ret = get_event_with_frame(&info, &msg);
    if (ret != 0) {
        printf("get_event_check: message without null terminator is not dropped, ret is %d\n", ret);
        return 1;
    }

    printf("get_event_check: pass\n");
    return 0;
}
