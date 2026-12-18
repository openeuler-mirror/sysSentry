/*
 * Copyright (c) 2025 Huawei Technologies Co., Ltd.
 * sysSentry is licensed under the Mulan PSL v2.
 * You can use this software according to the terms and conditions of the Mulan PSL v2.
 * You may obtain a copy of Mulan PSL v2 at:
 *     http://license.coscl.org.cn/MulanPSL2
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
 * PURPOSE.
 * See the Mulan PSL v2 for more details.

 * Description: sentry msg monitor
 * Author: Luckky
 * Create: 2025-02-18
 */

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <string.h>
#include <errno.h>
#include <pthread.h>
#include <time.h>
#include <json-c/json.h>
#include <libobmm.h>
#include <ub/sentry/smh_common_type.h>

#include "register_xalarm.h"
#include "log_utils.h"
#include "ub_fault_lib.h"
#include "bmc_log_lib.h"

#define TOOL_NAME "sentry_msg_monitor"
#define SMH_DEV_PATH "/dev/sentry_msg_helper"
#define PID_FILE_PATH "/var/run/"TOOL_NAME".pid"
#define ID_LIST_LENGTH 4  // reboot oom panic kernel_reboot
#define MSG_STR_MAX_LEN 1024
#define DEFAULT_LOG_LEVEL LOG_INFO
#define MAX_RETRY_NUM 3
#define RETRY_PERIOD 1
#define READ_ERR_LOG_INTERVAL 5
#define XALARM_GENERAL_MSG_ITEM_CNT 2 // msgid_res
#define XALARM_PANIC_MSG_ITEM_CNT 4 // msgid_{cna:cna,eid:eid}_res
#define PHYS_ADDR_HEX_STR_MAX_LEN 20
#define UINT_STRING_MAX_LEN 16
#define VAL_BITS_BIN_STR_MAX_LEN 33 /* __u32 val_bits -> 32 binary digits + '\0' */

/*
 * The main version of the sentry driver.
 * It increases by 1 whenever there is an interface change in the Sentry driver or sysSentry package
 */
#define SMH_VERSION_MAJOR  1
/*
 * Defined as the number of message types supported for reporting by the sentry driver.
 * The current Sentry driver supports reporting the following types of abnormal event msg:
 * (1) panic
 * (2) reboot
 * (3) poweroff
 * (4) oom
 * (5) ub mem err
 * (6) ub link
 * (7) TX信用证耗尽事件 (NL SSU link credit overtime error)
 */
#define SMH_VERSION_MINOR  7

/*
 * Version policy:
 *   - MAJOR: must match between kernel and userspace; mismatch = refuse to run.
 *   - MINOR: kernel > userspace means new features added in kernel, user app can't process new msg.
 *            kernel < userspace means userspace expects features the kernel lacks.
 *            mismatch = warning log and start to run.
 */
static int check_kernel_compat(int fd)
{
    struct smh_version_info kver = {0};
    int ret;

    ret = ioctl(fd, SMH_VERSION_CHECK, &kver);
    if (ret < 0) {
        logging_warn("Kernel sentry driver version check failed (ioctl ret=%d). "
                      "Driver may be too old (no SMH_VERSION_CHECK support) or not loaded."
                      "Suggest downgrade sentry_msg_monitor or upgrade kernel\n", ret);
        return 0;
    }

    if (kver.major != SMH_VERSION_MAJOR) {
        logging_error("Major version mismatch: kernel=%d.%d, userspace=%d.%d. "
                      "Major version must match, refusing to start.\n",
                      kver.major, kver.minor, SMH_VERSION_MAJOR, SMH_VERSION_MINOR);
        return -1;
    }

    if (kver.minor < SMH_VERSION_MINOR) {
        logging_warn("Minor version mismatch: kernel=%d.%d, userspace=%d.%d. "
                     "Minor versions are recommended to match, otherwise some features cannot be used."
                     "Suggest users upgrade the kernel to solve version mismatch issues\n",
                     kver.major, kver.minor, SMH_VERSION_MAJOR, SMH_VERSION_MINOR);
    } else if (kver.minor > SMH_VERSION_MINOR) {
        logging_warn("Minor version mismatch: kernel=%d.%d, userspace=%d.%d. "
                     "Minor versions are recommended to match, otherwise some features cannot be used."
                     "Suggest users upgrade the sentry_msg_monitor to solve version mismatch issues\n",
                     kver.major, kver.minor, SMH_VERSION_MAJOR, SMH_VERSION_MINOR);
    } else {
        logging_info("Version check passed\n");
    }
    return 0;
}

struct receiver_cleanup_data {
    int fd;
    struct alarm_msg *al_msg;
    struct alarm_register** register_info;
};

struct sender_cleanup_data {
    int fd;
    char *str;
};

