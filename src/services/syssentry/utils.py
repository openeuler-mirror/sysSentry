# coding: utf-8
# Copyright (c) 2024 Huawei Technologies Co., Ltd.
# sysSentry is licensed under the Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.coscl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
# PURPOSE.
# See the Mulan PSL v2 for more details.

"""
some common function
"""
import logging
import os
import signal
import socket
import subprocess
import shlex
import re
import time

from datetime import datetime, timezone, timedelta

from .constants import (
    DEFAULT_ALARM_CLEAR_TIME,
    MAX_ALARM_CLEAR_TIME,
    TRUSTED_ENV_FILE_DIRS,
    ENV_BLACKLIST_PATTERNS,
    CONFLICT_VALUES_SET,
    MIN_ALARM_ID,
    MAX_ALARM_ID,
)

# Security: Maximum allowed message length to prevent DoS attacks
MAX_MSG_LEN = 10 * 1024 * 1024  # 10MB

# Timeouts used when killing a conflicting process and verifying it has exited.
KILL_VERIFY_TIMEOUT = 2.0
KILL_POLL_INTERVAL = 0.05

CMD_STRING_WHITELIST = ["kill $pid"]

# Base safe characters: letters, numbers, spaces, comma, hyphens, underscore, dot, slash
CMD_SAFE_PATTERN = re.compile(r'^[a-zA-Z0-9 ,_./-]+$')


def recv_all(sock: socket.socket, length: int) -> bytes:
    """Receive exactly `length` bytes from the socket.

    socket.recv() may return fewer bytes than requested, especially on
    stream sockets. This function loops until all requested bytes are
    received or the connection is closed / an error occurs.

    Returns the received data as bytes.
    Raises ConnectionError if the peer closes the connection before all
    bytes are received.
    Raises OSError (propagated from sock.recv()) on other socket errors,
    e.g. timeout or connection reset.
    """
    if length <= 0:
        return b""
    data = b""
    while len(data) < length:
        chunk = sock.recv(length - len(data))
        if not chunk:
            # Connection closed by peer before all data received
            raise ConnectionError(
                f"Connection closed: received {len(data)} of {length} bytes"
            )
        data += chunk
    return data


def validate_command_string(cmd: str) -> bool:
    """
    Validate if a command string contains only safe characters

    Args:
        cmd: Command string to validate

    Returns:
        bool: True if valid, False otherwise
    """
    # 1. Type check
    if not isinstance(cmd, str):
        return False

    # 2. Empty string check
    if not cmd or not cmd.strip():
        return False

    # 3. whitelist check
    if cmd in CMD_STRING_WHITELIST:
        return True

    # 4. Consecutive dots are not allowed, e.g., '..'
    if ".." in cmd:
        return False

    # 5. Additional security checks: check for dangerous patterns
    # Check for dangerous command combinations
    dangerous_patterns = [
        r'[;&|`]',           # Shell operators
        r'\$\(',             # Command substitution
        r'\(\(',             # Arithmetic operations
        r'\$\{',             # Variable substitution
        r'\n',               # Newline
        r'\r',               # Carriage return
        r'\t',               # Tab
        r'\s+\|\s+',         # Pipe operator
        r'\s+>\s+',          # Output redirection
        r'\s+<\s+',          # Input redirection
        r'&&',               # Logical AND
        r'\|\|',             # Logical OR
        r'\\',               # Backslash escape
        r'\$\w+',            # Variable reference
    ]
    for dangerous in dangerous_patterns:
        if re.search(dangerous, cmd):
            return False

    # 6. Build allowed character set
    if not CMD_SAFE_PATTERN.match(cmd):
        return False
    return True


