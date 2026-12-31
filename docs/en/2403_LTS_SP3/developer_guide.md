# Secondary Development Guide

As an inspection task management framework, sysSentry can manage both provided plugins and user-developed plugins. To develop a new plugin and manage it through the sysSentry framework, the following are needed:

1. Writing the plugin management configuration file
2. Completing plugin function development

This document describes how to use the external interfaces provided by sysSentry to develop new plugins.

## Plugin Management Configuration File

New plugins developed by users can be managed using sysSentry. To do so, a corresponding configuration file must be added for the new plugin. This file should be placed in the `/etc/sysSentry/tasks/` directory and named `[Plugin_name].mod`. The plugin name can only contain letters, digits, and underscores. All configuration items must be written under the `[common]` section. Assuming that the plugin name is `test`, the following describes the configuration examples for the oneshot and period task types.

Configuration example for the oneshot type task:

```shell
[root@openEuler ~]# cat /etc/sysSentry/tasks/test.mod
[common]
enabled=yes                         # Mandatory. Specifies whether to load the plugin.
task_start=/usr/bin/test            # Mandatory. Plugin startup command.
task_stop=pkill -f /usr/bin/test    # Mandatory. Plugin stop command.
type=oneshot                        # Mandatory. Plugin task type.
onstart=yes                         # Optional. The plugin starts automatically when the sysSentry service starts.
```

Configuration example for the period type task:

```shell
[root@openEuler ~]# cat /etc/sysSentry/tasks/test.mod
[common]
enabled=yes                         # Mandatory. Specifies whether to load the plugin.
task_start=/usr/bin/test            # Mandatory. Plugin startup command.
task_stop=kill $pid                 # Mandatory. Plugin stop command.
type=period                         # Mandatory. Plugin task type.
interval=10                         # Optional. Periodic execution interval (valid only for the period type).
heartbeat_interval=120              # Optional. Heartbeat detection interval.
onstart=yes                         # Optional. The plugin starts automatically when the sysSentry service starts.
```

### Configuration Item Description

The details of each configuration item are as follows:

| Configuration Item | Mandatory | Value Range | Default Value (when the configuration is invalid) | Description |
| --- | --- | --- | --- | --- |
| enabled | Mandatory | "yes" or "no" | None (the configuration file fails to load if it is missing or invalid) | Controls whether to load the plugin. When set to "yes", the plugin is loaded and enabled; when set to "no", the plugin is loaded but disabled. If this configuration item is missing or its value is invalid, the entire configuration file fails to load. |
| type | Mandatory | "oneshot" or "period" | None (the configuration file fails to load if it is missing or invalid) | Plugin task type. "oneshot" indicates a one-time task that exits after being executed once; "period" indicates a periodic task that is repeatedly executed at a fixed interval. If this configuration item is missing or its value is invalid, the entire configuration file fails to load. |
| task_start | Mandatory | String (executable command path) | None (the configuration file fails to load if it is missing) | Plugin start command, which must be an executable file path or command. `sysSentry` executes the command through `subprocess.Popen`. |
| task_stop | Mandatory | String (stop command) | None (the configuration file fails to load if it is missing) | Plugin stop command. `$pid` is supported as a placeholder and is replaced with the actual PID of the plugin process at runtime. |
| task_pre | Optional | String (command) | None (no pre-command is executed) | Command executed before the plugin starts. Multiple commands are separated by semicolons (;) and executed in sequence. If any command fails (produces stderr output), the plugin does not start. |
| task_post | Optional | String (command) | None (no post-command is executed) | Command executed after the plugin stops. Multiple commands are separated by semicolons (;) and executed in sequence. If a command fails, only a warning log is recorded and the plugin stop process is not affected. |
| interval | Optional (only valid for the period type) | Positive integer (seconds) | 3 (uses the global configuration value in `inspect.conf`) | Periodic execution interval, in seconds. Valid only for period-type tasks. If it is missing, the global Interval configuration in `/etc/sysSentry/inspect.conf` (default: 3 seconds) is used. If it is configured as a non-integer or a value less than or equal to 0, the global default value is also used. <br>Note: The interval is not strictly enforced and may be longer than expected. |
| heartbeat_interval | Optional | Positive integer (seconds), minimum valid value is 60 | -1 (heartbeat detection disabled) | Heartbeat detection interval, in seconds. After configuration, the plugin must send heartbeat messages through the heartbeat socket. If no heartbeat is received beyond this interval, the plugin is marked as failed and terminated by sending a SIGTERM signal. If it is configured as a non-integer or a value less than or equal to 0, heartbeat detection is disabled (value -1). If the configured value is greater than 0 but less than 60, it is forcibly adjusted to 60. <br>Note: The heartbeat_interval is not strictly enforced and may be longer than expected. |
| onstart | Optional | "yes" or "no" | oneshot type: no (does not start with the service); period type: yes (starts with the service) | Controls whether the plugin starts automatically when the `sysSentry` service starts. For the oneshot type, only "yes" takes effect and other values are treated as not starting automatically. For the period type, only "no" does not take effect and other values are treated as starting automatically. |
| env_file | Optional | String (file path) | "" (empty string, no environment variables are loaded) | Plugin environment variable file path. The file must exist, be a regular file, and be readable, in the `KEY=VALUE` format (lines starting with `#` are comments, and values can be wrapped in double quotes). If the path does not exist, is not a regular file, or is not readable, the configuration value falls back to an empty string. |
| conflict | Optional | "up", "down", or "kill" | "up" | Conflict detection policy that controls how to handle the situation when the process corresponding to the `task_start` command is already running. "up": no conflict check is performed and the plugin starts directly (default behavior). "down": the startup is rejected if a conflict is detected. "kill": the already running process is terminated first and then started. If it is missing or its value is invalid, the default is "up". <br>Note: Conflict detection performs an item-by-item full comparison of the argv obtained by shell word-splitting of `task_start` with `/proc/<pid>/cmdline` (the command and all parameters must be exactly the same, no more and no less). It does not perform substring fuzzy matching and does not ignore extra parameters. |
| alarm_id | Optional | Integer, 1001 to 1128 | None (alarm function disabled) | Alarm ID, used to associate with the xalarmd alarm service. The value must be in the range 1001 to 1128, and an already occupied ID cannot be reused. If it is missing or its value is invalid, the alarm function is disabled. |
| alarm_clear_time | Optional | Non-negative integer (seconds) | 15 (seconds) | Alarm aging and cleanup time, in seconds. Alarm events older than this time are removed from the alarm list. It takes effect only when `alarm_id` is valid. If it is missing or its value is invalid (negative or non-integer), the default is 15 seconds. |

**Note:**

> 1. If a mandatory configuration item (enabled, type, task_start, task_stop) is missing or its value is invalid, the entire configuration file fails to load and the plugin is not managed.
> 2. The `type` field does not support dynamic modification. When the configuration is reloaded through `sentryctl reload`, if the type value changes, the reload fails.
> 3. A failed `task_pre` command prevents the plugin from starting; a failed `task_post` command only records a warning log and does not prevent the plugin from stopping.