static int handle_file_lock(int fd, bool lock)
{
    int ret;
    struct flock fl;
    fl.l_type   = lock ? F_WRLCK : F_UNLCK;
    fl.l_whence = SEEK_SET;
    fl.l_start  = 0;
    fl.l_len    = 0;

    ret = fcntl(fd, F_SETLK, &fl);
    if (ret < 0) {
        logging_error("fcntl failed, error msg is %s\n", strerror(errno));
    } else {
        logging_debug("fcntl success, lock ret code is %d\n", ret);
    }
    return ret;
}

static int check_and_set_pid_file(void)
{
    int ret, fd;
    /* Try exclusive create first to prevent TOCTOU race */
    fd = open(PID_FILE_PATH, O_CREAT | O_RDWR | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0 && errno == EEXIST) {
        /* File already exists — open without O_EXCL to compete for the lock */
        fd = open(PID_FILE_PATH, O_RDWR | O_NOFOLLOW, 0600);
    }
    if (fd < 0) {
        logging_error("open file %s failed!\n", PID_FILE_PATH);
        return -1;
    }

    ret = handle_file_lock(fd, true);
    if (ret < 0) {
        logging_error("%s is already running\n", TOOL_NAME);
        close(fd);
        return ret;
    }

    return fd;
}

static int release_pid_file(int fd)
{
    int ret;
    ret = handle_file_lock(fd, false);
    if (ret < 0) {
        close(fd);
        logging_error("release pid file %s lock failed, error msg is %s\n", PID_FILE_PATH, strerror(errno));
        return ret;
    }

    close(fd);
    ret = remove(PID_FILE_PATH);
    if (ret < 0) {
        logging_error("remove %s failed, error msg is %s\n", PID_FILE_PATH, strerror(errno));
    }
    return ret;
}

static int smh_dev_get_fd(void)
{
    int smh_dev_fd;
    smh_dev_fd = open(SMH_DEV_PATH, O_RDWR);
    if (smh_dev_fd < 0) {
        logging_error("Failed to open smh_dev_fd for %s.\n", SMH_DEV_PATH);
    }

    return smh_dev_fd;
}

static int convert_ubus_type_to_sentry_type(enum ras_err_type ubus_type)
{
    int sentry_type = -1;
    switch (ubus_type) {
        case UB_MEM_ATOMIC_DATA_ERR:
            sentry_type = SENTRY_MEM_ERR_ROUTE;
            break;
        case MAR_NOPORT_VLD_INT_ERR:
            sentry_type = SENTRY_MEM_FLUX_INT;
            break;
        case MAR_NEAR_AUTH_FAIL_ERR:
            sentry_type = SENTRY_MEM_ERR_OUTBOUND_TRANSLATION;
            break;
        case MAR_FAR_AUTH_FAIL_ERR:
        case UB_MEM_FLOW_READ_AUTH_POISON:
        case UB_MEM_FLOW_READ_AUTH_RESPERR:
            sentry_type = SENTRY_MEM_ERR_INBOUND_TRANSLATION;
            break;
        case MAR_TIMEOUT_ERR:
        case UB_MEM_TIMEOUT_POISON:
        case UB_MEM_TIMEOUT_RESPERR:
            sentry_type = SENTRY_MEM_ERR_TIMEOUT;
            break;
        case MAR_ILLEGAL_ACCESS_ERR:
            sentry_type = SENTRY_MEM_ERR_BUS;
            break;
        case REMOTE_READ_DATA_ERR_OR_WRITE_RESPONSE_ERR:
        case UB_MEM_READ_DATA_ERR:
        case UB_MEM_FLOW_POISON:
        case UB_MEM_READ_DATA_POISON:
        case UB_MEM_READ_DATA_RESPERR:
            sentry_type = SENTRY_MEM_ERR_UCE;
            break;
        case MAR_FLUX_INT_ERR:
        case MAR_WITHOUT_CXT_ERR:
            sentry_type = SENTRY_MEM_ERR_NO_REPORT;
            break;
        default:
            logging_warn("Unknown ubus type: %d\n", ubus_type);
            break;
    }
    return sentry_type;
}

static int convert_power_off_smh_smg_to_str(const struct sentry_msg_helper_msg* smh_msg, char* str)
{
    int res;
    res = snprintf(str, MSG_STR_MAX_LEN, "%llu", smh_msg->msgid);
    if ((size_t)res >= MSG_STR_MAX_LEN) {
        logging_warn("msg str size exceeds the max value\n");
        return -1;
    }
    return 0;
}

