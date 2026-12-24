// SPDX-License-Identifier: GPL-2.0-only
/*
 * Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
 * Description: injection test for ALL sentry abnormal-event reporting paths
 * Author: sxt1001
 * Create: 2026-11-21
 *
 * Exercises every abnormal-event type the sentry driver reports upward
 * (SMH_VERSION_MINOR in sentry_report_comm.h):
 *
 *   local  (-> /dev/sentry_msg_helper via smh_message_send):
 *     (1) oom        lowmem_notifier_callback()      [reclaim notifier]
 *     (2) poweroff   acpi_power_notifier_callback()  [ACPI power notifier]
 *     (3) ub_link    link_event_handler()             [EXPORTED, share-port cb]
 *   remote (-> peer nodes via URMA/UVB):
 *     (4) panic      panic_handler()                  [panic notifier]
 *     (5) reboot     kernel_reboot_handler()          [reboot notifier]
 *
 * Design (per the two requirements):
 *  - "the test should not care about the per-event switch; the user enables the
 *    switches themselves through the sentry driver's existing facilities": every
 *    reporter callback first checks a per-event enable flag (g_oom_enable /
 *    g_power_off_enable / ... / sentry_client_ctx.panic_enable) and no-ops when
 *    it is off. This module does NOT touch those switches -- the user enables the
 *    ones they want via the reporter's own proc files
 *        (e.g. echo on > /proc/sentry_reporter/oom ,
 *              echo on > /proc/sentry_remote_reporter/panic)
 *    before triggering. If a switch is off the callback simply no-ops on its
 *    enable check, which still exercises the call path up to that point.
 *  - "the test only constructs the callback's input params and calls the
 *    callback; cna/eid/peer/hardware stay the user's job": each event resolves
 *    its callback at runtime and invokes it with one hardcoded sub-type. It
 *    does NOT configure cna/eid/UB hardware / peer. For panic/reboot the
 *    callback therefore no-ops (returns early) unless the user has configured a
 *    reachable peer; for ub_link it no-ops unless real UB hardware is present
 *    (the user-enabled link_event then has no share ports to report on).
 *
 * The callback itself (panic_handler / lowmem_notifier_callback / ...) is
 * resolved at runtime via the standard kprobe trick, the same approach as
 * sentry_local_ras_test.c (commit 550a0f69e): none of these callbacks (except
 * link_event_handler) is exported, and kallsyms_lookup_name() is not exported
 * to modules either (since v5.7; OLK-6.6 inherits this). So the address is
 * obtained by arming a kprobe on the symbol name -- register_kprobe(.symbol_name)
 * resolves it through the core kallsyms path, which scans the loaded module's
 * FULL symbol table (not only its exports), so non-exported / static callbacks
 * are found -- reading kp.addr, then removing the probe. Resolution is done
 * per-inject so a sentry module can be reloaded without leaving a stale pointer.
 *
 * Usage:
 *   0) ensure CONFIG_KPROBES=y and CONFIG_KALLSYMS=y
 *   1) modprobe sentry_reporter        # local events (1-3)
 *   2) modprobe sentry_remote_reporter # remote events (4-5); needs UB_URMA
 *   3) enable the per-event switch(es) you want via the reporter's own proc:
 *        echo on > /proc/sentry_reporter/{oom,power_off,link_event}
 *        echo on > /proc/sentry_remote_reporter/{panic,kernel_reboot}
 *      (only for panic/reboot) also configure cna/eid + reachable peer under
 *        /proc/sentry_remote_reporter/{cna,eid,uvb_comm,urma_comm}
 *   4) modprobe sentry_event_test
 *   5) echo <event> > /proc/sentry_test/test_event
 *      cat   /proc/sentry_test/test_event   # list events + notes
 *
 *   <event> in: oom | poweroff | ub_link | panic | reboot | all
 *               ("all" fires the non-blocking software-only local events)
 *
 *   Auto-fire one event at load:  modprobe sentry_event_test event=oom
 *
 * Observe delivery:
 *   - local events: read /dev/sentry_msg_helper (and/or dmesg pr_info)
 *   - remote events: a configured peer receives the URMA/UVB binary msg
 *
 * Per-event notes (also printed by `cat test_event`):
 *   oom        non-blocking; async (ack=false)
 *   poweroff   BLOCKS ~reboot_timeout_ms for a userspace ack -- run the
 *              sysSentry daemon so it acks fast
 *   ub_link    needs real UB hardware (the link_event enable runs share-port
 *              init via ub_get_bus_controller; without HW it stays off)
 *   panic      needs user cna/eid + peer to actually send; sets
 *              is_in_panic_status (persists until reload); may block
 *              ~panic_timeout_ms for an ack
 *   reboot     needs user cna/eid + peer to send; on success calls
 *              sentry_remote_server_cleanup() -- reload sentry_remote_reporter
 *              afterwards
 */