def run_cmd(cmd):
    """run cmd use subprocess.run"""
    if not validate_command_string(cmd):
        return None
    result = subprocess.run(shlex.split(cmd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return result


def run_popen(cmd):
    """run cmd use subprocess.Popen"""
    if not validate_command_string(cmd):
        return None
    pipe = subprocess.Popen(shlex.split(cmd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return pipe


def is_exists_cmd(cmd: str) -> bool:
    """Checking Whether a Command Exists in the Environment"""
    res = run_cmd(f"/usr/bin/which {cmd}")
    if not res:
        return False
    if res.returncode:
        return False
    return True


def get_process_pid(process_name):
    """get the PID of a specified program."""
    process_pid = -1
    if "/" in process_name:
        process_name = process_name.split("/")[-1]
    res = run_cmd('/usr/bin/pgrep -x {}'.format(process_name))
    if not res:
        return process_pid
    if res.returncode == 0:
        process_pid = res.stdout.decode().strip()
        try:
            process_pid = int(process_pid)
        except ValueError:
            process_pid = 0
    return process_pid


def get_current_time_string():
    """get time"""
    current_utc_time = datetime.now(timezone.utc)
    utc8_timezone = timezone(timedelta(hours=8))
    return current_utc_time.astimezone(utc8_timezone).strftime("%Y-%m-%d %H:%M:%S")


def execute_command(cmd_list, timeout=None):
    try:
        process = subprocess.run(
            cmd_list,
            shell=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            timeout=timeout,
        )
        returncode = process.returncode
        if returncode != 0:
            logging.error("execute command with illegal returncode")
            return None
        return process.stdout
    except subprocess.TimeoutExpired:
        logging.error("execute command timeout: %s", cmd_list[0] if cmd_list else "")
        return None
    except Exception as e:
        logging.error("failed to execute command with error: %s", str(e))
        return None


def is_dangerous_env_key(env_name):
    """Check whether the env is in the blacklist."""
    for pattern in ENV_BLACKLIST_PATTERNS:
        if re.match(pattern, env_name, re.IGNORECASE):
            return True
    return False


def cmdline_path(pid):
    """get the path of the /proc cmdline file of process pid"""
    return "/proc/%d/cmdline" % pid


def cmdline_matches(pid, target_argv):
    """check whether the command line of process pid equals target_argv exactly.

    A process is a conflict only when its argv (command and every argument) is
    identical to target_argv: no more and no fewer tokens. An empty target_argv
    never matches, so processes with no arguments are never reported.
    """
    if not target_argv:
        return False
    try:
        with open(cmdline_path(pid), "rb") as cmdline_file:
            raw = cmdline_file.read()
    except OSError:
        return False
    argv = [token.decode("utf-8", "replace") for token in raw.split(b"\0") if token]
    return argv == target_argv


def send_signal(pid, sig, task_name=""):
    """send signal to pid. Returns True on success or when the process is
    already gone; False on failure (permission denied or other error).

    task_name is only used for logging context.
    """
    try:
        os.kill(pid, sig)
    except ProcessLookupError:
        return True
    except PermissionError as e:
        logging.error("task %s: permission denied to signal pid %d: %s",
                      task_name, pid, str(e))
        return False
    except OSError as e:
        logging.error("task %s: failed to signal pid %d: %s",
                      task_name, pid, str(e))
        return False
    return True


def wait_exit(pid, target_argv):
    """poll until pid's cmdline no longer matches target_argv or the
    KILL_VERIFY_TIMEOUT deadline is reached.

    Returns True if the process is gone (exited/zombie/recycled),
    False on timeout.
    """
    deadline = time.monotonic() + KILL_VERIFY_TIMEOUT
    while time.monotonic() < deadline:
        if not cmdline_matches(pid, target_argv):
            return True
        time.sleep(KILL_POLL_INTERVAL)
    return False


def kill_and_verify(pid, target_argv, task_name=""):
    """send SIGTERM, verify the process exits, escalate to SIGKILL if needed.

    Returns True if the process is gone; False on failure.

    task_name is only used for logging context.
    """
    if not send_signal(pid, signal.SIGTERM, task_name):
        return False
    if wait_exit(pid, target_argv):
        return True
    logging.warning("task %s: pid %d did not exit after SIGTERM, escalating to SIGKILL",
                    task_name, pid)
    if not send_signal(pid, signal.SIGKILL, task_name):
        return False
    return wait_exit(pid, target_argv)


def validate_alarm_id(mod_name, alarm_id_str):
    """
    Validate alarm_id configuration - must be a positive integer and in [MIN_ALARM_ID, MAX_ALARM_ID].
    :param mod_name: module name for logging
    :param alarm_id_str: alarm_id value from config
    :return: valid alarm_id (int) or None if invalid
    """
    if alarm_id_str is None or alarm_id_str == "":
        logging.error("mod %s: alarm_id must be an integer, got '%s'", mod_name, alarm_id_str)
        return None

    try:
        alarm_id = int(alarm_id_str)
        if alarm_id < MIN_ALARM_ID or alarm_id > MAX_ALARM_ID:
            logging.error(
                "mod %s: alarm_id must be in [%d, %d], got '%s'",
                mod_name,
                MIN_ALARM_ID,
                MAX_ALARM_ID,
                alarm_id_str
            )
            return None
        return alarm_id
    except ValueError:
        logging.error("mod %s: alarm_id must be an integer, got '%s'", mod_name, alarm_id_str)
        return None


def validate_alarm_clear_time(mod_name, clear_time_str):
    """
    Validate alarm_clear_time configuration - must be a positive integer.
    :param mod_name: module name for logging
    :param clear_time_str: alarm_clear_time value from config
    :return: valid alarm_clear_time (int) or DEFAULT_ALARM_CLEAR_TIME if invalid
    """
    if clear_time_str is None or clear_time_str == "":
        logging.warning("mod %s: alarm_clear_time not set, use %d as default", mod_name, DEFAULT_ALARM_CLEAR_TIME)
        return DEFAULT_ALARM_CLEAR_TIME

    try:
        clear_time = int(clear_time_str)
        if clear_time <= 0:
            logging.warning("mod %s: alarm_clear_time must be a positive integer, got '%s', use default value %d",
                            mod_name, clear_time_str, DEFAULT_ALARM_CLEAR_TIME)
            return DEFAULT_ALARM_CLEAR_TIME
        if clear_time > MAX_ALARM_CLEAR_TIME:
            logging.warning("mod %s: alarm_clear_time must not exceed %d, got '%s', use default max value %d",
                            mod_name, MAX_ALARM_CLEAR_TIME, clear_time_str, MAX_ALARM_CLEAR_TIME)
            return MAX_ALARM_CLEAR_TIME
        return clear_time
    except ValueError:
        logging.error("mod %s: alarm_clear_time must be an integer, got '%s'", mod_name, clear_time_str)
        return DEFAULT_ALARM_CLEAR_TIME


def is_path_in_trusted_env_dir(path):
    """Check whether resolved path is inside one of the trusted env dirs.

    The input path is normalized and symlinks are resolved here so callers do
    not need to pre-resolve it. This keeps the trusted-directory boundary
    check robust against '..' segments or symlink-laden inputs.
    """
    real_path = os.path.realpath(path)
    for trusted_dir in TRUSTED_ENV_FILE_DIRS:
        trusted_real = os.path.realpath(trusted_dir)
        try:
            if os.path.commonpath([trusted_real, real_path]) == trusted_real:
                return True
        except ValueError:
            continue
    return False


def validate_env_file(mod_name, env_file_path):
    """
    Validate env_file configuration - must be a valid file path that exists,
    is a regular file, is readable, and resides in a trusted directory.

    Do not verify the ownership and write permissions of the env file. The
    trusted directory itself already has permission controls, so no further
    permission checks are performed.

    :param mod_name: module name for logging
    :param env_file_path: env_file value from config
    :return: valid env_file path or "" if invalid
    """
    if env_file_path is None:
        logging.error("mod %s: env_file is None", mod_name)
        return ""

    # Check if path contains valid characters (no injection attempts)
    if not isinstance(env_file_path, str):
        logging.error("mod %s: env_file must be a string path, got '%s'", mod_name, type(env_file_path))
        return ""

    if env_file_path == "":
        logging.error("mod %s: env_file is empty", mod_name)
        return ""

    # Normalize path and check for path traversal
    normalized_path = os.path.normpath(env_file_path)

    # Check if file exists
    if not os.path.exists(normalized_path):
        logging.error("mod %s: env_file '%s' does not exist", mod_name, env_file_path)
        return ""

    # Check if it's a regular file
    if not os.path.isfile(normalized_path):
        logging.error("mod %s: env_file '%s' is not a regular file", mod_name, env_file_path)
        return ""

    # Check if file is readable
    if not os.access(normalized_path, os.R_OK):
        logging.error("mod %s: env_file '%s' is not readable", mod_name, env_file_path)
        return ""

    # Resolve symlinks for the trusted-directory check and the return value.
    # is_path_in_trusted_env_dir normalizes its input independently.
    real_path = os.path.realpath(normalized_path)
    if not is_path_in_trusted_env_dir(real_path):
        logging.error("mod %s: env_file '%s' is outside trusted directories", mod_name, env_file_path)
        return ""

    return real_path


def validate_conflict(mod_name, conflict_value):
    """
    Validate conflict configuration - must be one of 'up', 'down', 'kill'.
    :param mod_name: module name for logging
    :param conflict_value: conflict value from config
    :return: valid conflict value or 'up' (default) if invalid
    """
    # Lazy import to avoid circular import: global_values imports utils at top level
    from .global_values import DEFAULT_CONFLICT

    if conflict_value is None or conflict_value == "":
        logging.error("mod %s: conflict must be one of 'up', 'down', 'kill', got '%s'", mod_name, conflict_value)
        return DEFAULT_CONFLICT

    conflict_value_strip = conflict_value.strip()
    if conflict_value_strip not in CONFLICT_VALUES_SET:
        logging.error("mod %s: conflict must be one of 'up', 'down', 'kill', got '%s'", mod_name, conflict_value_strip)
        return DEFAULT_CONFLICT

    return conflict_value_strip