static int convert_oom_smh_smg_to_str(const struct sentry_msg_helper_msg* smh_msg, char* str)
{
    int res;
    size_t offset = 0;

    char *nid_str = (char *) calloc (MSG_STR_MAX_LEN, sizeof(char));
    if (!nid_str) {
        logging_error("Failed to allocate memory!");
        return -1;
    }
    for (int i = 0; i < OOM_EVENT_MAX_NUMA_NODES ; i++) {
        res = snprintf(nid_str + offset, MSG_STR_MAX_LEN - offset, "%d%s",
                       smh_msg->helper_msg_info.oom_info.nid[i],
                       (i < OOM_EVENT_MAX_NUMA_NODES - 1) ? "," : "");
        if ((size_t)res >= MSG_STR_MAX_LEN - offset) {
            logging_warn("msg str size exceeds the max value\n");
            free(nid_str);
            nid_str = NULL;
            return -1;
        }
        offset += res;
    }
    res = snprintf(str, MSG_STR_MAX_LEN,
                   "%llu_{nr_nid:%d,nid:[%s],sync:%d,timeout:%d,reason:%d}",
                   smh_msg->msgid,
                   smh_msg->helper_msg_info.oom_info.nr_nid,
                   nid_str,
                   smh_msg->helper_msg_info.oom_info.sync,
                   smh_msg->helper_msg_info.oom_info.timeout,
                   smh_msg->helper_msg_info.oom_info.reason);
    free(nid_str);
    nid_str = NULL;
    if ((size_t)res >= MSG_STR_MAX_LEN) {
        logging_warn("msg str size exceeds the max value\n");
        return -1;
    }
    return 0;
}

static int convert_remote_smh_smg_to_str(const struct sentry_msg_helper_msg* smh_msg, char* str)
{
    int res = snprintf(str, MSG_STR_MAX_LEN, "%llu_{cna:%u,eid:%s}",
                       smh_msg->msgid,
                       smh_msg->helper_msg_info.remote_info.cna,
                       smh_msg->helper_msg_info.remote_info.eid);
    if ((size_t)res >= MSG_STR_MAX_LEN) {
        logging_warn("msg str size exceeds the max value\n");
        return -1;
    }
    return 0;
}

static int convert_ub_mem_err_smh_msg_to_str(struct sentry_msg_helper_msg* smh_msg, char* str)
{
    enum ras_err_type raw_err_type = smh_msg->helper_msg_info.ub_mem_info.raw_ubus_mem_err_type;
    int sentry_err_type = convert_ubus_type_to_sentry_type(raw_err_type);
    // return -1 indicates that only logs are recorded, and no alerts are sent to xalarm.
    if (sentry_err_type == SENTRY_MEM_ERR_NO_REPORT) {
        logging_info("received kernel event raw_ubus_mem_err_type is %d\n", raw_err_type);
        return -1;
    }
    if (sentry_err_type == -1) {
        logging_error("raw_ubus_mem_err_type to sentry_ubus_mem_err_type failed, "
                      "raw_ubus_mem_err_type: %d, sentry_ubus_mem_err_type: %d\n",
                      raw_err_type, sentry_err_type);
        return -1;
    }
    uint64_t msgid = smh_msg->msgid;
    uint64_t pa = smh_msg->helper_msg_info.ub_mem_info.pa;

    mem_id id;
    unsigned long obmm_offset;
    int result = obmm_query_memid_by_pa(pa, &id, &obmm_offset);
    if (result < 0) {
        logging_error("query memid failed, result: %d, errno: %d (%s)\n", result, errno, strerror(errno));
        return -1;
    }

    if (smh_msg->helper_msg_info.ub_mem_info.mem_type == FD_MODE
        && smh_msg->helper_msg_info.ub_mem_info.fault_with_kill) {
        logging_info("ub mem event raw type is %d, sending SIGBUS signal to process\n", raw_err_type);
        find_and_send_sigbus_to_thread(id, obmm_offset);
    }

    char hex_str[PHYS_ADDR_HEX_STR_MAX_LEN];
    int ret = snprintf(hex_str, sizeof(hex_str), "0x%lx", (long)pa);
    if (ret < 0) {
        logging_error("convert pa to string failed\n");
        return -1;
    }
    struct json_object *root = json_object_new_object();
    json_object_object_add(root, "msgid", json_object_new_int64(msgid));
    json_object_object_add(root, "sentry_ubus_mem_err_type", json_object_new_int(sentry_err_type));
    json_object_object_add(root, "raw_ubus_mem_err_type", json_object_new_int(raw_err_type));
    json_object_object_add(root, "pa", json_object_new_string(hex_str));
    json_object_object_add(root, "memid", json_object_new_int64(id));

    const char* json_str = json_object_to_json_string(root);
    if (json_str == NULL) {
        logging_error("json_str return NULL\n");
        json_object_put(root);
        return -1;
    }

    int len = snprintf(str, MSG_STR_MAX_LEN, "%s", json_str);
    if (len < 0 || (size_t)len >= MSG_STR_MAX_LEN) {
        logging_error("snprintf failed, msg str size exceeds the max value\n");
        json_object_put(root);
        return -1;
    }
    json_object_put(root);
    return 0;
}