## Plugin Function Development

### Plugin Usage Restrictions

New plugins developed by users must meet the following requirements:

1. There is no restriction on the plugin development language. However, Python or C language is recommended. Currently, sysSentry offers secondary development interfaces exclusively for Python and C.
2. All plugins must be executable files.
3. All plugins must contain a stop command. Running the command can accurately stop the plugin task without affecting the running of other programs in the system.

### (Optional) Obtaining Collected Data

To use the sentryCollector collection service to obtain system data, see [Interconnecting with the sentryCollector Collection Service](#interconnecting-with-the-sentrycollector-collection-service).

### Reporting Plugin Event Alarms

You can use the alarm reporting interface to report plugin alarm information to the xalarmd service and use the get_alarm interface to view the alarm content.

```shell
[root@openEuler ~]# sentryctl get_alarm <Plugin_name>
```

sysSentry provides external interfaces for both Python and C languages.

#### Restrictions on Alarm Reporting

1. Alarm reporting only supports 128 alarm IDs ranging from 1001 to 1128. The detailed alarm ID constants are as follows:

    | Constant | Value | Description |
    | --- | --- | --- |
    | MEMORY_ALARM_ID | 1001 | Alarm ID for memory inspection |
    | SLOW_IO_ALARM_ID | 1002 | Alarm event ID for slow I/O |
    | ALARM_REBOOT_EVENT | 1003 | Alarm ID for BMC power-off event |
    | ALARM_REBOOT_ACK_EVENT | 1004 | Alarm ID for BMC power-off ACK event |
    | ALARM_OOM_EVENT | 1005 | Alarm ID for OOM event |
    | ALARM_OOM_ACK_EVENT | 1006 | Alarm ID for OOM ACK event |
    | ALARM_PANIC_EVENT | 1007 | Alarm ID for panic event |
    | ALARM_PANIC_ACK_EVENT | 1008 | Alarm ID for panic ACK event |
    | ALARM_KERNEL_REBOOT_EVENT | 1009 | Alarm ID for kernel reboot event |
    | ALARM_KERNEL_REBOOT_ACK_EVENT | 1010 | Alarm ID for kernel reboot ACK event |
    | ALARM_UBUS_MEM_EVENT | 1013 | Alarm ID for UB memory fault event |
    | ALARM_RAS_SENTRY_EVENT | 1015 | Alarm ID for BMC RAS alarm event |
    | ALARM_LINK_EVENT | 1016 | Alarm ID for link event |
    | ALARM_LOCAL_RAS_EVENT | 1017 | Alarm ID for TX credit exhaustion event (NL SSU link credit overtime error) |
    | SYSSENTRY_DOWN_ALARM_ID | 1128 | Alarm ID for sysSentry service stop alarm |

    The preceding alarm IDs have been occupied by plugins and cannot be reused for new plugins. In addition, 1011, 1012, and 1014 cannot be used either (reserved).

2. A maximum of 8,191 characters are allowed for alarm reporting.

#### Reporting Plugin Alarms Using Python

Install the pysentry_notify software package.

```shell
[root@openEuler ~]# yum install -y pysentry_notify
```

`Interface` alarm information reporting

| Interface  | xalarm_report(alarm_id, alarm_level, alarm_type, puc_paras)  |
| ------ | ------------------------------------------------------------ |
| Description  | The inspection plugin can use this interface to report alarm information to the xalarmd service.             |
| Parameter  | `alarm_id`: alarm ID, which is an integer.<br>`alarm_level`: alarm severity. The value can be `MINOR_ALM` (minor alarm), `MAJOR_ALM` (major alarm), or `CRITICAL_ALM` (critical alarm).<br>`alarm_type`: alarm type. The value can be `ALARM_TYPE_OCCUR` (alarm generation) or `ALARM_TYPE_RECOVER` (fault recovery).<br>`punc_params`: alarm description, which is a character string.|
| Restrictions  | 1. The alarm ID ranges from 1001 to 1128. Currently, IDs 1001 (memory inspection) and 1002 (slow I/O detection) have been occupied. It is not advised to use them.<br>2. The alarm description can contain a maximum of 8,191 characters. The communication is in JSON format during slow I/O inspection. For details about the fields in the JSON format, see "Description of the JSON format for reporting slow I/Os" below.|
| Return value| If an alarm is reported successfully, the return value is `True`. Otherwise, the return value is `False`.         |

Description of the JSON format for reporting slow I/Os:

| Parameter| Type        | Value                                                |
| ------------ | ---------------- | ------------------------------------------------------------ |
| device_name  | Character string          | Name of the faulty disk where a slow I/O event occurs, for example, `/dev/sda`.                  |
| reason       | Character string          | Cause of the slow I/O event. The value can be `disk_slow` (slow I/Os possibly caused by the disk response code), `kernel_stack` (slow I/Os possibly caused by the kernel stack), or `high_press` (slow I/Os possibly caused by heavy service loads).|
| block_stack  | Character string list      | List of abnormal I/O call stacks, for example, ["bio","rq_driver"]. The value can be `bio`, `throtl`, `wbt`, `gettag`, `plug`, `deadline`, `hctx`, `requeue`, or `rq_driver`.|
| io_type      | Character string          | Type of slow I/Os. The value can be `read` (slow read I/Os) or `write` (slow write I/Os).|
| alarm_source | Character string          | Alarm source plugin. The value can be `avg_block_io` (average threshold detection plugin alarm) or `ai_block_io` (AI threshold detection plugin alarm).|
| alarm_type   | Character string          | Type of the slow I/O alarms. The value can be `latency` (indicates that a slow I/O alarm is generated when the latency exceeds the threshold) or `iodump` (indicates that a slow I/O alarm is generated when the number of I/Os that are not completed due to timeout exceeds the threshold).|
| details      | Data list in JSON format| Detailed I/O latency data list|

Example:

```python
from xalarm.sentry_notify import (
    xalarm_report,
    MAJOR_ALM,
    ALARM_TYPE_OCCUR
)

ALARM_ID = 1002
ALARM_MSG = """
{
"alarm_info": {
            "alarm_source": "avg_block_io",
            "driver_name": "sda",
            "io_type": "write",
            "reason": "IO press",
            "block_stack": "bio,wbt",
            "alarm_type": "latency",
            "details": {
                "latency": "gettag: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], rq_driver: [0,0,0,0,0,437.9,0,0,0,0,517,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], bio: [0,0,0,0,0,521.1,0,0,0,0,557.8,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], wbt: [0,0,0,0,0,0,8.5,0,0,0,0,12.0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]",
                "iodump": "gettag: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], rq_driver: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], bio: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], wbt: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]"
            }
}
}
"""

if __name__ == "__main__":
    ret = xalarm_report(ALARM_ID, MAJOR_ALM, ALARM_TYPE_OCCUR, ALARM_MSG)
    if ret == -1:
        print("send failed.")
```

#### Reporting Plugin Alarms Using the C Language

Install the libxalarm software package.

```shell
[root@openEuler ~]# yum install -y libxalarm
```

The libxalarm-devel package (build dependency, not runtime dependency) also needs to be installed in the development environment.

```shell
[root@openEuler ~]# yum install -y libxalarm-devel
```

##### Unidirectional Communication Interface

Used to report event alarms to the xalarmd service.

###### Interface Information

| Interface  | int xalarm_Report(unsigned short usAlarmId, unsigned char ucAlarmLevel, unsigned char ucAlarmType, char *pucParas); |
| ------ | ------------------------------------------------------------ |
| Description  | sysSentry alarm reporting interface, which is used to report alarms to be forwarded to the xalarmd service.    |
| Parameter  | `usAlarmId`: alarm ID<br>`usAlarmLevel`: alarm severity. The value can be `MINOR_ALM` (minor alarm), `MAJOR_ALM` (major alarm), or `CRITICAL_ALM` (critical alarm).<br>`ucAlarmType`: alarm type. The value can be `ALARM_TYPE_OCCUR` (alarm generation) or `ALARM_TYPE_RECOVER` (fault recovery).<br>`pucParas`: alarm description. The maximum length is 8,191 characters.|
| Restrictions  | 1. The alarm ID ranges from 1001 to 1128. Currently, IDs 1001 (memory inspection) and 1002 (slow I/O detection) have been occupied. It is not advised to use them.<br>2. The alarm description can contain a maximum of 8,191 characters.|
| Return value| If the alarm is reported successfully, `0` is returned. Otherwise, a value less than `0` is returned.<br>  1. If the return value is `-EINVAL`, the input parameters are invalid (the alarm ID, alarm severity, or alarm type is out of range, or `pucParas` is `NULL` or exceeds the 8,191-character limit). This type of error is a permanent failure and does not require a retry.<br>  2. If the return value is `-ENOTCONN`, the reporting socket address fails to be constructed. You are advised to resend the message.<br>  3. If the return value is `-ECOMM`, the socket message fails to be sent or is sent incompletely. You are advised to resend the message.<br>  4. If the return value is `-ENODEV`, the socket fails to be created. You are advised to resend the message.|

###### Example

```shell
[root@openEuler ~]# cat send_alarm.c
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <xalarm/register_xalarm.h>

#define ALARMID 1002

int main(int argc, char **argv)
{
    int alarmId = ALARMID;
    int level = MAJOR_ALM;
    int type = ALARM_TYPE_OCCUR;
    unsigned char *msg = "{\""
                            "alarm_info\": {"
                                "\"alarm_source\": \"avg_block_io\","
                                "\"driver_name\": \"sda\","
                                "\"io_type\": \"write\","
                                "\"reason\": \"IO press\","
                                "\"block_stack\": \"bio,wbt\","
                                "\"alarm_type\": \"latency\","
                                "\"details\": {"
                                    "\"latency\": \"gettag: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], rq_driver: [0,0,0,0,0,437.9,0,0,0,0,517,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], bio: [0,0,0,0,0,521.1,0,0,0,0,557.8,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], wbt: [0,0,0,0,0,0,8.5,0,0,0,0,12.0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]\","
                                    "\"iodump\": \"gettag: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], rq_driver: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], bio: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], wbt: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]\""
                                    "}"
                                "}"
                            "}\0";

    int ret = xalarm_Report(alarmId, level, type, msg);
    
    if (ret < 0) {
        printf("send failed.\n");
    }

    return 0;
}
[root@openEuler ~]# gcc send_alarm.c -o send_alarm -lxalarm
```

##### Bidirectional Communication Interface

Used to report event messages to the xalarmd service and respond to the messages.

###### Interface Information

| Interface  | int xalarm_register_event(struct alarm_register** register_info, struct alarm_subscription_info id_filter); |
| ------ | ------------------------------------------------------------ |
| Description  | Used to create a socket connection to the xalarmd service. Only the `xalarm_get_event` interface needs to be registered before usage. The `xalarm_report_event` interface can be used without registration.|
| Parameter  | `register_info`: pointer address of the subscription registration information structure.<br>`id_filter`: ID list of alarms to be subscribed to. It is of the `alarm_subscription_info` structure type. Alarm IDs 1001 to 1128 can be subscribed to. The `alarm_subscription_info` structure contains an array `id_filter` whose length is 128. Each element is of the `int` type, indicating the ID to be subscribed to. The structure also contains a member `len` indicating the array length. The subscription takes effect only after `len` is set to the number of alarm IDs to be subscribed to.|
| Return value| The return value is an integer. The value `0` indicates that the registration is successful. If the return value is less than `0`, the possible causes are as follows:<br>  1. If the return value is `-ENOTCONN`, the connection to the xalamrd process fails to be established. You are advised to register the invoking again later.<br>  2. If the return value is `-EINVAL`, the possible cause is that the input pointer of `register_info` is null or `id_filter` does not meet the requirements.<br>  3. If the return value is `-ENOMEM`, the memory space application fails.|

| Interface  | void xalarm_unregister_event(struct alarm_register \*\*register_info); |
| ------ | ------------------------------------------------------------ |
| Description  | Used to cancel the alarm subscription with the xalarmd service and release the socket connection.                         |
| Parameter  | `register_info`: `alarm_register` structure type, which is used to store the socket connection for communicating with the xalarmd service, as well as the subscribed alarm ID information.|
| Return value| No value is returned. If the deregistration fails or the program exits abnormally before the deregistration, the xalarmd service periodically clears invalid socket connections.|

| Interface  | int xalarm_report_event(unsigned short usAlarmId, char *pucParas, size_t len); |
| ------ | ------------------------------------------------------------ |
| Description  | Used to report alarm information to the xalarmd service.                        |
| Parameter  | `usAlarmId`: alarm ID, which is an integer.<br>  `pucParas`: alarm description, which is a character string.<br>  `len`: length of `pucParas`, excluding `'\0'`.|
| Constraints| The alarm ID ranges from 1001 to 1128.<br>  The alarm description can contain a maximum of 8,191 characters.|
| Return value| If an alarm is reported successfully, `0` is returned. Otherwise, a value less than `0` is returned.<br>  1. If the return value is `-EINVAL`, the input alarm ID exceeds the value range, `pucParas` is null, or the length exceeds 8,191 characters.<br>  2. If the return value is `-ENOTCONN`, the socket connection fails. You are advised to resend the message.<br>  3. If the return value is `-ECOMM`, the socket message fails to be sent. You are advised to resend the message.<br>  4. If the return value is `-ENODEV`, the socket fails to be connected.|

| Interface  | int xalarm_get_event(struct alarm_msg \*msg, struct alarm_register \*register_info); |
| ------ | ------------------------------------------------------------ |
| Description  | Used to receive the alarm information subscribed by using `register_info`. It can be invoked for multiple times. Each time the interface is invoked, the program is blocked until the alarm information is received.                         |
| Parameter  | `msg`: alarm message pointer address. You are advised to use the `memset` function to clear the content before invoking the interface.<br>  `register_info`: `alarm_register` structure type, which is used to store the socket connection for communicating with the xalarmd service, as well as the subscribed alarm ID information.|
| Return value| The return value is an integer. If the return value is `0`, the message is successfully obtained (the interface can be used repeatedly after a message is obtained). If the return value is less than `0`, the possible causes are as follows:<br>  1. If the return value is `-EINVAL`, `msg` or `register_info` is a null pointer. You are advised to register a new connection.<br>  2. If the return value is `-ENOTCONN` or `-EBADF`, the xalarmd service is abnormal. You are advised to invoke the `unregister` interface for unregistration, the `register` interface for registration, and then the `get` interface again.<br>  3. If the return value is `-ENOMEM`, the memory space application fails.<br>  4. If the return value is `-EOPNOTSUPP`, registration is not performed or the registration fails. You are advised to invoke the `register` interface for registration and then the `get` interface again.|

###### Example

```c
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <xalarm/register_xalarm.h>

#define SLEEP_TIME 10
#define ID_LIST_LENGTH 1
#define TIME_UNIT_MILLISECONDS 1000

void process_alarm_info(struct alarm_msg* param)
{
    int alarmid;
    long long alarmtime;
    char *pucParas;

    alarmid = (param == NULL ? 0 : param->usAlarmId);
    alarmtime = (param == NULL ? 0 : ((long long)param->AlarmTime.tv_sec) * TIME_UNIT_MILLISECONDS + (long long)(param->AlarmTime.tv_usec / TIME_UNIT_MILLISECONDS));
    pucParas = (param == NULL ? NULL : param->pucParas);
    printf("plugin notified with [alarmid:%d], [alarmtime: %lld ms], [msg:%s]\n", alarmid, alarmtime, pucParas);
    return;
}

int main(int argc, char **argv)
{
    struct alarm_msg msg;
    struct alarm_register* register_info;
    struct alarm_subscription_info id_filter;

    id_filter.id_list[0] = ALARM_REBOOT_EVENT;
    id_filter.len = ID_LIST_LENGTH;

    int ret = xalarm_register_event(&register_info, id_filter);
    if (ret < 0) {
        perror("Failed to register xalarm\n");
        return 1;
    }

    printf("Waiting for plugin msg ... \n");

    ret = xalarm_get_event(&msg, register_info);
    if (ret < 0) {
        perror("Failed to get msg\n");
        return 1;
    }

    process_alarm_info(&msg);
    sleep(SLEEP_TIME);

    ret = xalarm_report_event(ALARM_REBOOT_ACK_EVENT, "Reboot ACK", strlen("Reboot ACK"));
    if (ret < 0) {
        perror("Failed to send msg\n");
        return 1;
    }

    xalarm_unregister_event(&register_info);

    return 0;
}
```

### Plugin Event Alarm Subscription

The xalarmd alarm forwarding subsystem built into sysSentry collects alarm information generated during the inspection task process and forwards it to users who have subscribed to such alarms.

#### Python Interface

##### Alarm Subscription Interface (Callback Mode)

###### xalarm_register

| Interface | xalarm_register(callback: callable, id_filter: list) -> int |
| --- | --- |
| Description | Registers an alarm receiving callback function to subscribe to alarm information of specified alarm IDs. |
| Parameters | callback -- Alarm callback function. The function must accept only one parameter, which is used to receive the alarm information object.<br>id_filter -- Alarm ID filter list. The length must be 128. Each element in the list is a Boolean value indicating whether to subscribe to the corresponding alarm ID (index 0 corresponds to alarm ID 1001, and index 127 corresponds to alarm ID 1128). |
| Restrictions | 1. The length of the alarm ID filter list must be 128.<br>2. The callback function must accept only one parameter.<br>3. Only single-instance registration is currently supported, that is, the same process can register the alarm callback only once. |
| Return Value | Returns 0 on successful registration, or -1 on failure. |

###### xalarm_unregister

| Interface | xalarm_unregister(clientId: int) -> None |
| --- | --- |
| Description | Deregisters a registered alarm callback function to stop receiving alarm information. |
| Parameters | clientId -- Client ID, integer type. |
| Restrictions | clientId is not used. Currently, only a single client can be registered or deregistered, so clientId can only be 0 at present. |
| Return Value | No return value. |

###### xalarm_upgrade

| Interface | xalarm_upgrade(clientId: int, id_filter: list) -> bool |
| --- | --- |
| Description | Updates the registered alarm ID subscription list to dynamically adjust the subscribed alarm types. |
| Parameters | clientId -- Client ID, integer type.<br>id_filter -- New alarm ID filter list. The length must be 128. |
| Restrictions | 1. clientId can only be 0 at present.<br>2. The length of the alarm ID filter list must be 128.<br>3. Alarm registration must be completed before subscription updates can be performed. |
| Return Value | Returns True on successful update, or False on failure. |

###### xalarm_getid

| Interface | xalarm_getid(alarm_info: Xalarm) -> int |
| --- | --- |
| Description | Obtains the alarm ID from the alarm information object. |
| Parameters | alarm_info -- Alarm information object, of type Xalarm. |
| Return Value | Returns the alarm ID, integer type. Returns 0 if alarm_info is empty. |

###### xalarm_getlevel

| Interface | xalarm_getlevel(alarm_info: Xalarm) -> int |
| --- | --- |
| Description | Obtains the alarm level from the alarm information object. |
| Parameters | alarm_info -- Alarm information object, of type Xalarm. |
| Return Value | Returns the alarm level, integer type. The value range is: MINOR_ALM (minor alarm), MAJOR_ALM (major alarm), or CRITICAL_ALM (critical alarm). Returns 0 if alarm_info is empty. |

###### xalarm_gettype

| Interface | xalarm_gettype(alarm_info: Xalarm) -> int |
| --- | --- |
| Description | Obtains the alarm type from the alarm information object. |
| Parameters | alarm_info -- Alarm information object, of type Xalarm. |
| Return Value | Returns the alarm type, integer type. The value range is: ALARM_TYPE_OCCUR (alarm generated) or ALARM_TYPE_RECOVER (fault recovered). Returns 0 if alarm_info is empty. |

###### xalarm_gettime

| Interface | xalarm_gettime(alarm_info: Xalarm) -> int |
| --- | --- |
| Description | Obtains the alarm generation time from the alarm information object. |
| Parameters | alarm_info -- Alarm information object, of type Xalarm. |
| Return Value | Returns the alarm time, integer type, in milliseconds. Returns 0 if alarm_info is empty. |

###### xalarm_getdesc

| Interface | xalarm_getdesc(alarm_info: Xalarm) -> str |
| --- | --- |
| Description | Obtains the alarm description from the alarm information object. |
| Parameters | alarm_info -- Alarm information object, of type Xalarm. |
| Return Value | Returns the alarm description, string type. Returns None if alarm_info is empty or decoding fails. |

###### Example

The following example shows how to register an alarm callback function and process the received alarm information:

```python
import time
from xalarm.register_xalarm import (
    xalarm_register,
    xalarm_unregister,
    xalarm_getid,
    xalarm_getlevel,
    xalarm_gettype,
    xalarm_gettime,
    xalarm_getdesc
)

ALARM_RAS_SENTRY_EVENT = 1015

def alarm_handler(alarm_info):
    alarm_id = xalarm_getid(alarm_info)
    alarm_level = xalarm_getlevel(alarm_info)
    alarm_type = xalarm_gettype(alarm_info)
    alarm_time = xalarm_gettime(alarm_info)
    alarm_desc = xalarm_getdesc(alarm_info)

    print(f"Received alarm:")
    print(f"  ID: {alarm_id}")
    print(f"  Level: {alarm_level}")
    print(f"  Type: {alarm_type}")
    print(f"  Time: {alarm_time} ms")
    print(f"  Description: {alarm_desc}")

if __name__ == "__main__":
    # Create an ID filter and subscribe to alarm information of only specific alarm IDs
    id_filter = [False] * 128
    id_filter[ALARM_RAS_SENTRY_EVENT - 1001] = True # Enable BMC RAS alarm event

    client_id = xalarm_register(alarm_handler, id_filter)
    if client_id != 0:
        print("Alarm registration failed")
        exit(1)

    print("Alarm registration succeeded, waiting to receive alarms...")
    time.sleep(100)

    # Deregister when the program exits
    xalarm_unregister(client_id)
```

#### C Interface

##### Installing Related Software Packages

libxalarm is a C-language alarm reporting and subscription library provided by sysSentry for communicating with the xalarmd service. You need to install the related software packages before using it:

```shell
[root@openEuler ~]# yum install -y libxalarm
```

The development environment also requires the libxalarm-devel package (a build dependency, not a runtime dependency):

```shell
[root@openEuler ~]# yum install -y libxalarm-devel
```

##### Header File Reference

When using the libxalarm interface, include the following header file:

```c
#include <xalarm/register_xalarm.h>
```

You need to link the libxalarm library when compiling:

```shell
gcc your_program.c -o your_program -lxalarm
```

##### Data Structure Description

###### alarm_info Structure

Alarm information structure, used for the socket communication format.

```c
struct alarm_info {
    unsigned short usAlarmId;       // Alarm ID
    unsigned char ucAlarmLevel;     // Alarm level
    unsigned char ucAlarmType;      // Alarm category
    struct timeval AlarmTime;       // Alarm generation timestamp
    char pucParas[ALARM_INFO_MAX_PARAS_LEN];  // Alarm description information
};
```

###### alarm_msg Structure

Alarm message structure, used to obtain alarm information through event subscription.

```c
struct alarm_msg {
    unsigned short usAlarmId;       // Alarm ID
    struct timeval AlarmTime;       // Alarm generation timestamp
    char pucParas[ALARM_INFO_MAX_PARAS_LEN];  // Alarm description information
};
```

###### alarm_subscription_info Structure

Alarm subscription information structure, used to specify the subscribed alarm ID list.

```c
struct alarm_subscription_info {
    int id_list[MAX_NUM_OF_ALARM_ID];  // Subscribed alarm ID list
    unsigned int len;                   // List length
};
```

##### Alarm Subscription Interface (Callback Mode)

###### xalarm_Register

| Interface | int xalarm_Register(alarm_callback_func callback, struct alarm_subscription_info id_filter); |
| --- | --- |
| Description | Registers an alarm subscription to receive alarm information through a callback function. |
| Parameters | callback -- Alarm callback function, of type void (\*)(struct alarm_info \*)<br>id_filter -- Alarm subscription information that specifies the subscribed alarm ID list. |
| Restrictions | 1. The callback function cannot be NULL.<br>2. id_filter.len cannot exceed 128.<br>3. Each alarm ID in id_filter must be in the range 1001-1128.<br>4. Multithreaded use is not supported; it is not a signal-safe function.<br>5. The same process can only register once.<br>6. In the alarm_subscription_info input parameter, the value of len must be consistent with the number of alarm IDs the user fills into id_list. |
| Return Value | Returns 0 on success, or -1 on failure. |

Callback function type definition:

```c
typedef void (*alarm_callback_func)(struct alarm_info *palarm);
```

###### xalarm_UnRegister

| Interface | void xalarm_UnRegister(int client_id); |
| --- | --- |
| Description | Cancels the alarm subscription registration to stop receiving alarm information. |
| Parameters | client_id -- Client ID. Currently, only 0 can be passed in. |
| Restrictions | client_id must be 0. |
| Return Value | None. |

###### xalarm_Upgrade

| Interface | bool xalarm_Upgrade(struct alarm_subscription_info id_filter, int client_id); |
| --- | --- |
| Description | Updates the subscribed alarm ID list. |
| Parameters | id_filter -- New alarm subscription information.<br>client_id -- Client ID. Currently, only 0 can be passed in. |
| Restrictions | 1. Must have been registered through xalarm_Register.<br>2. client_id must be 0.<br>3. id_filter.len cannot exceed 128.<br>4. Each alarm ID in id_filter must be in the range 1001-1128. |
| Return Value | Returns true on success, or false on failure. |

###### xalarm_getid

| Interface | unsigned short xalarm_getid(const struct alarm_info *palarm); |
| --- | --- |
| Description | Obtains the alarm ID. |
| Parameters | palarm -- Pointer to the alarm information structure. |
| Return Value | Returns the alarm ID. Returns 0 if palarm is NULL. |

###### xalarm_getlevel

| Interface | unsigned char xalarm_getlevel(const struct alarm_info *palarm); |
| --- | --- |
| Description | Obtains the alarm level. |
| Parameters | palarm -- Pointer to the alarm information structure. |
| Return Value | Returns the alarm level (MINOR_ALM/MAJOR_ALM/CRITICAL_ALM). Returns 0 if palarm is NULL, indicating that the alarm level cannot be obtained. |

###### xalarm_gettype

| Interface | unsigned char xalarm_gettype(const struct alarm_info *palarm); |
| --- | --- |
| Description | Obtains the alarm category. |
| Parameters | palarm -- Pointer to the alarm information structure. |
| Return Value | Returns the alarm category (ALARM_TYPE_OCCUR/ALARM_TYPE_RECOVER). Returns 0 if palarm is NULL. |

###### xalarm_gettime

| Interface | long long xalarm_gettime(const struct alarm_info *palarm); |
| --- | --- |
| Description | Obtains the alarm timestamp. |
| Parameters | palarm -- Pointer to the alarm information structure. |
| Return Value | Returns the alarm timestamp (milliseconds). Returns 0 if the time is abnormal. |

###### xalarm_getdesc

| Interface | char \*xalarm_getdesc(const struct alarm_info \*palarm); |
| --- | --- |
| Description | Obtains the alarm description information. |
| Parameters | palarm -- Pointer to the alarm information structure. |
| Return Value | Returns a pointer to the alarm description information string. Returns NULL if palarm is NULL. |

###### Example

```c
#include <stdio.h>
#include <xalarm/register_xalarm.h>

void alarm_handler(struct alarm_info *palarm)
{
    printf("Received alarm id: %d\n", xalarm_getid(palarm));
    printf("Alarm level: %d\n", xalarm_getlevel(palarm));
    printf("Alarm message: %s\n", xalarm_getdesc(palarm));
}

int main(int argc, char **argv)
{
    struct alarm_subscription_info id_filter;
    id_filter.id_list[0] = ALARM_OOM_EVENT;
    id_filter.id_list[1] = ALARM_PANIC_EVENT;
    id_filter.len = 2;

    int client_id = xalarm_Register(alarm_handler, id_filter);
    if (client_id != 0) {
        printf("register failed.\n");
        return -1;
    }

    // Wait to receive alarms...
    sleep(60);

    // Dynamically update the subscription list
    struct alarm_subscription_info new_filter;
    new_filter.id_list[0] = ALARM_OOM_EVENT;
    new_filter.id_list[1] = ALARM_KERNEL_REBOOT_EVENT;
    new_filter.len = 2;

    bool ret = xalarm_Upgrade(new_filter, client_id);
    if (!ret) {
        printf("upgrade failed.\n");
    } else {
        // Wait to receive new event alarms...
        sleep(60);
    }

    xalarm_UnRegister(client_id);
    return 0;
}
```

### Logging

The logs generated during the running of the sysSentry framework are stored in the `/var/log/sysSentry/sysSentry.log` file. You can view the logs to obtain the framework running details.

#### Location and Format of Plugin Logging

When developing an inspection plug-in, you are advised to save the logs generated during the running of the plugin in the `/var/log/sysSentry/` directory and name the log file as `[Plugin_name].log`. It is recommended that the log file name be the same as the plugin name.

When related information is recorded in logs, the recommended log format is as follows: `<Timestamp> - <Log_level> - [<File_name: line_number>] - <Log_message>`
The timestamp format is YYYY-MM-DD HH:MM:SS,FF, for example `2006-01-02 15:04:05.99`.

The log level can be `debug`, `info`, `warning`, `error`, or `critical`.
The meaning of each level is as follows:

- `debug`: lowest level, which is used to record detailed technical information to help with development and debugging.
- `info`: records normal running information about the program, such as the startup and shutdown.
- `warning`: records the situations that may cause problems but do not affect the running of the program.
- `error`: records critical problems that cause function failures or program interruption.
- `critical`: highest level, which is used to record very critical problems that may cause the program to stop running.

It is recommended that the log level be set to `info` when the program is running properly.

#### Plugin Log Rotation Configuration

The logs of the sysSentry framework and plugins are automatically rotated based on the `logrotate` mechanism. Log rotation is a system management technology used to manage the size and number of log files and prevent log files from occupying too much disk space.

Each time `logrotate` is triggered, the system checks the size of the log files of the sysSentry framework and plugins. If the size of a log file exceeds 4,096 KB, `logrotate` is performed. The logs of a plugin or service can be rotated twice at most, and the rotated logs are compressed.

##### Example of Plugin Log Rotation Configuration

For details about how to configure log rotation, see the `/etc/logrotate.d/sysSentry` file.
The current configuration of `/etc/logrotate.d/sysSentry` is as follows:

```shell
/var/log/sysSentry/*.log{
    compress
    missingok
    notifempty
    copytruncate
    rotate 2
    size +4096k
    hourly
}
```

The meaning of each configuration item is as follows:

- `/var/log/sysSentry/*.log` indicates the log files to be dumped. The asterisk (*) is a wildcard, indicating all log files whose names end with `.log` in the `/var/log/sysSentry/` directory.
- `compress` indicates that log files are compressed by default to save memory space. You can also change it to `nocompress`, indicating that log files are not compressed. The default value `compress` is recommended.
- `missingok` indicates that `logrotate` does not report an error or stop processing other log files if a log file is missing. The default value of the configuration item is recommended.
- `notifempty` indicates that log files are not dumped if they are empty. The default value of the configuration item is recommended.
- `copytruncate` indicates that the current log file is copied and then cleared during log dump, and the copied file is compressed. This configuration item is usually used for log files that are being used by system processes to ensure that the processes can continue to write new logs. The default value of the configuration item is recommended.
- `rotate 2` indicates that two old log files are retained after the rotation operation. Once the number of old log files exceeds two, `logrotate` automatically deletes the old log files to release space for new log files. You can define the number of log files as required.
- `size +4096k` indicates that log dump is automatically triggered when the size of a log file exceeds 4,096 KB. You can define the file size as required.
- `hourly` indicates that log rotation is performed every hour. The value can be `hourly`, `daily`, `weekly`, `monthly`, and others. In this example, `logrotate` rotates log files every hour. It is recommended that this item be configured to `hourly` by default.

##### Changing the Plugin Log Rotation Configuration

For new plugins:

1. You can modify the existing configuration items in `/etc/logrotate.d/sysSentry`. (Note: This operation will modify the configuration of all log files whose names end with `.log` in the `/var/log/sysSentry/` directory.)
2. To set different configurations for different log files in the `/var/log/sysSentry/` directory, configure each log file separately in `/etc/logrotate.d/sysSentry` as follows:

    ```shell
    /var/log/sysSentry/`[Log_name 1]`.log{
        # Required configuration items
    }
    /var/log/sysSentry/`[Log_name 2]`.log{
        # Required configuration items
    }
    ```

Do not set different configurations for the same log, as shown in the following example:

```shell
# A BAD EXAMPLE
/var/log/sysSentry/*.log{
    compress
}
/var/log/sysSentry/example.log{
    nocompress
}
```

In this example, the wildcard * represents all log files whose names end with `.log` in the `/var/log/sysSentry/` directory, including `example.log`. These files are configured to be compressed during log rotation. However, `example.log` is separately configured in the configuration file to not be compressed. This may cause unexpected behavior.

If the `/etc/logrotate.d/sysSentry` file is manually modified, you can run the `logrotate -f /etc/logrotate.d/sysSentry` command to manually trigger log rotation.
For details about how to use `logrotate`, visit <https://linux.die.net/man/8/logrotate>.

### Result Reporting

You can use the interface provided by sysSentry to report the plugin inspection result to the sysSentry service and run the `get_result` command to view the result.

```shell
[root@openEuler ~]# sentryctl get_result <Plugin_name>
```

External interfaces for Python and C languages are provided.

#### Restrictions on Result Reporting

1. The result reporting interface must be invoked before the inspection plugin stops running.
2. The inspection result should be reported only once in the lifecycle of an inspection plugin.
3. The inspection result should be reported regardless of whether the running of the inspection plugin succeeds or fails.

#### Python Inspection Result Reporting Interface

`Structure` ResultLevel

```python
class ResultLevel(Enum):
    """result level for report_result"""
    PASS = 0    # The inspection task is successfully executed and no exception occurs.
    FAIL = 1    # The inspection task is skipped or not executed due to reasons such as dependency missing or unsupported environments.
    SKIP = 2    # The inspection task fails to be executed due to reasons such as command execution errors.
    MINOR_ALM = 3   # The inspection task is complete. The system is abnormal, and the fault has been  rectified by means such as automatic isolation.
    MAJOR_ALM = 4   # The inspection task is complete. The system is abnormal and needs to be rectified by means such as restart.
    CRITICAL_ALM = 5    # The inspection task is complete. A critical alarm is generated. The system or hardware encounters an unrecoverable fault. You are advised to replace the system or hardware.
```

`Interface` result reporting

| Interface  | int report_result(task_name: str, result_level : ResultLevel, report_data : str) -> int |
| ------ | ------------------------------------------------------------ |
| Description  | Used by the module tool to report the inspection result to sysSentry.                         |
| Parameter  | `task_name`: inspection task name<br>`result_level`: exception level of the inspection result. For details about the optional parameters, see the `ResultLevel` structure.<br>`report_data`: detailed inspection result, which must be a character string converted from the JSON format.|
| Return value| Normal: `0`; abnormal: a value other than `0`|

Example:

```python
[root@openEuler ~]# python3
Python 3.7.9 (default, Dec 11 2023, 19:40:40) 
[GCC 7.3.0] on linux
Type "help", "copyright", "credits" or "license" for more information.
>>> import json
>>> from syssentry.result import ResultLevel, report_result
>>> report_result("test", ResultLevel.PASS, json.dumps({}))
0
```

#### C Language Inspection Result Reporting Interface

Install the libxalarm software package.

```shell
[root@openEuler ~]# yum install -y libxalarm
```

The libxalarm-devel package (build dependency, not runtime dependency) also needs to be installed in the development environment.

```shell
[root@openEuler ~]# yum install -y libxalarm-devel
```

`Structure` RESULT_LEVEL <a id="resultlevel_c"></a>

```c
enum RESULT_LEVEL {
    RESULT_LEVEL_PASS = 0,  // The inspection task is complete and no exception occurs.
    RESULT_LEVEL_FAIL = 1,  // The inspection task is skipped or not executed due to reasons such as dependency missing or unsupported environments.
    RESULT_LEVEL_SKIP = 2,  // The inspection task fails to be executed due to reasons such as command execution errors.
    RESULT_LEVEL_MINOR_ALM = 3, // The inspection task is complete. The system is abnormal, and the fault has been  rectified by means such as automatic isolation.
    RESULT_LEVEL_MAJOR_ALM = 4, // The inspection task is complete. The system is abnormal and needs to be rectified by means such as restart.
    RESULT_LEVEL_CRITICAL_ALM = 5,  // The inspection task is complete. A critical alarm is generated. The system or hardware encounters an unrecoverable fault. You are advised to replace the system or hardware.
};
```

`Interface` result reporting

| Interface  | int report_result(const char *task_name, enum RESULT_LEVEL result_level, const char*report_data); |
| ------ | ------------------------------------------------------------ |
| Description  | Used by the module tool to report the inspection result to sysSentry.                         |
| Parameter  | `task_name`: inspection task name<br>`result_level`: exception level of the inspection result. For details about the optional parameters, see the `ResultLevel` structure.<br>`report_data`: detailed inspection result, which must be a character string converted from the JSON format.|
| Return value| Normal: `0`; abnormal: a value other than `0`|

Example:

```shell
[root@openEuler ~]# cat report_res.c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <xalarm/register_xalarm.h>

int main(int argc, char *argv[]) {
    enum RESULT_LEVEL result_lv = 0;
    result_lv = RESULT_LEVEL_PASS;
    details = "{\"a\": 1, \"b\": 2}";
    int res = report_result(task_name, result_lv, details);
    if (res == -1) {
        printf("failed send result to sysSentry\n");
    }

    return 0;
}
[root@openEuler ~]# gcc report_res.c -o report_res -lxalarm
```

## Interconnecting with the sentryCollector Collection Service

The sysSentry software contains the sentryCollector service, which is used for data collection. Users can use the sentryCollector service to periodically collect system data.

### Restrictions on Data Collection

1. Currently, only system I/O data can be collected, and two solutions are provided: eBPF-based collection and kernel lock-free collection.
2. Only data of NVMe SSDs, SATA SSDs, and SATA HDDs can be collected.
3. By default, the sentryCollector service uses eBPF-based collection solution to collect I/O data. If you want to use the kernel lock-free collection solution, see [FAQs - Question 1](./question_and_answer.md#question-1-how-do-i-use-the-kernel-lock-free-collection-solution-to-collect-data).

### I/O Data Collection

The sentryCollector service can periodically collect data of specified disks using either of the following solutions:

- Kernel lock-free collection: The kernel collects data and reports the collection result to the user mode for reading. The kernel needs to be recompiled.
- eBPF-based collection: Data is collected via eBPF-based kernel tracing without recompiling the kernel.

#### Differences Between Kernel Lock-free Collection and eBPF-based Collection

The differences between kernel lock-free collection and eBPF-based collection are as follows:

1. Different collection stages

    An I/O is divided into multiple stages from its occurrence to completion. The following table lists the stages supported by the two collection solutions.

    | Stage        | bio    | rq_driver | throtl   | wbt    | gettag | plug     | deadline | bpf      | requeue  | hctx     |
    | ------------ | ------ | --------- | -------- | ------ | ------ | -------- | -------- | -------- | -------- | -------- |
    | Kernel lock-free collection| Supported| Supported   | Supported  | Supported| Supported| Supported  | Supported  | Supported  | Supported  | Supported  |
    | eBPF-based collection    | Supported| Supported   | Not supported| Supported| Supported| Not supported| Not supported| Not supported| Not supported| Not supported|

2. Different types of I/Os that are collected

    | I/O Type | Kernel Lock-free Collection| eBPF-based Collection| Data  |
    | ------- | ------------ | -------- | ---------- |
    | read    | Supported      | Supported  | Read I/O      |
    | write   | Supported      | Supported  | Write I/O      |
    | flush   | Supported      | Not supported| Flush I/O  |
    | discard | Supported      | Not supported| Discard I/O|

Except for the preceding two differences, the data types and supported systems for the kernel lock-free collection are the same as those for the eBPF-based collection.

1. Both collection solutions support the 4.19 kernel and x86_64 and AArch64 architectures.
2. Both collection solutions can collect data of NVMe SSDs, SATA SSDs, and SATA HDDs.
3. Both collection solutions can collect `latency`, `iodump`, `iolength`, and `iops` data.
    - `latency`: indicates the latency data in a specified period.
    - `iodump`: indicates the number of I/Os that timed out and were not completed within the specified period. For example, an I/O is considered timed out if it remains incomplete after running for more than 1 second.
    - `iolength`: indicates the I/O queue length.
    - `iops`: indicates the number of I/Os completed per second.

#### External Interfaces

Currently, only Python interfaces are provided. You need to install the pysentry_collect software package.

```shell
[root@openEuler ~]# yum install -y pysentry_collect

```

`Interface 1` Viewing the disk type

| Interface  | get_disk_type(disk)                                          |
| ------ | ------------------------------------------------------------ |
| Description  | Queries the disk type from the collection module.                                    |
| Parameter  | `disk`: disk name, for example, `sda`. This parameter is mandatory.                            |
| Restrictions  | The disk name cannot exceed 32 characters.                                        |
| Return value| The return value format is {"ret": value1, "message":value2}.<br>`value1` can be `0` or a positive integer. The value `0` indicates success, and other values indicate failure.<br>`message` is a character string, indicating the disk type. If the value of `ret` is not 0, `message` is an empty string. The supported disk types are as follows:<br>"message": "0"  -- NVMe SSDs<br>"message": "1"  -- SATA SSDs<br>"message": "2"  -- SATA HDDs<br>Example of return values:<br>\- The disk type is not supported: {"ret": 8, "message": ""} # The value of ret is not 0.<br>- The function is executed successfully: {"ret": 0, "message": "1"}  # The disk is of the SATA SSD type.|

Example:

```shell
[root@openEuler ~]# python3
Python 3.7.9 (default, Dec 11 2023, 19:40:40) 
[GCC 7.3.0] on linux
Type "help", "copyright", "credits" or "license" for more information.
>>> from sentryCollector.collect_plugin import get_disk_type, Disk_Type
>>> res = get_disk_type("sda")
>>> res
{'ret': 0, 'message': '1'}
>>> curr_disk_type = int(res['message'])
>>> curr_disk_type
1
>>> Disk_Type[curr_disk_type]
'sata_ssd'
```

`Interface 2` Checking whether the collection is valid

| Interface  | is_iocollect_valid(period, disk_list=None, stage=None)       |
| ------ | ------------------------------------------------------------ |
| Description  | Checks whether the collection is within the specified range and whether the collection period is valid.                      |
| Parameter  | `period`: user-defined collection period, in seconds. The value is an integer. This parameter is mandatory.<br>`disk_list`: disk list. The default value is `None`, indicating that data of all disks are collected. This parameter is optional. The value can be a customized list, for example, ["sda", "sdb", "sdv"].<br>`stage`: collection stage. The default value is `None`, indicating that all collection stages are focused. This parameter is optional. The value can be a customized stage list, for example, ["wbt", "bio"].|
| Restrictions  | 1. The collection period ranges from 1 to 300.<br>2. The number of disks in the disk list cannot exceed 10. If the number of disks exceeds 10, data of the first 10 disks are collected by default. The disk name in the disk list cannot exceed 32 characters.<br>3. The number of collection stages cannot exceed 15, and the stage name cannot exceed 20 characters.|
| Return value| The return value format is {"ret": value1, "message":value2}.<br>`value1` can be `0` or a positive integer. The value `0` indicates success, and other values indicate failure.<br>The value of `message` is a character string, indicating the valid disks and the stages corresponding to the disks. If the character string is empty, all disks do not support data collection. The format is as follows:<br>{"disk_name1": ["stage1", "stage2"], "disk_name2": ["stage1", "stage2"], ...}  <br>Example of return values:<br>- Verification failed: {"ret": 1, "message": {}} #  The value of ret is not 0.<br>- Verification succeeded, and all disks do not support data collection: {"ret": 0, "message": {}}<br>- Some disks do not support data collection (the disks that support data collection and the corresponding stages are returned in `message`): {"ret": 0, "message": {"sda": ["bio", "gettag"], "sdb": ["bio", "gettag"]}}|

Example:

```shell
[root@openEuler ~]# python3
Python 3.7.9 (default, Dec 11 2023, 19:40:40) 
[GCC 7.3.0] on linux
Type "help", "copyright", "credits" or "license" for more information.
>>> from sentryCollector.collect_plugin import is_iocollect_valid
>>> is_iocollect_valid(1, ["sda"])
{'ret': 0, 'message': '{"sda": ["throtl", "wbt", "gettag", "plug", "deadline", "hctx", "requeue", "rq_driver", "bio"]}'}
```

`Interface 3` Querying specified data

| Interface  | get_io_data(period, disk_list, stage, iotype)                |
| ------ | ------------------------------------------------------------ |
| Function  | Checks whether the collection is within the specified range and whether the collection period is valid.                      |
| Parameter  | `period`: user-defined collection period, in seconds. The value is an integer. This parameter is mandatory.<br>`disk_list`: disk list, for example, ["sda", "sdb", "sdv"]. This parameter is mandatory.<br>`stage`: read stage, for example, ["bio", "gettag", "wbt"]. This parameter is mandatory.<br>`iotype`: I/O type, for example, ["read", "write"]. Only `read`, `write`, `flush`, and `discard` are supported. This parameter is mandatory.|
| Restrictions  | 1. The collection period ranges from 1 to 300 and is an integral multiple of the value of `period_time`. The multiple cannot exceed the value of `max_save`. For details about the two values, see /etc/sysSentry/sentryCollector.conf.<br>2. The number of disks in the disk list cannot exceed 10. If the number of disks exceeds 10, data of the first 10 disks are collected by default. The disk name in the disk list cannot exceed 32 characters.<br>3. The number of collection stages cannot exceed 15, and the stage name cannot exceed 20 characters.<br>4. The number of I/O types cannot exceed 4, and the number of characters cannot exceed 7 (the longest being `discard`).|
| Return value| The return value format is {"ret": value1, "message":value2}.<br>`value1` can be `0` or a positive integer. The value `0` indicates success, and other values indicate failure.<br>The value of `message` is a character string, indicating the data of the current period processed by the collection module. The format is as follows:<br>"{"disk_name1": {"stage1": {"read": [latency, iodump, iolength, iops],"write": [write_latency, write_iodump, iolength, iops]},"stage2": {…}},…}"  <br>Example of return values:<br>- Data fails to be obtained: {"ret": 1, "message": {}} # The value of ret is not 0.<br>- Data is obtained successfully: {"ret": 0, "message": "{"sda": {"bio": {"read": [0.1, 0, 100, 19], "write": [0.5, 3, 100, 12]}, "wbt": {}}, "sdb"…}"}<br>   [0.5, 3, 100, 12] corresponds to [latency (ns), number of I/O dumps, I/O queue length, IOPS].|

Example:

```shell
[root@openEuler ~]# python3
Python 3.7.9 (default, Dec 11 2023, 19:40:40) 
[GCC 7.3.0] on linux
Type "help", "copyright", "credits" or "license" for more information.
>>> from sentryCollector.collect_plugin import get_io_data
>>> get_io_data(1, ["sda"], ["bio"], ["read"])
{'ret': 0, 'message': '{"sda": {"bio": {"read": [0, 0, 0, 0]}}}'}
```