#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/init.h>
#include <linux/types.h>
#include <linux/notifier.h>
#include <linux/kprobes.h>
#include <linux/uaccess.h>
#include <linux/proc_fs.h>
#include <linux/string.h>
#include <linux/slab.h>
#include <linux/mm.h>		/* struct reclaim_notify_data, enum reclaim_reason */

#define TEST_PDIR	"sentry_test"
#define TEST_PFILE	"test_event"

/* ---- per-event handler signatures (matched to the production callbacks) ---- */
typedef int (*ub_link_fn_t)(u16, unsigned int, int);

static int noop_pre_handler(struct kprobe *p, struct pt_regs *regs)
{
	return 0;
}

/**
 * resolve_sym - resolve a (possibly non-exported / static) module symbol to its
 *		 runtime address via the kprobe trick.
 * @name: symbol name to resolve
 *
 * kallsyms_lookup_name() is not exported to modules (since v5.7), so it cannot
 * be called directly. register_kprobe(.symbol_name) resolves the name through
 * the core kernel's kallsyms path, which scans the loaded module's FULL symbol
 * table (not only exports), so non-exported and static module symbols are found
 * too. The probe is armed only long enough to read kp.addr, then removed.
 *
 * Return: the function address, or NULL on failure (CONFIG_KPROBES off, target
 * module not loaded, or symbol blacklisted for kprobes).
 */
static void *resolve_sym(const char *name)
{
	struct kprobe kp = {
		.symbol_name = name,
		.pre_handler = noop_pre_handler,
	};
	void *addr = NULL;
	int ret;

	ret = register_kprobe(&kp);
	if (ret < 0) {
		pr_err("sentry_event_test: register_kprobe(\"%s\") failed: %d\n",
		       name, ret);
		pr_err("sentry_event_test: ensure CONFIG_KPROBES=y and the target module is loaded\n");
		return NULL;
	}

	addr = (void *)kp.addr;
	unregister_kprobe(&kp);

	if (!addr)
		pr_err("sentry_event_test: resolved address of \"%s\" is NULL\n",
		       name);
	return addr;
}

/* =========================================================================
 * (1) oom -- lowmem_notifier_callback() [static, reclaim notifier chain]
 *     Hardcoded sub-type: RR_KSWAPD on nid 0, async (sync=false => ack=false =>
 *     smh_message_send returns at once, no blocking).
 * ========================================================================= */
static void inject_oom(void)
{
#ifdef CONFIG_RECLAIM_NOTIFY
	struct reclaim_notify_data *data;
	notifier_fn_t fn;

	fn = (notifier_fn_t)resolve_sym("lowmem_notifier_callback");
	if (!fn)
		return;

	data = kzalloc(sizeof(*data), GFP_KERNEL);
	if (!data) {
		pr_err("sentry_event_test: oom: kzalloc reclaim_notify_data failed\n");
		return;
	}

	/* one hardcoded sub-type: RR_KSWAPD on nid 0, async.
	 * reason <= RR_HUGEPAGE_RECLAIM so lowmem_notifier_callback does not
	 * drop it; sync=false so smh_message_retry_send(ack=false) returns
	 * after a single smh_message_send (no ack wait).
	 */
	data->nr_nid = 1;
	data->nid[0] = 0;
	data->sync = false;
	data->reason = RR_KSWAPD;
	data->nr_freed = 0;

	pr_info("sentry_event_test: inject oom (reason=RR_KSWAPD nid=0 sync=false)\n");
	(void)fn(NULL, 0, data);
	pr_info("sentry_event_test: oom path exercised\n");

	kfree(data);
#else
	pr_err("sentry_event_test: oom inject needs CONFIG_RECLAIM_NOTIFY (struct reclaim_notify_data)\n");
#endif
}