static int convert_link_event_smh_msg_to_str(const struct sentry_msg_helper_msg* smh_msg, char* str)
{
    int res = snprintf(str, MSG_STR_MAX_LEN, "%llu_{port_id:%u,scna:%u,event:%s}",
                       smh_msg->msgid,
                       smh_msg->helper_msg_info.link_info.port_id,
                       smh_msg->helper_msg_info.link_info.scna,
                       smh_msg->helper_msg_info.link_info.link_event ? "up" : "down");
    if ((size_t)res >= MSG_STR_MAX_LEN) {
        logging_warn("link event msg str size exceeds the max value\n");
        return -1;
    }
    return 0;
}

/*
 * TX信用证耗尽事件 (NL SSU link credit overtime error) severity values,
 * matching the kernel hisi_ubus_err_severity enum
 * (drivers/ub/sentry/sentry_local_ras.h). The uapi header only carries the
 * raw err_severity byte, so the mapping is duplicated
 * here for userspace reporting.
 */
#define LOCAL_RAS_SEV_RECOVERABLE 0
#define LOCAL_RAS_SEV_FATAL       1
#define LOCAL_RAS_SEV_CORRECTED   2
#define LOCAL_RAS_SEV_NONE        3

/*
 * Valid-field bits for local_ras_info.val_bits, matching the kernel
 * HISI_UBUS_LOCAL_VALID_* bits in sentry_local_ras.h. The kernel validates
 * the locating fields itself before forwarding, but err_severity/err_type are
 * not range-checked; userspace uses these bits to decide whether each field
 * carries a meaningful value (bit set) or should be reported as "unknown".
 */
#define LOCAL_RAS_VALID_ERR_TYPE       (1U << 9)
#define LOCAL_RAS_VALID_ERR_SEVERITY   (1U << 11)

#define LOCAL_RAS_ERR_REASON "对端消息未处理, 链路可能存在异常或者硬件可能存在窝包"

/*
 * Map the TX信用证耗尽事件 (NL SSU link credit overtime error) err_severity to a human-readable string
 * for the alarm details. The alarm level is reported as MINOR_ALM regardless
 * of severity.
 */
static const char *convert_local_ras_severity_to_str(unsigned char err_severity)
{
    switch (err_severity) {
        case LOCAL_RAS_SEV_RECOVERABLE:
            return "recoverable";
        case LOCAL_RAS_SEV_FATAL:
            return "fatal";
        case LOCAL_RAS_SEV_CORRECTED:
            return "corrected";
        case LOCAL_RAS_SEV_NONE:
            return "none";
        default:
            return "unknown";
    }
}

/*
 * Add an unsigned integer value to a json object as its decimal string form.
 * Per the TX信用证耗尽事件 (NL SSU link credit overtime error) alarm message contract, every alarm_info
 * field except event_id and msgid is reported as a string so get_alarm
 * renders stable text regardless of the consuming parser.
 */
static void json_object_add_uint_str(struct json_object *obj, const char *key, unsigned int val)
{
    char buf[UINT_STRING_MAX_LEN];
    snprintf(buf, sizeof(buf), "%u", val);
    json_object_object_add(obj, key, json_object_new_string(buf));
}

/*
 * Render local_ras_info.val_bits (__u32) as a fixed-width binary string for the
 * alarm details, MSB first so the displayed bits line up with the kernel
 * HISI_UBUS_LOCAL_VALID_* bit numbers (e.g. bit 11 = ERR_SEVERITY). All 32 bits
 * are shown (with leading zeros) regardless of which valid-field bits the
 * kernel currently defines, so the field's meaning stays stable if new bits are
 * added later. Example: val_bits 0x0a00 -> "00000000000000000000101000000000".
 */
static void json_object_add_val_bits_str(struct json_object *obj, const char *key, unsigned int val_bits)
{
    char buf[VAL_BITS_BIN_STR_MAX_LEN];
    for (int i = 0; i < 32; i++)
        buf[i] = (val_bits & (1U << (31 - i))) ? '1' : '0';
    buf[32] = '\0';
    json_object_object_add(obj, key, json_object_new_string(buf));
}

/*
 * Convert a TX信用证耗尽事件 (NL SSU link credit overtime error) smh message to the JSON string
 * expected by xalarm_Report.
 *
 * The local_ras_info fields are placed under the "details" object so that
 * `sentryctl get_alarm sentry_msg_monitor -d` renders them as detailed alarm
 * info; "alarm_source" must equal the task name so get_alarm_result() can
 * attribute the alarm to this plugin.
 */
