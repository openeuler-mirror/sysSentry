# CPU Fault Inspection Plugin

## Hardware Specifications

- Only the AArch64 architecture is supported.

## Usage Restrictions

- For latency-sensitive services, enabling this inspection feature is not recommended.

  When the STL inspection program runs, the `cpu_utility` parameter sets the upper limit of its CPU utilization to limit the impact on service performance. Under normal circumstances, the performance impact of STL inspection is comparable to this configured value, for example, when `cpu_utility` is set to 1%, the CPU utilization is capped at 1% and the performance impact is also approximately 1%. However, for latency-sensitive services, the actual performance impact can be far greater than this CPU utilization cap, for example, when `cpu_utility` is set to 5%, it may double the P99 latency of NIC RDMA services.

## Installing the Plugin

### Prerequisites

The sysSentry inspection framework has been installed by referring to [Installation and Usage](./installation_and_usage.md).

### Installing the Software Package

```sh
yum install cpu_sentry ipmitool libxalarm -y
```

### Loading Kernel Modules

```sh
modprobe cpu_inspect
modprobe inspector-atf
```

## CPU Inspection Parameter Configuration

The CPU fault inspection task configuration is saved in `/etc/sysSentry/plugins/cpu_sentry.ini`.

- Configuration Item Description

| Plugin Configuration Parameter | Default Value | Value Range | Description |
| --- | --- | --- | --- |
| cpu_list | default | CPU core ID list in the test environment | CPU list for fault inspection |
| patrol_second | 60 | Integer greater than 0 | Inspection timeout, in seconds |
| cpu_utility | 100 | Integer from 1 to 100 (including 1 and 100) | Maximum CPU utilization allowed for the inspection program to run |

- Configuration Example

```ini
[args]
cpu_list = default
patrol_second = 60
cpu_utility = 100
```

## Loading the CPU Inspection Task

Before starting the CPU inspection task, you need to load the CPU inspection task first. Run `sentryctl reload cpu_sentry` to load the CPU inspection task.

![Figure description](figures/load_cpu_sentry.png)

## Starting the CPU Inspection Task

Run `sentryctl start cpu_sentry` to start the CPU inspection task.

## Viewing the CPU Inspection Status

Run `sentryctl status cpu_sentry` to view the CPU inspection task status.

## Stopping the CPU Inspection Task

Run `sentryctl stop cpu_sentry` to stop the running CPU inspection task.

## Viewing the CPU Inspection Result

Command to obtain the inspection result: `sentryctl get_result cpu_sentry`. For the command output, see the get_result interface description. The details are as follows:

```json
{
    ... ...
    "details": {
        "code":0,
        "msg":"xxx",
        "isolated_cpulist":"xxx"
    }
}
```

The fields in details are described as follows:

| Key | Description |
| --- | --- |
| code | Error code returned by the CPU inspection task, integer. The error codes and possible causes are as follows: <br> 0: No problem found on all CPUs. <br> 1001: CPU 0 has a problem and cannot be isolated. <br> 1002: Some CPUs have problems, and the faulty cores are successfully isolated. <br> 1003: Invalid configuration parameter. <br> 1004: Inspection program execution error. <br> 1005: Inspection program killed. |
| msg | String, error description. |
| isolated_cpulist | String, list of isolated faulty cores, for example: "10-13,15-18". |

For example, if patrol_second is set to -1 and the inspection task is started, the result is as follows:

![Figure description](figures/result-invalid-params.png)

## Viewing the CPU Inspection Log

The CPU inspection task log is recorded in the `/var/log/sysSentry/cpu_sentry.log` file, mainly recording error information. For example, if an illegal parameter value is configured in the configuration file, the following log content is recorded:

```sh
[root@localhost ~]# cat /var/log/sysSentry/cpu_sentry.log
ERROR:root:config 'cpu_list' (value [1--3]) is invalid in cpu_sentry.ini !
[root@localhost ~]#
```

## FAQs

- When invalid parameters are configured and the `sentryctl start cpu_sentry` command is called, the CPU inspection is not executed, but the exit status of the command is 0, indicating that the command is executed successfully. Is this normal, and why?

  The sentryctl command is used to manage inspection tasks, and its exit status is independent of the execution status of the inspection task. The sentryctl process and the inspection task process run asynchronously and do not affect each other. When you run `sentryctl start cpu_sentry`, you are delivering the CPU inspection task. A command exit status of 0 indicates that the task is delivered successfully, but does not mean that the CPU inspection task is executed successfully. Before the CPU fault inspection is performed, the inspection task checks whether the task configuration parameters are legal. If there are illegal parameters in the CPU inspection task configuration file, the inspection task exits directly, and the check result is reflected in the inspection task execution result. You can run `sentryctl get_result cpu_sentry` to obtain the inspection task execution result, as shown in the following figure:

  ![Figure description](figures/return-code-invalid-params.png)

- The inspector-atf module fails to be inserted and the message `Operation not supported` is displayed. Why?

  This is because the current BIOS version does not support CPU fault inspection. You can view the dmesg log to obtain the related log information. For example:

  ![Figure description](figures/bios-not-support-cpu-inspec.PNG)

- The difference between end_time and start_time in the inspection result exceeds 1s. Why?

  The CPU inspection allows only one task to run at a time. Therefore, before starting the CPU inspection task, the pgrep command is called to check whether a CPU inspection process is already running in the test environment. The time consumption of the pgrep command varies in different environments, and the timeout of end_time - start_time is mainly the time consumption of the pgrep command.