/* =========================================================================
 * (2) poweroff -- acpi_power_notifier_callback() [static, ACPI power notifier].
 *     @action and @data are unused by the callback. ack is hardcoded true, so
 *     this BLOCKS up to ~reboot_timeout_ms waiting for a userspace ack -- run
 *     the sysSentry daemon so it acks fast.
 * ========================================================================= */
static void inject_poweroff(void)
{
	notifier_fn_t fn;

	fn = (notifier_fn_t)resolve_sym("acpi_power_notifier_callback");
	if (!fn)
		return;

	pr_info("sentry_event_test: inject poweroff (blocks ~reboot_timeout_ms for userspace ack)\n");
	(void)fn(NULL, 0, NULL);
	pr_info("sentry_event_test: poweroff path exercised\n");
}

/* =========================================================================
 * (3) ub_link -- link_event_handler() [EXPORT_SYMBOL_GPL, share-port cb].
 *     Resolved the same way as the others so the module has no link-time
 *     dependency on sentry_reporter.ko. Hardcoded sub-type: LINK_DOWN on
 *     port_id=0 scna=0. Needs g_link_event_enable on, which the link_event
 *     "on" enable only achieves when real UB hardware is present.
 * ========================================================================= */
static void inject_ub_link(void)
{
	ub_link_fn_t fn;

	fn = (ub_link_fn_t)resolve_sym("link_event_handler");
	if (!fn)
		return;

	pr_info("sentry_event_test: inject ub_link (port_id=0 scna=0 event=LINK_DOWN)\n");
	(void)fn(0, 0, 0 /* UB_PORT_EVENT_LINK_DOWN */);
	pr_info("sentry_event_test: ub_link path exercised\n");
}

/* =========================================================================
 * (4) panic -- panic_handler() [panic notifier, in sentry_remote_reporter.ko].
 *     Needs user cna/eid + a reachable peer to actually send; otherwise returns
 *     early. Sets is_in_panic_status (persists until reload) and may block up
 *     to panic_timeout_ms for an ack.
 * ========================================================================= */
static void inject_panic(void)
{
	notifier_fn_t fn;

	fn = (notifier_fn_t)resolve_sym("panic_handler");
	if (!fn)
		return;

	pr_info("sentry_event_test: inject panic (needs cna/eid+peer; sets is_in_panic_status; may block)\n");
	(void)fn(NULL, 0, NULL);
	pr_info("sentry_event_test: panic path exercised\n");
}

/* =========================================================================
 * (5) reboot -- kernel_reboot_handler() [reboot notifier, in
 *     sentry_remote_reporter.ko]. Needs user cna/eid + a reachable peer to
 *     actually send. When a peer IS reachable the handler calls
 *     sentry_remote_server_cleanup() (destroys the remote workqueue / UVB
 *     callback) -- reload sentry_remote_reporter afterwards.
 * ========================================================================= */
static void inject_reboot(void)
{
	notifier_fn_t fn;

	fn = (notifier_fn_t)resolve_sym("kernel_reboot_handler");
	if (!fn)
		return;

	pr_warn("sentry_event_test: inject reboot (needs cna/eid+peer; calls sentry_remote_server_cleanup on success -- reload sentry_remote_reporter afterwards)\n");
	(void)fn(NULL, 0, NULL);
	pr_info("sentry_event_test: reboot path exercised\n");
}

/* ---- event table ---- */
struct event_entry {
	const char *name;
	const char *note;
	void (*inject)(void);
};

static const struct event_entry events[] = {
	{ "oom",        "non-blocking; async (ack=false)",            inject_oom },
	{ "poweroff",   "BLOCKS ~reboot_timeout_ms for userspace ack", inject_poweroff },
	{ "ub_link",    "needs real UB hardware",                      inject_ub_link },
	{ "panic",      "needs cna/eid+peer; may block; sets is_in_panic_status",   inject_panic },
	{ "reboot",     "needs cna/eid+peer; cleanup on success -- reload remote",  inject_reboot },
};

/* non-blocking software-only local events fired by the "all" shorthand.
 * poweroff blocks for an ack; panic/reboot block + are destructive; ub_link
 * needs real hardware -- all excluded from "all".
 */
static const char * const all_events[] = { "oom" };

static const struct event_entry *find_event(const char *name)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(events); i++)
		if (strcmp(events[i].name, name) == 0)
			return &events[i];
	return NULL;
}