static int convert_local_ras_smh_msg_to_str(const struct sentry_msg_helper_msg* smh_msg, char* str)
{
    struct json_object *root = json_object_new_object();
    if (root == NULL) {
        logging_error("Failed to allocate json object for NL SSU link credit overtime error\n");
        return -1;
    }

    struct json_object *details = json_object_new_object();
    if (details == NULL) {
        logging_error("Failed to allocate json details for NL SSU link credit overtime error\n");
        json_object_put(root);
        return -1;
    }

    json_object_add_uint_str(details, "Table version", smh_msg->helper_msg_info.local_ras_info.version);
    json_object_add_uint_str(details, "SOC ID", smh_msg->helper_msg_info.local_ras_info.soc_id);
    json_object_add_uint_str(details, "Socket ID", smh_msg->helper_msg_info.local_ras_info.socket_id);
    json_object_add_uint_str(details, "Nimbus ID", smh_msg->helper_msg_info.local_ras_info.nimbus_id);
    json_object_add_uint_str(details, "Module ID", smh_msg->helper_msg_info.local_ras_info.module_id);
    json_object_object_add(details, "Sub Module",
        json_object_new_string(smh_msg->helper_msg_info.local_ras_info.sub_module_name));
    json_object_add_uint_str(details, "Core ID", smh_msg->helper_msg_info.local_ras_info.core_id);
    char port_str[UINT_STRING_MAX_LEN];
    snprintf(port_str, sizeof(port_str), "port%u", smh_msg->helper_msg_info.local_ras_info.port_id);
    json_object_object_add(details, "Port ID", json_object_new_string(port_str));
    /* err_severity/err_type are only meaningful when their val_bits bit is set;
     * otherwise report "unknown" rather than a possibly-garbage raw value. */
    const char *sev_str = (smh_msg->helper_msg_info.local_ras_info.val_bits & LOCAL_RAS_VALID_ERR_SEVERITY)
        ? convert_local_ras_severity_to_str(smh_msg->helper_msg_info.local_ras_info.err_severity)
        : "unknown";
    json_object_object_add(details, "Error severity", json_object_new_string(sev_str));
    if (smh_msg->helper_msg_info.local_ras_info.val_bits & LOCAL_RAS_VALID_ERR_TYPE)
        json_object_add_uint_str(details, "Error type", smh_msg->helper_msg_info.local_ras_info.err_type);
    else
        json_object_object_add(details, "Error type", json_object_new_string("unknown"));
    /* Report val_bits as a 32-bit binary string (MSB first) so the
     * "Error severity"/"Error type" -> "unknown" logic above is auditable from
     * the alarm itself (bit 11 = ERR_SEVERITY, bit 9 = ERR_TYPE). */
    json_object_add_val_bits_str(details, "val_bits", smh_msg->helper_msg_info.local_ras_info.val_bits);
    json_object_object_add(details, "reason", json_object_new_string(LOCAL_RAS_ERR_REASON));

    json_object_object_add(root, "alarm_source", json_object_new_string(TOOL_NAME));
    json_object_object_add(root, "msgid", json_object_new_int64((int64_t)smh_msg->msgid));
    json_object_object_add(root, "event_id", json_object_new_int(ALARM_LOCAL_RAS_EVENT));
    json_object_object_add(root, "details", details);

    const char* json_str = json_object_to_json_string(root);
    if (json_str == NULL) {
        logging_error("NL SSU link credit overtime error json_str return NULL\n");
        json_object_put(root);
        return -1;
    }

    int len = snprintf(str, MSG_STR_MAX_LEN, "%s", json_str);
    json_object_put(root);
    if (len < 0 || (size_t)len >= MSG_STR_MAX_LEN) {
        logging_error("NL SSU link credit overtime error msg str size exceeds the max value\n");
        return -1;
    }
    return 0;
}

static int convert_smh_msg_to_str(struct sentry_msg_helper_msg* smh_msg, char* str)
{
    int res;
    switch (smh_msg->type) {
        case SMH_MESSAGE_POWER_OFF:
            res = convert_power_off_smh_smg_to_str(smh_msg, str);
            break;
        case SMH_MESSAGE_OOM:
            res = convert_oom_smh_smg_to_str(smh_msg, str);
            break;
        case SMH_MESSAGE_PANIC:
        case SMH_MESSAGE_KERNEL_REBOOT:
            res = convert_remote_smh_smg_to_str(smh_msg, str);
            break;
        case SMH_MESSAGE_UB_MEM_ERR:
            res = convert_ub_mem_err_smh_msg_to_str(smh_msg, str);
            break;
        case SMH_MESSAGE_LINK_EVENT:
            res = convert_link_event_smh_msg_to_str(smh_msg, str);
            break;
        case SMH_MESSAGE_LOCAL_RAS:
            res = convert_local_ras_smh_msg_to_str(smh_msg, str);
            break;
        default:
            logging_warn("Unknown msg type: %d\n", smh_msg->type);
            return -1;
    }
    return res;
}

