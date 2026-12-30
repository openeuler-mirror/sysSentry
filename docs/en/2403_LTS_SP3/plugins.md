# Plugin Introduction

The `sysSentry` inspection framework manages various inspection capabilities, all of which are implemented as plugins. Different plugins support different inspection functions. The plugins currently provided by `sysSentry` are as follows:

- Slow I/O plugin: Performs slow drive fault detection. When the inspection plugin detects a slow drive in the system, it reports the results to the `xalarmd` service. Users can view alarm results by subscribing to alarms or using the `get_alarm` command.

- sentry_msg_monitor: Implements monitoring and reporting for events such as `panic`, `reboot`, BMC power-off, OOM, UB memory faults, and link events.

- bmc_ras_sentry_plugin: Obtains various RAS alarm information from the BMC. When the plugin detects a BMC RAS alarm, it reports the result to the `xalarmd` service.

- CPU fault inspection plugin: Implements online CPU inspection and faulty core isolation.
