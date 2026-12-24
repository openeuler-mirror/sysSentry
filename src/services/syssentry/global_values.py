# coding: utf-8
# Copyright (c) 2023 Huawei Technologies Co., Ltd.
# sysSentry is licensed under the Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.coscl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
# PURPOSE.
# See the Mulan PSL v2 for more details.

"""
period task and global values.
"""
import io
import subprocess
import logging
import time
import os
import shlex
import re
import stat

from .result import ResultLevel, RESULT_LEVEL_ERR_MSG_DICT
from .utils import (
    get_current_time_string,
    run_cmd,
    is_dangerous_env_key,
    validate_command_string,
    cmdline_matches,
    kill_and_verify,
)

from .utils import DEFAULT_ALARM_CLEAR_TIME
from .mod_status import set_runtime_status
from .mod_status import RUNNING_STATUS, EXITED_STATUS, NONZERO_EXITED_STATUS, FAILED_STATUS

CTL_SOCKET_PATH = "/var/run/sysSentry/control.sock"
SYSSENTRY_CONF_PATH = "/etc/sysSentry"
INSPECT_CONF_PATH = "/etc/sysSentry/inspect.conf"
TASK_LOG_DIR = "/var/log/sysSentry"
DEFAULT_CONFLICT = "up"


TYPES_SET = ('oneshot', 'period')
# 环境变量名只允许字母、数字和下划线，且不能以数字开头，避免非法或歧义变量名进入子进程环境
ENV_KEY_PATTERN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')

# cron process obj
CRON_PROCESS_OBJ = None
# cron task queue
CRON_QUEUE = None

TASKS_STORAGE_PATH = "/etc/sysSentry/tasks"