static int convert_str_to_smh_msg(struct alarm_msg *al_msg, struct sentry_msg_helper_msg* smh_msg)
{
    int n, ret = 0;
    unsigned short alarm_ack_type = al_msg->usAlarmId;
    switch (alarm_ack_type) {
        case ALARM_REBOOT_ACK_EVENT:
        case ALARM_OOM_ACK_EVENT:
            if (!(sscanf(al_msg->pucParas, "%llu_%lu%n",
                         &(smh_msg->msgid),
                         &(smh_msg->res),
                         &n) == XALARM_GENERAL_MSG_ITEM_CNT) || strlen(al_msg->pucParas) != n) {
                logging_warn("Invalid msg str format, str is %s\n", al_msg->pucParas);
                ret = -1;
            }
            break;
        case ALARM_PANIC_ACK_EVENT:
        case ALARM_KERNEL_REBOOT_ACK_EVENT:
            if (!(sscanf(al_msg->pucParas, "%llu_{cna:%u,eid:%39[^}]}_%lu%n",
                &(smh_msg->msgid),
                &(smh_msg->helper_msg_info.remote_info.cna),
                smh_msg->helper_msg_info.remote_info.eid,
                &(smh_msg->res),
                &n) == XALARM_PANIC_MSG_ITEM_CNT) || strlen(al_msg->pucParas) != n) {
                logging_warn("Invalid msg str format, str is %s\n", al_msg->pucParas);
                ret = -1;
            }
            break;
        default:
            ret = -1;
            logging_warn("Unknown ack event type: %d\n", alarm_ack_type);
    }
    return ret;
}

static unsigned short convert_msg_type_to_xalarm_type(enum sentry_msg_helper_msg_type msg_type)
{
    unsigned short xalarm_type = 0;
    switch (msg_type) {
        case SMH_MESSAGE_POWER_OFF:
            xalarm_type = ALARM_REBOOT_EVENT;
            break;
        case SMH_MESSAGE_OOM:
            xalarm_type = ALARM_OOM_EVENT;
            break;
        case SMH_MESSAGE_PANIC:
            xalarm_type = ALARM_PANIC_EVENT;
            break;
        case SMH_MESSAGE_KERNEL_REBOOT:
            xalarm_type = ALARM_KERNEL_REBOOT_EVENT;
            break;
        case SMH_MESSAGE_UB_MEM_ERR:
            xalarm_type = ALARM_UBUS_MEM_EVENT;
            break;
        case SMH_MESSAGE_LINK_EVENT:
            xalarm_type = ALARM_LINK_EVENT;
            break;
        case SMH_MESSAGE_LOCAL_RAS:
            xalarm_type = ALARM_LOCAL_RAS_EVENT;
            break;
        default:
            logging_warn("Unknown msg type: %d\n", msg_type);
            break;
    }
    return xalarm_type;
}

static void sender_cleanup(void* arg)
{
    logging_debug("In sender thread cleanup\n");
    struct sender_cleanup_data *scd = (struct sender_cleanup_data *) arg;
    if (scd->fd > 0) {
        close(scd->fd);
        scd->fd = -1;
    }
    if (scd->str) {
        free(scd->str);
        scd->str = NULL;
    }
    logging_info("Sender thread cleanup over\n");
}

struct read_err_log_state {
    time_t last_log_time;
    int last_errno;
    unsigned long suppressed;
};

static void log_read_error_ratelimited(struct read_err_log_state *state, int err_no)
{
    time_t now = time(NULL);

    if (state->last_log_time != 0 && state->last_errno == err_no &&
        now - state->last_log_time < READ_ERR_LOG_INTERVAL) {
        state->suppressed++;
        return;
    }

    if (state->suppressed > 0) {
        logging_warn("Read dev failed, %lu similar errors suppressed in the last %d seconds\n",
                     state->suppressed, READ_ERR_LOG_INTERVAL);
    }

    if (err_no == ERESTART || err_no == EINTR) {
        logging_warn("Read dev failed, return code (%d): try to read the next one msg from kernel\n", err_no);
    } else if (err_no == EAGAIN) {
        logging_warn("Read dev failed, return code (%d): kernel queue is full, try to read again\n", err_no);
    }

    state->last_log_time = now;
    state->last_errno = err_no;
    state->suppressed = 0;
}