static void fire_event(const char *name)
{
	const struct event_entry *e = find_event(name);

	if (!e) {
		pr_err("sentry_event_test: unknown event '%s'\n", name);
		return;
	}

	pr_info("sentry_event_test: === firing event '%s' ===\n", name);
	e->inject();
	pr_info("sentry_event_test: === event '%s' done ===\n", name);
}

static void fire_named(const char *name)
{
	int i;

	if (strcmp(name, "all") == 0) {
		for (i = 0; i < ARRAY_SIZE(all_events); i++)
			fire_event(all_events[i]);
	} else {
		fire_event(name);
	}
}

/* ---- proc interface ---- */
static struct proc_dir_entry *g_test_dir;
static char g_help[4096];

static ssize_t test_event_read(struct file *file, char __user *buf,
			       size_t count, loff_t *ppos)
{
	return simple_read_from_buffer(buf, count, ppos, g_help, strlen(g_help));
}

static ssize_t test_event_write(struct file *file, const char __user *ubuf,
				size_t cnt, loff_t *ppos)
{
	char kbuf[32] = {0};
	size_t len;

	if (cnt == 0 || cnt >= sizeof(kbuf))
		return -EINVAL;

	if (copy_from_user(kbuf, ubuf, cnt))
		return -EFAULT;

	if (kbuf[cnt - 1] == '\n')
		kbuf[cnt - 1] = '\0';

	/* trim trailing whitespace */
	len = strlen(kbuf);
	while (len > 0 && (kbuf[len - 1] == ' ' || kbuf[len - 1] == '\t' ||
			   kbuf[len - 1] == '\r'))
		kbuf[--len] = '\0';

	if (len == 0)
		return -EINVAL;

	fire_named(kbuf);
	return cnt;
}

static const struct proc_ops test_event_proc_ops = {
	.proc_read	= test_event_read,
	.proc_write	= test_event_write,
};

/* ---- module param: auto-fire one event at load ---- */
static char *event;
module_param(event, charp, 0);
MODULE_PARM_DESC(event,
	"auto-fire one event at load (oom|poweroff|ub_link|panic|reboot|all)");

static int __init sentry_event_test_init(void)
{
	int i, off = 0;

	g_test_dir = proc_mkdir(TEST_PDIR, NULL);
	if (!g_test_dir)
		return -ENOMEM;

	if (!proc_create(TEST_PFILE, 0644, g_test_dir, &test_event_proc_ops)) {
		proc_remove(g_test_dir);
		return -ENOMEM;
	}

	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"sentry event injection test (all 5 reporting paths)\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"requires: CONFIG_KPROBES=y, CONFIG_KALLSYMS=y, sentry_reporter.ko"
		" (+ sentry_remote_reporter.ko for panic/reboot)\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"usage: echo <event> > /proc/%s/%s\n", TEST_PDIR, TEST_PFILE);
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"  enable the per-event switch yourself via the reporter's own proc:\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"    echo on > /proc/sentry_reporter/{oom,power_off,link_event}\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"    echo on > /proc/sentry_remote_reporter/{panic,kernel_reboot}\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"  the test only constructs the callback's input params and calls it;\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"  cna/eid/peer/UB hardware stay your job.\n");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"  <event> = one hardcoded sub-type per path (coverage not intended):\n");
	for (i = 0; i < ARRAY_SIZE(events); i++)
		off += scnprintf(g_help + off, sizeof(g_help) - off,
			"  %-11s : %s\n", events[i].name, events[i].note);
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"  all         : fire non-blocking software-only local events (%s)\n",
		"oom");
	off += scnprintf(g_help + off, sizeof(g_help) - off,
		"\nobserve: local -> /dev/sentry_msg_helper + dmesg;"
		" remote -> peer via URMA/UVB\n");

	pr_info("sentry_event_test: loaded; echo <event> > /proc/%s/%s\n",
		TEST_PDIR, TEST_PFILE);

	if (event)
		fire_named(event);

	return 0;
}

static void __exit sentry_event_test_exit(void)
{
	proc_remove(g_test_dir);
	pr_info("sentry_event_test: unloaded\n");
}

module_init(sentry_event_test_init);
module_exit(sentry_event_test_exit);

MODULE_LICENSE("GPL");
MODULE_AUTHOR("sxt1001");
MODULE_DESCRIPTION("sentry abnormal-event reporting injection test (all 5 paths)");

