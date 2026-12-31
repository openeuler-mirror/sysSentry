# bmc_ras_sentry_plugin

Users can obtain various BMC RAS alarm information through the bmc_ras_sentry_plugin. When the plugin detects a BMC RAS alarm, it reports the result to the xalarmd service. The detection mode is periodic polling. Each polling reports only the alarms generated during the current cycle, not historical alarms. Users can view the alarm results by subscribing to alarms or using the `get_alarm` command (for details about subscribing to alarms and the `get_alarm` command, see [Installation and Usage](./installation_and_usage.md)).

## Hardware Specifications

- Only Kunpeng 920 and later models are supported.
- BMC version 5.13.00.0 or later is required.

## Installing the Plugin

### Prerequisites

The sysSentry framework and the bmc_ras_sentry_plugin must be installed, and the sysSentry service must be started (configure it by referring to [Installation and Usage](./installation_and_usage.md)).
In a hard disk RAID scenario, a RAID tool must be installed (currently only the hiraidadm tool ([OS Command Line Tool](https://support.huawei.com/enterprise/en/doc/EDOC1100048773/2bd850/os-command-line-tool)) and the storcli64 tool ([OS Command Line Tool](https://support.huawei.com/enterprise/en/doc/EDOC1100048773/89abfa09/os-command-line-tool)) are supported).

### Installing the Software Package

```shell
yum install -y bmc_ras_sentry ipmitool libxalarm
```

## bmc_ras_sentry_plugin Parameter Configuration

The bmc_ras_sentry_plugin parameters are saved in `/etc/sysSentry/plugins/bmc_ras_sentry.ini`.

- Configuration Item Description

| Configuration Item | Description | Default Value | Mandatory |
| --- | --- | --- | --- |
| log_level | Log level. Valid values: debug/info/warning/error/critical. | info | y |
| patrol_second | Sampling interval in seconds. Valid values: [60, 3600]. | 60 | y |
| bmc_events | 1. Event query configuration. Each event is identified by a four-digit number. The first two digits identify the subject type, and the last two digits identify the alarm event. 00 indicates all alarm events of the current type, and 0000 indicates all types of all events. Events are separated by commas (for specific event IDs, see the BMC Alarm Event Dictionary). <br> 2. Only four characters are allowed between commas, and all of them must be integers. | 0000 | y |

- Configuration Example

```ini
log_level=info

patrol_second=60

bmc_events=0101,0102
```

### BMC Alarm Event Dictionary

- BMC Subject Type Dictionary

| id | Type Description |
| --- | --- |
| 01 | Hard disk |
| 02 | RAID card |
| 03 | Memory |
| 04 | CPU |

- BMC Hard Disk Event Dictionary

| id | BMC Alarm ID | Event Description |
| --- | --- | --- |
| 01 | 0x02000009 | Hard disk pre-failure |
| 02 | 0x02000013 | Hard disk MCE/AER error |
| 03 | 0x02000015 | Hard disk high-temperature general alarm |
| 04 | 0x02000019 | Hard disk high-temperature critical alarm |
| 05 | 0x02000027 | Abnormal hard disk status |
| 06 | 0x0200002D | Hard disk loss |
| 07 | 0x02000039 | Hard disk I/O performance degradation |
| 08 | 0x0200003B | Low effective redundant block ratio of the hard disk |
| 09 | 0x0200003D | Hard disk link rate reduction |
| 10 | 0x02000041 | Hard disk estimated remaining life too low |
| 11 | 0x0200001D | Hard disk remaining life too low alarm |
| 12 | 0x0200000B | Hard disk RAID group failure |

- BMC RAID Card Event Dictionary

| id | BMC Alarm ID | Event Description |
| --- | --- | --- |
| 01 | 0x0800004B | RAID card fault |

- BMC Memory Event Dictionary

| id | BMC Alarm ID | Event Description |
| --- | --- | --- |
| 01 | 0x01000017 | DIMM MCE error |
| 02 | 0x0100003B | Memory high-temperature general alarm |
| 03 | 0x0100005B | Memory module contact abnormality alarm |

- BMC CPU Event Dictionary

| id | BMC Alarm ID | Event Description |
| --- | --- | --- |
| 01 | 0x0000001D | CPU MCE/AER error |

## Using the bmc_ras_sentry_plugin

1. Start the inspection.

   ```shell
   sentryctl start bmc_ras_sentry
   ```

2. View the inspection plugin status.

   ```shell
   sentryctl status bmc_ras_sentry
   ```

   The status RUNNING indicates that the plugin is running, and EXITED indicates that it has exited.

3. View alarm information.

   ```shell
   sentryctl get_alarm bmc_ras_sentry -s 1 -d
   ```

   For the usage of the `sentryctl get_alarm` command, see [Installation and Usage](./installation_and_usage.md).

   Example:

   ```shell
    [
        {
            "alarm_id": 1015,
            "alarm_type": "ALARM_TYPE_OCCUR",
            "alarm_level": "MINOR_ALM",
            "timestamp": "2026-03-05 09:55:31",
            "alarm_info": {
                "alarm_source": "bmc_ras_sentry",
                "id": "0101",
                "bmc_id": "0x02000009",
                "level": 1,
                "time": "2026-03-02 11:25:44",
                "disk_info": {
                    "physical_disk": "034QVV10P8100491",
                    "logical_disk": "sda",
                }
            }
        }
    ]
   ```

   ```shell
    [
        {
            "alarm_id": 1015,
            "alarm_type": "ALARM_TYPE_OCCUR",
            "alarm_level": "MINOR_ALM",
            "timestamp": "2026-03-25 13:35:27",
            "alarm_info": {
                "alarm_source": "bmc_ras_sentry",
                "id": "0201",
                "bmc_id": "0x0800004B",
                "level": 2,
                "time": "2026-03-25 08:17:28",
                "raid_info": {
                    "raid_id": "2102313XXFFSNB001957",
                    "disk_info": [
                        {
                            "physical_disk": "034QVV10P8100491",
                            "logical_disk": "sda",
                        },
                        {
                            "physical_disk": "034QVV10P8100490",
                            "logical_disk": "sdb",
                        }
                    ]
                }
            }
        }
    ]
   ```

   ```shell
    [
        {
            "alarm_id": 1015,
            "alarm_type": "ALARM_TYPE_OCCUR",
            "alarm_level": "MINOR_ALM",
            "timestamp": "2026-03-25 13:35:27",
            "alarm_info": {
                "alarm_source": "bmc_ras_sentry",
                "id": "0301",
                "bmc_id": "0x01000017",
                "level": 3,
                "time": "2026-03-25 08:17:28",
                "ram_info": {
                    "ram_id": "1",
                }
            }
        }
    ]
   ```

   ```shell
    [
        {
            "alarm_id": 1015,
            "alarm_type": "ALARM_TYPE_OCCUR",
            "alarm_level": "MINOR_ALM",
            "timestamp": "2026-03-25 13:35:27",
            "alarm_info": {
                "alarm_source": "bmc_ras_sentry",
                "id": "0401",
                "bmc_id": "0x0000001D",
                "level": 3,
                "time": "2026-03-25 08:17:28",
                "cpu_info": {
                    "cpu_id": "1",
                }
            }
        }
    ]
   ```

   The fields in the output are described as follows:

   | Field | Description |
   | --- | --- |
   | alarm_id | ID of the user-reported alarm. The fixed value of the bmc_ras_sentry_plugin is 1015. |
   | alarm_type | Alarm reporting type. The alarm type of the bmc_ras_sentry_plugin is ALARM_TYPE_OCCUR, which indicates that an alarm is generated. |
   | alarm_level | Alarm level. The alarm level of the bmc_ras_sentry_plugin is MINOR_ALM, which indicates that an exception exists in the system. |
   | timestamp | Time when the alarm is reported. |
   | alarm_info | Detailed alarm content, customized by the bmc_ras_sentry_plugin. |

   The fields in alarm_info are described as follows:

   | Field | Description |
   | --- | --- |
   | alarm_source | Name of the alarm plugin. The fixed value of the bmc_ras_sentry_plugin is bmc_ras_sentry. |
   | id | Alarm event ID defined inside the bmc_ras_sentry_plugin (for specific event IDs, see the BMC Alarm Event Dictionary). |
   | bmc_id | Alarm ID defined on the BMC. |
   | level | Alarm level. 0: normal, 1: minor, 2: major, 3: critical. |
   | time | Time when the alarm is generated. |
   | disk_info | Hard disk content. Field specific to hard disk type alarms. |
   | raid_info | RAID card content. Field specific to RAID card type alarms. |
   | ram_info | Memory content. Field specific to memory type alarms. |
   | cpu_info | CPU content. Field specific to CPU type alarms. |

   The fields in disk_info are described as follows:

   | Field | Description |
   | --- | --- |
   | physical_disk | SN of the physical disk, which uniquely identifies a physical disk. |
   | logical_disk | Logical disk identifier, indicating the hard disk identifier displayed on the OS, for example, sda. |

   The fields in raid_info are described as follows:

   | Field | Description |
   | --- | --- |
   | raid_id | SN of the RAID card. |
   | disk_info | Hard disk content, that is, information about each hard disk under the RAID card. For details about the fields, see the description of the fields in disk_info. |

   The fields in ram_info are described as follows:

   | Field | Description |
   | --- | --- |
   | ram_id | Memory module number. |

   The fields in cpu_info are described as follows:

   | Field | Description |
   | --- | --- |
   | cpu_id | CPU number. |

4. Stop the inspection.

   ```shell
   sentryctl stop bmc_ras_sentry
   ```

5. View the inspection result.

   After the inspection is stopped, you can view the inspection result information:

   ```shell
   sentryctl get_result bmc_ras_sentry
   ```