static void* sender_thread(void* arg)
{
    int ret, retry_num;
    struct sender_cleanup_data scd = {0};
    struct read_err_log_state read_err_log = {0};

    pthread_cleanup_push(sender_cleanup, &scd);

    int fd = smh_dev_get_fd();
    if (fd < 0) {
        goto close_recv;
    }

    pthread_t partner_t;
    char *str = (char *) calloc (MSG_STR_MAX_LEN, sizeof(char));
    if (!str) {
        logging_error("Failed to allocate memory!");
        close(fd);
        fd = -1;
        goto close_recv;
    }

    scd.fd = fd;
    scd.str = str;

    while (1) {
        struct sentry_msg_helper_msg smh_msg;
        errno = 0;
        ret = read(fd, &smh_msg, sizeof(struct sentry_msg_helper_msg));
        if (ret != sizeof(struct sentry_msg_helper_msg)) {
            if (errno == EFAULT) {
                logging_error("Read dev failed, return code (%d): bad address\n", errno);
                goto sender_err;
            } else if (errno == ERESTART || errno == EINTR) {
                log_read_error_ratelimited(&read_err_log, errno);
                usleep(1000);
                continue;
            } else if (errno == EAGAIN) {
                log_read_error_ratelimited(&read_err_log, errno);
                usleep(1000);
                continue;
            } else {
                logging_error("Read dev failed, return code %d\n", errno);
                goto sender_err;
            }
        }
        logging_info("Read dev success!\n");

        ret = convert_smh_msg_to_str(&smh_msg, str);
        if (ret < 0) {
            continue;
        }
        logging_info("convert_smh_msg_to_str success, msgid is %lu\n", smh_msg.msgid);

        unsigned short alarm_type = convert_msg_type_to_xalarm_type(smh_msg.type);
        if (alarm_type == 0) {
            logging_warn("Send msg to xalarmd failed: Get unknown type msg, skip it\n");
            continue;
        }
        retry_num = 0;
        for (int i = 0; i < MAX_RETRY_NUM; i++) {
            if (smh_msg.type == SMH_MESSAGE_LOCAL_RAS) {
                /*
                 * TX信用证耗尽事件 (NL SSU link credit overtime error) is reported via xalarm_Report;
                 * the alarm level is fixed at MINOR_ALM, and the local_ras_info
                 * payload is carried as JSON in pucParas (with details for
                 * get_alarm).
                 */
                ret = xalarm_Report(alarm_type, MINOR_ALM, ALARM_TYPE_OCCUR, str);
            } else {
                ret = xalarm_report_event(alarm_type, str, strlen(str));
            }
            if (ret == 0) {
                logging_info("Send msg success: alarm_type: %d\n", alarm_type);
                break;
            }
            if (ret == -EINVAL) {
                logging_warn("Send msg to xalarmd failed: (%d) Invalid input value, skip it\n", ret);
                break;
            } else if (ret == -ENOTCONN || ret == -ECOMM || ret == -ENODEV) {
                /*
                 * Transient connection/communication failure (xalarmd stopped,
                 * socket creation failed, or sendto failed). Both xalarm_Report
                 * and xalarm_report_event return these errno-based codes for the
                 * retryable cases; permanent bad-argument failures return
                 * -EINVAL and are handled by the branch above (no retry).
                 */
                retry_num++;
                logging_warn("Send msg to xalarmd failed: (%d) Bad socket conn, start the %dth retry in %d seconds.\n",
                             ret, retry_num, RETRY_PERIOD);
                sleep(RETRY_PERIOD);
            } else if (ret < 0) {
                logging_warn("xalarm_report_event return %d\n", ret);
                break;
            }
        }
        if (ret == -ENOTCONN || ret == -ECOMM || ret == -ENODEV) {
            logging_warn("Send msg to xalarmd failed after %d retries: Bad socket conn, skip it.\n", retry_num);
        }
    }

sender_err:
    if (fd > 0) {
        close(fd);
        scd.fd = -1;
    }
    if (str) {
        free(str);
        scd.str = NULL;
    }
close_recv:
    partner_t = *(pthread_t*)arg;
    if (partner_t) {
        pthread_cancel(partner_t);
    }
    logging_error("Sender thread exited unexpectedly\n");
    pthread_cleanup_pop(0);
    return NULL;
}

static void receiver_cleanup(void* arg)
{
    logging_debug("In receiver thread cleanup\n");
    struct receiver_cleanup_data* rcd = (struct receiver_cleanup_data*) arg;
    if (rcd->fd > 0) {
        close(rcd->fd);
        rcd->fd = -1;
    }
    if (rcd->al_msg) {
        free(rcd->al_msg);
        rcd->al_msg = NULL;
    }
    if (rcd->register_info) {
        xalarm_unregister_event(rcd->register_info);
    }
    logging_info("Receiver thread cleanup over\n");
}