class InspectTask:
    """oneshot task class"""
    def __init__(self, name: str, task_type: str, pre_task: str, post_task: str, start_task: str, stop_task: str):
        self.name = name
        self.type = task_type
        self.status = "ERROR"
        # runtime information
        self.runtime_status = EXITED_STATUS
        self.pid = -1
        # task attribute
        self.task_pre = pre_task
        self.task_post = post_task
        self.task_start = start_task
        self.task_stop = stop_task
        # task heartbeat attribute
        self.heartbeat_interval = -1
        self.last_heartbeat = -1
        # task progress attribute
        self.cur_progress = 0
        # task log file
        self.log_file = TASK_LOG_DIR + '/' + name + '.log'
        self.period_enabled = True
        # load enabled
        self.load_enabled = True
        # init result
        self.result_info = {
            "result": "",
            "start_time": "",
            "end_time": "",
            "error_msg": "",
            "details": {}
        }
        # pull task
        self.onstart = False
        # config env_file
        self.env_file = ""
        # env conf to popen arg
        self.environ_conf = None
        # start mode
        self.conflict = DEFAULT_CONFLICT
        # alarm id
        self.alarm_id = -1
        self.alarm_clear_time = DEFAULT_ALARM_CLEAR_TIME
        # pre task flag
        self.pre_done = False

    def pre(self):
        """
        task pre function, it should be executed before start()
        """
        if self.task_pre is None:
            return 0
        pre_cmd_list = self.task_pre.split(";")
        pre_success = True
        for pre_cmd_i in pre_cmd_list:
            try:
                result = run_cmd(pre_cmd_i)
                if not result:
                    pre_success = False
                    logging.error("task %s pre cmd (%s) execute failed, run_cmd() returned None",
                                  self.name, pre_cmd_i)
                    return -1
                if result.stderr:
                    pre_success = False
                    logging.error("task %s pre cmd (%s) execute failed, error msg is %s",
                                  self.name, pre_cmd_i, result.stderr)
                    return -1
            except Exception as e:
                pre_success = False
                logging.error("task %s pre failed with an exception: %s", self.name, str(e))
                return -1
            finally:
                if not pre_success:
                    self.runtime_status = FAILED_STATUS
        self.pre_done = True
        logging.info(f"task {self.name} pre cmd success")
        return 0

    def post(self):
        """
        task post function, it should be executed after stop() or after pre() failed
        """
        if self.task_post is None:
            return 0
        self.pre_done = False
        post_success = True
        post_cmd_list = self.task_post.split(";")
        for post_cmd_i in post_cmd_list:
            try:
                result = run_cmd(post_cmd_i)
                if not result:
                    post_success = False
                    logging.error("task %s post cmd (%s) execute failed, run_cmd returned None",
                                    self.name, post_cmd_i)
                    continue
                if result.stderr:
                    post_success = False
                    logging.error("task %s post cmd (%s) execute failed, error msg is %s",
                                    self.name, post_cmd_i, result.stderr)
                    continue
            except Exception as e:
                post_success = False
                logging.error("task %s post failed with an exception: %s", self.name, str(e))
        if post_success:
            logging.info(f"task {self.name} post cmd success")
        return 0

    def start(self):
        """
        start function we use async mode
        when we have called the start command, function return
        """
        self.result_info["result"] = ""
        self.result_info["start_time"] = get_current_time_string()
        self.result_info["end_time"] = ""
        self.result_info["error_msg"] = ""
        self.result_info["details"] = {}

        if not validate_command_string(self.task_start):
            return False, "task_start cmd validate failed"

        if not self.pre_done:
            pre_res = self.pre()
            if pre_res != 0:
                self.post()
                return False, "task pre cmd failed"

        if not self.period_enabled:
            self.period_enabled = True
        if self.runtime_status in (EXITED_STATUS, FAILED_STATUS, NONZERO_EXITED_STATUS):

            if self.conflict != 'up':
                ret = self.check_conflict()
                if not ret:
                    return False, "check conflict failed"
            if self.env_file:
                self.load_env_file()

            cmd_list = shlex.split(self.task_start)
            try:
                logfile = open(self.log_file, 'a')
                os.chmod(self.log_file, 0o600)
            except OSError:
                self.result_info["result"] = ResultLevel.FAIL.name
                self.result_info["error_msg"] = RESULT_LEVEL_ERR_MSG_DICT.get(ResultLevel.FAIL.name)
                logging.error("task %s log_file %s open failed", self.name, self.log_file)
                logfile = subprocess.PIPE
            try:
                child = subprocess.Popen(cmd_list, stdout=logfile, stderr=subprocess.STDOUT, close_fds=True, env=self.environ_conf)
            except OSError:
                logging.error("task %s start Popen error, invalid cmd", cmd_list)
                self.result_info["result"] = ResultLevel.FAIL.name
                self.result_info["error_msg"] = RESULT_LEVEL_ERR_MSG_DICT.get(ResultLevel.FAIL.name)
                self.runtime_status = FAILED_STATUS
                return False, "start command is invalid, popen failed"
            finally:
                if isinstance(logfile, io.TextIOWrapper) and not logfile.closed:
                    logfile.close()

            self.pid = child.pid
            logging.debug("start task %s pid %d", self.name, self.pid)
            self.runtime_status = RUNNING_STATUS
            if self.heartbeat_interval > 0:
                self.last_heartbeat = time.perf_counter()
            return True, "start task success"
        return True, "task is running, please wait to finish"

    def stop(self):
        """stop"""
        self.period_enabled = False
        try:
            if not validate_command_string(self.task_stop):
                return False, "task_stop cmd validate failed"

            if self.runtime_status != RUNNING_STATUS:
                return False, "task %s is not running, stop failed" % self.name

            cmd_list = shlex.split(self.task_stop)
            if cmd_list[-1] == "$pid":
                cmd_list[-1] = str(self.pid)
            subprocess.Popen(cmd_list, stdout=subprocess.PIPE, close_fds=True)
            return True, "task %s stop success" % self.name
        except OSError:
            logging.error("task stop Popen failed, invalid cmd")
            return False, "Failed to execute the stop command for task %s" % self.name
        except Exception as e:
            logging.error("task %s stop failed with an exception: %s", self.name, str(e))
            return False, "Failed to execute the stop command for task %s" % self.name
        finally:
            logging.debug("stop task %s", self.name)
            self.post()

    def get_status(self):
        """get status"""
        return self.runtime_status

    def get_result(self):
        """get result"""
        return self.result_info

    def onstart_handle(self):
        if not self.load_enabled:
            return False
        if not self.onstart:
            return False
        res, _ = self.start()
        if not res:
            return False
        set_runtime_status(self.name, RUNNING_STATUS)
        return True

    def check_conflict(self):
        logging.debug("check conflict, task_name: %s, conflict: %s", self.name, self.conflict)
        try:
            target_argv = shlex.split(self.task_start)
        except ValueError as e:
            logging.error("task %s failed to parse task_start: %s", self.name, str(e))
            return False
        if not target_argv:
            logging.error("task %s: task_start is empty", self.name)
            return False

        pid_list = []
        self_pid = os.getpid()
        try:
            proc_entries = os.listdir("/proc")
        except OSError as e:
            logging.error("task %s failed to list /proc: %s", self.name, str(e))
            return False
        for entry in proc_entries:
            if not entry.isdigit():
                continue
            pid = int(entry)
            # never treat the syssentry process itself as a conflict
            if pid == self_pid:
                continue
            if cmdline_matches(pid, target_argv):
                pid_list.append(pid)
        logging.debug("current pid_list = %s", pid_list)

        if self.conflict == "kill" and pid_list:
            kill_failed = False
            for pid in pid_list:
                if not cmdline_matches(pid, target_argv):
                    continue
                if not kill_and_verify(pid, target_argv, self.name):
                    kill_failed = True
            if kill_failed:
                logging.error("task %s: failed to kill some conflict processes, refuse to start",
                              self.name)
                return False
        elif self.conflict == "down" and pid_list:
            logging.warning("the conflict field is set to down, so program = [%s] is exited!", self.name)
            return False
        return True

    def load_env_file(self):
        # read config
        self.environ_conf = dict(os.environ)
        try:
            fd = os.open(self.env_file, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError as e:
            logging.error("task %s open env_file %s failed: %s, use default environ",
                          self.name, self.env_file, str(e))
            return
        try:
            st_mode = os.fstat(fd).st_mode
        except OSError as e:
            logging.error("task %s stat env_file %s failed: %s, use default environ",
                          self.name, self.env_file, str(e))
            os.close(fd)
            return
        if not stat.S_ISREG(st_mode):
            logging.error("task %s env_file %s is not a regular file, use default environ",
                          self.name, self.env_file)
            os.close(fd)
            return
        with os.fdopen(fd, 'r') as file:
            for line in file:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip('"')
                if not key or not value or not ENV_KEY_PATTERN.match(key):
                    logging.warning("env_file = %s format is error, use default environ", self.env_file)
                    continue
                if is_dangerous_env_key(key):
                    logging.warning("env %s is unsafe and user configuration is forbidden. ignore it", key)
                    continue
                self.environ_conf[key] = value
                logging.debug("environ key=%s, value=%s", key, value)

        logging.debug("the subprocess=[%s] begin to run", self.name)
