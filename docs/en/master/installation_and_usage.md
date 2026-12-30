# Installing sysSentry

## OS

Current openEuler version.

## Environment Setup

- Install the OS corresponding to the current openEuler version. For details, see [Installation Guide](https://docs.openeuler.org/en/docs/24.03_LTS_SP3/server/installation_upgrade/installation/installation_guide.html).

- The root permission is required for installing `sysSentry`.

## Configuring a Yum Repository

Create a `.repo` file in `/etc/yum.repos.d/` (for example, `/etc/yum.repos.d/openEuler.repo`). Then, open it with an editor and add the following content:

**AArch64 architecture:**

```conf
[openEuler-{version}]
name=openEuler-{version}
baseurl=http://repo.openeuler.org/openEuler-{version}/everything/aarch64/
enabled=1
gpgcheck=1
gpgkey=http://repo.openeuler.org/openEuler-{version}/everything/aarch64/RPM-GPG-KEY-openEuler

[openEuler-{version}-update]
name=openEuler-{version}-update
baseurl=http://repo.openeuler.org/openEuler-{version}/update/aarch64/
enabled=1
gpgcheck=0
```

**x86_64 architecture:**

```conf
[openEuler-{version}]
name=openEuler-{version}
baseurl=http://repo.openeuler.org/openEuler-{version}/everything/x86_64/
enabled=1
gpgcheck=1
gpgkey=http://repo.openeuler.org/openEuler-{version}/everything/x86_64/RPM-GPG-KEY-openEuler

[openEuler-{version}-update]
name=openEuler-{version}-update
baseurl=http://repo.openeuler.org/openEuler-{version}/update/x86_64/
enabled=1
gpgcheck=0
```

## Installing sysSentry

```sh
yum install sysSentry libxalarm -y
```

# Using sysSentry

## Starting the Inspection Framework

```sh
systemctl start sysSentry
systemctl start xalarmd
# After the command is executed successfully, you can run the status command to check whether the status is running.
systemctl status sysSentry
systemctl status xalarmd
```

## Configuring an Inspection Task

The `sysSentry` inspection framework manages inspection tasks in the form of inspection modules. Each module is defined by a corresponding `.mod` configuration file in the `/etc/sysSentry/tasks/` directory. The name of the inspection module is the same as the name of its `.mod` file, which is used to configure the running parameters of the inspection task.

## Managing Inspection Tasks

### Start a Specified Inspection Task

```sh
sentryctl start <module_name>
```

### Stop a Specified Inspection Task

```sh
sentryctl stop <module_name>
```

### List All Loaded Inspection Tasks and Their Status

```sh
sentryctl list
```

Example:

![](figures/sentryctl_list.png)

### Query the Status of a Specified Inspection Task

```sh
sentryctl status <module_name>
```

Inspection status output:

| Status| Description|
| --- | --- |
| RUNNING | The inspection task is running. |
| WAITING | This status is exclusive to `period` inspection tasks, indicating that the `period` inspection task is waiting to be scheduled for its next execution. |
| EXITED | The inspection task has not yet started, or a `oneshot` inspection task has finished execution and exited normally (with an exit code of 0). |
| NONZERO_EXITED | A `oneshot` inspection task has finished execution and exited normally (with a non-zero exit code). This status is exclusive to `oneshot` inspection tasks. |
| FAILED | The inspection task fails to start, or does not exit normally.|

### Reload the Configuration of a Specified Task

```sh
sentryctl reload <module_name>
```

### Query the Inspection Result of a Specified Inspection Task

```sh
sentryctl get_result <module_name>
```

The command output is in JSON format. The content format is as follows:

```json
{
    "result": "xxx",
    "start_time": "YY-mm-DD HH:MM:SS",
    "end_time": "YY-mm-DD HH:MM:SS",
    "error_msg" : "xxx",
    "details":{} #The details vary depending on the inspection task. The specific information is provided by the corresponding inspection module.
}
```

The mapping between `result` and `error_msg` is as follows:

| result | Corresponding error_msg Information |
| --- | --- |
| PASS | "" |
| SKIP | "not supported.maybe some rpm package not be installed." |
| FAIL | "FAILED. config may be incorrect or the command may be invalid/killed!" |
| MINOR_ALM |"the command output shows that the status is 'INFO' or 'GENERAL_WARN'."  |
| MAJOR_ALM | "the command output shows that the status is 'WARN' or 'IMPORTANT_WARN'." |
| CRITICAL_ALM | "the command output shows that the status is 'FAIL' or 'EMERGENCY_WARN'." |

#### Note

This feature relies on the plugin implementation. If the plugin does not report the result to the `sysSentry` service, the `get_result` function of this plugin is unavailable. The plugin can report the result by using the `report_result()` interface.

### Querying the Alarm Information of a Specified Inspection Task

```sh
sentryctl get_alarm <module_name> [options]
```

The optional parameters and their descriptions are as follows:

| Parameter | Description |
| --- | --- |
| -s TIME_RANGE, --time_range TIME_RANGE | Displays the alarm information within a user-specified time range. `TIME_RANGE` is an integer in seconds, ranging from 0 to 2^31-1. The default value is 10, that is, the alarm information within 10 seconds is displayed. |
| -d, --detailed | Prints detailed alarm information. |

The command output is in JSON format. The content format is as follows:

```json
 [
     {
         "alarm_id": xxx,
         "alarm_type": "ALARM_TYPE_OCCUR",
         "alarm_level": "MINOR_ALM",
         "timestamp": "YY-mm-DD HH:MM:SS",
         "alarm_info": { }
     }
 ]
```

Description of `alarm_type` values:

| Value | Description |
| --- | --- |
| ALARM_TYPE_OCCUR | Indicates that an alarm is generated. |
| ALARM_TYPE_RECOVER | Indicates that a fault/alarm is recovered. |

Description of `alarm_level` values:

| Value | Description |
| --- | --- |
| MINOR_ALM | Minor alarm. |
| MAJOR_ALM | Major alarm. |
| CRITICAL_ALM | Critical alarm. |

#### Note

1. This feature relies on the plugin implementation. If the plugin does not report alarm information to the `sysSentry` service, the `get_alarm` function of this plugin is unavailable. The plugin can report the result by using the `xalarm_Report()` or `xalarm_report()` interface, which are the C interface and Python interface provided by the `xalarmd` service, respectively.
2. This feature relies on the plugin configuration. The `alarm_id` must be configured in the `.mod` file of the plugin, and this ID must be consistent with the ID passed when the plugin calls the `xalarm_Report()` or `xalarm_report()` function. Otherwise, the `get_alarm` function of the plugin is unavailable.
3. The `alarm_id` cannot be duplicated with the `alarm_id` of other plugins; otherwise, the function will not function properly.

# FAQs

- If the `sysSentry` service is started and stopped frequently within a short period, error message `RuntimeError: reentrant call inside <_io.BufferedWriter name='</var/run/sysSentry/sysSentry.pid>'>` appears in the startup logs. Does this affect the functionality?

    Starting the `sysSentry` service and then stopping it within a short period causes a termination signal to be received before the `sysSentry` initialization process has finished, which may trigger the `sig_handler` flow twice. If the first flow happens to be executing `close()` when the second `sig_handler` flow is triggered, a `RuntimeError` will be raised. This issue does not affect normal functionality. It is recommended that users do not immediately stop the `sysSentry` service after starting it.