static void* receiver_thread(void* arg)
{
    int ret, fd, retry_num;
    struct alarm_msg *al_msg = NULL;
    struct sentry_msg_helper_msg smh_msg;
    pthread_t partner_t;
    struct alarm_register* register_info = NULL;
    struct receiver_cleanup_data rcd = {0};

    pthread_cleanup_push(receiver_cleanup, &rcd);

    fd = smh_dev_get_fd();
    if (fd < 0) {
        goto close_send;
    }

    al_msg = (struct alarm_msg*)malloc(sizeof(struct alarm_msg));
    if (!al_msg) {
        logging_error("malloc al_msg failed!\n");
        goto receiver_err;
    }

re_register:
    register_info = NULL;
    struct alarm_subscription_info id_filter = {
        .len = ID_LIST_LENGTH
    };
    id_filter.id_list[0] = ALARM_REBOOT_ACK_EVENT;
    id_filter.id_list[1] = ALARM_OOM_ACK_EVENT;
    id_filter.id_list[2] = ALARM_PANIC_ACK_EVENT;
    id_filter.id_list[3] = ALARM_KERNEL_REBOOT_ACK_EVENT;

    retry_num = 0;
    for (int i = 0; i < MAX_RETRY_NUM; i++) {
        ret = xalarm_register_event(&register_info, id_filter);
        if (ret == 0) {
            break;
        }
        if (ret == -ENOTCONN) {
            retry_num++;
            logging_warn("Failed to register xalarm, start the %dth retry in %d seconds.\n", retry_num, RETRY_PERIOD);
            sleep(RETRY_PERIOD);
        } else {
            logging_error("xalarm_register_event return %d\n", ret);
            goto receiver_err;
        }
    }
    if (ret == -ENOTCONN) {
        logging_error("Failed to register xalarm after %d retries: bad connection, "
                      "enter the error handling process\n", retry_num);
        goto receiver_err;
    }

    rcd.fd = fd;
    rcd.al_msg = al_msg;
    rcd.register_info = &register_info;

    while (1) {
        usleep(1);
        ret = xalarm_get_event(al_msg, register_info);
        if (ret == -ENOTCONN || ret == -ECONNRESET || ret == -EBADF) {
            logging_warn("Failed to get msg: (%d) Xalarmd service exception, try to re-register\n", ret);
            xalarm_unregister_event(&register_info);
            goto re_register;
        } else if (ret < 0) {
            logging_error("xalarm_get_event return %d\n", ret);
            goto un_register;
        } else {
            logging_info("Get msg: alarm_type: %d\n", al_msg->usAlarmId);
        }

        memset(&smh_msg, 0, sizeof(smh_msg));
        ret = convert_str_to_smh_msg(al_msg, &smh_msg);
        if (ret < 0) {
            logging_warn("Convert str failed: Bad format '%s', skip it\n", al_msg->pucParas);
            continue;
        }

        retry_num = 0;
        for (int i = 0; i < MAX_RETRY_NUM; i++) {
            errno = 0;
            ret = ioctl(fd, SMH_MSG_ACK, &smh_msg);
            if (ret == 0) {
                break;
            }
            if (errno == ERESTART || errno == ETIME || errno == ENOENT) {
                logging_warn("Ack to kernel failed: ioctl return %d, skip it\n", errno);
                break;
            } else if (errno == EFAULT) {
                retry_num++;
                logging_warn("Ack to kernel failed: (%d) Copy from user failed, start the %dth retry in %d seconds.\n",
                             errno, retry_num, RETRY_PERIOD);
                sleep(RETRY_PERIOD);
            } else if (ret < 0) {
                logging_error("Ack to kernel failed: ioctl return %d\n", errno);
                if (al_msg->usAlarmId == ALARM_REBOOT_ACK_EVENT) {
                    report_result_to_bmc(smh_msg.res, ret);
                }
                goto un_register;
            }
        }
        if (errno == EFAULT) {
            logging_warn("Ack to kernel failed after %d retries: Copy from user failed, skip it\n", retry_num);
        }
        if (al_msg->usAlarmId == ALARM_REBOOT_ACK_EVENT) {
            report_result_to_bmc(smh_msg.res, ret);
        }
    }

un_register:
    xalarm_unregister_event(&register_info);
receiver_err:
    if (al_msg) {
        free(al_msg);
        rcd.al_msg = NULL;
    }
    if (fd > 0) {
        close(fd);
        rcd.fd = -1;
    }
close_send:
    partner_t = *(pthread_t*)arg;
    if (partner_t) {
        pthread_cancel(partner_t);
    }
    logging_error("Receiver thread exited unexpectedly\n");
    pthread_cleanup_pop(0);
    return NULL;
}

int main(void)
{
    int ret, pid_fd, smh_fd;
    pthread_t sender, receiver;

    setLogLevel();

    pid_fd = check_and_set_pid_file();
    if (pid_fd < 0) {
        return pid_fd;
    }

    smh_fd = smh_dev_get_fd();
    if (smh_fd < 0) {
        release_pid_file(pid_fd);
        logging_error("Failed to open %s for version check\n", SMH_DEV_PATH);
        return smh_fd;
    }

    ret = check_kernel_compat(smh_fd);
    if (ret < 0) {
        close(smh_fd);
        release_pid_file(pid_fd);
        logging_error("Kernel-driver compatibility check failed, refusing to start\n");
        return ret;
    }
    close(smh_fd);
    /* Threads will open the device again; version check is one-time */

    ret = pthread_create(&sender, NULL, sender_thread, &receiver);
    if (ret) {
        logging_error("Failed to create sender thread");
        goto err_release;
    }

    ret = pthread_create(&receiver, NULL, receiver_thread, &sender);
    if (ret) {
        logging_error("Failed to create receiver thread");
        pthread_cancel(sender);
        pthread_join(sender, NULL);
        goto err_release;
    }

    logging_info("sentry_msg_monitor start!\n");

    pthread_join(sender, NULL);
    pthread_join(receiver, NULL);

err_release:
    release_pid_file(pid_fd);
    logging_info("sentry_msg_monitor end with ret %d!\n", ret);
    return ret;
}
