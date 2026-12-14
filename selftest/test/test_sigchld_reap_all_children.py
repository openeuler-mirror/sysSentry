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

"""Regression test: one untracked child must not skip reaping tracked tasks.

The stop path spawns a helper process that is not registered in TasksMap.
When that helper and a tracked task exit before the SIGCHLD handler runs,
the handler reaps the helper first.  It must keep draining the remaining
children instead of breaking out, otherwise the tracked task stays a
zombie and its runtime status never leaves RUNNING.
"""

import signal
import sys
import types
import unittest
from unittest import mock

# A busy loop inside the handler would hang the whole test run, so the fake
# waitpid fails the test after a bounded number of calls instead of spinning.
MAX_WAITPID_CALLS = 20

# syssentry.syssentry imports the alarm client at module import time.  The
# unit-test environment only needs that name to exist; the handler under test
# never calls it.
try:
    from xalarm import register_xalarm as _register_xalarm  # noqa: F401
    from xalarm import xalarm_api as _xalarm_api  # noqa: F401
except ImportError:
    if "xalarm" not in sys.modules:
        _pkg = types.ModuleType("xalarm")
        _pkg.__path__ = []
        sys.modules["xalarm"] = _pkg
    _register_xalarm = types.ModuleType("xalarm.register_xalarm")
    for _name in ("xalarm_register", "xalarm_getid", "xalarm_getlevel",
                  "xalarm_gettype", "xalarm_gettime", "xalarm_getdesc",
                  "xalarm_unregister"):
        setattr(_register_xalarm, _name, lambda *args, **kwargs: 0)
    _xalarm_api = types.ModuleType("xalarm.xalarm_api")
    _xalarm_api.Xalarm = object
    sys.modules["xalarm.register_xalarm"] = _register_xalarm
    sys.modules["xalarm.xalarm_api"] = _xalarm_api

from syssentry import syssentry
from syssentry import mod_status
from syssentry.global_values import InspectTask
from syssentry.task_map import TasksMap, PERIOD_TYPE


class TestSigchldHandler(unittest.TestCase):
    def setUp(self):
        TasksMap.tasks_dict.clear()
        TasksMap.init_task_map()
        self.task = InspectTask("probe", "PERIOD", None, None, "true", "true")
        self.task.pid = 4242
        self.task.runtime_status = mod_status.RUNNING_STATUS
        self.task.period_enabled = True
        TasksMap.add_task(self.task, PERIOD_TYPE, "probe")

    def tearDown(self):
        TasksMap.tasks_dict.clear()

    def test_untracked_child_does_not_skip_task_status_update(self):
        # Reap the untracked helper, then the tracked task, then keep reporting
        # "children exist but none changed state" the way WNOHANG does.
        exits = [(9999, 0), (4242, 0)]
        seen = []

        def fake_waitpid(pid, flags):
            seen.append((pid, flags))
            if len(seen) > MAX_WAITPID_CALLS:
                raise AssertionError(
                    "sigchld_handler kept calling waitpid after WNOHANG "
                    "returned (0, 0): the handler busy-loops")
            if exits:
                return exits.pop(0)
            return (0, 0)

        with mock.patch.object(syssentry.os, "waitpid", side_effect=fake_waitpid):
            syssentry.sigchld_handler(signal.SIGCHLD, None)

        self.assertEqual(self.task.runtime_status, mod_status.WAITING_STATUS)
        self.assertGreaterEqual(len(seen), 2)

    def test_no_busy_loop_when_no_child_changed_state(self):
        # A SIGCHLD can arrive for a child that is still running (e.g. stopped
        # or already reaped by subprocess.run), so waitpid(-1, WNOHANG) legally
        # returns (0, 0).  The handler must stop instead of spinning.
        seen = []

        def fake_waitpid(pid, flags):
            seen.append((pid, flags))
            if len(seen) > MAX_WAITPID_CALLS:
                raise AssertionError(
                    "sigchld_handler busy-loops on waitpid returning (0, 0)")
            return (0, 0)

        with mock.patch.object(syssentry.os, "waitpid", side_effect=fake_waitpid):
            syssentry.sigchld_handler(signal.SIGCHLD, None)

        self.assertLessEqual(len(seen), 2)
        self.assertEqual(self.task.runtime_status, mod_status.RUNNING_STATUS)


if __name__ == "__main__":
    unittest.main()
