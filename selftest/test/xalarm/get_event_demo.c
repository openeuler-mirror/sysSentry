/*
 * Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
 * Description: receive alarms with xalarm_get_event and print each message
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xalarm/register_xalarm.h>

#define MAX_EVENT_NUM 16

int main(int argc, char **argv)
{
    struct alarm_msg msg;
    struct alarm_register *register_info = NULL;
    struct alarm_subscription_info id_filter = {0};
    int event_num = 0;
    int i;

    if (argc < 2) {
        fprintf(stderr, "usage: %s <alarm_id> [alarm_id ...]\n", argv[0]);
        return -1;
    }

    for (i = 1; i < argc && event_num < MAX_EVENT_NUM; i++) {
        id_filter.id_list[event_num] = atoi(argv[i]);
        event_num++;
    }
    id_filter.len = event_num;

    if (xalarm_register_event(&register_info, id_filter) < 0) {
        printf("get_event_demo register failed\n");
        return -1;
    }
    printf("get_event_demo registered\n");
    fflush(stdout);

    while (1) {
        memset(&msg, 0, sizeof(msg));
        if (xalarm_get_event(&msg, register_info) < 0) {
            printf("get_event_demo failed to get msg\n");
            fflush(stdout);
            break;
        }
        printf("get_event_demo: [alarmid:%d] [msg_len:%zu] [msg:%s]\n",
            msg.usAlarmId, strlen(msg.pucParas), msg.pucParas);
        fflush(stdout);
    }

    xalarm_unregister_event(&register_info);
    return -1;
}
