# coding: utf-8
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# sysSentry is licensed under the Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.coscl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
# PURPOSE.
# See the Mulan PSL v2 for more details.

"""Regression test: the alarm message limit is 8191 utf-8 bytes, not 8191 characters.

xalarm_report() measured the message in characters and padded it to 8192
characters before encoding it, so struct.pack() silently cut every message
whose utf-8 form was longer than 8192 bytes, for example more than 2730
Chinese characters.  The cut landed in the middle of a character and removed
the terminating NUL, so subscribers could not decode the message and lost the
whole alarm while xalarm_report() still returned True.

The modules are loaded from the repository under the names the Makefile
installs them with (xalarm.xalarm_api, xalarm.sentry_notify and
xalarm.register_xalarm), so the test checks the sources of the current tree
rather than an already installed package.

The description of a report frame must be null terminated inside its 8192-byte
field.  Such a frame only comes from a faulty sender and its description is
already cut, so xalarmd drops it instead of broadcasting it.
"""

import importlib.util
import os
import shutil
import socket
import sys
import tempfile
import types
import unittest
from unittest import mock

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

MSG_FIELD_BYTES = 8192
MSG_MAX_BYTES = MSG_FIELD_BYTES - 1
ALARM_ID = 1002
CN = "内"
EMOJI = "😀"


def _load_as(module_name, relpath):
    spec = importlib.util.spec_from_file_location(module_name, os.path.join(REPO_ROOT, relpath))
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


if "xalarm" not in sys.modules:
    try:
        import xalarm  # noqa: F401
    except ImportError:
        _pkg = types.ModuleType("xalarm")
        _pkg.__path__ = []
        sys.modules["xalarm"] = _pkg

xalarm_api = _load_as("xalarm.xalarm_api", os.path.join("src", "services", "xalarm", "xalarm_api.py"))
sentry_notify = _load_as("xalarm.sentry_notify", os.path.join("src", "libsentry", "python", "pySentryNotify", "sentry_notify.py"))
register_xalarm = _load_as("xalarm.register_xalarm", os.path.join("src", "libs", "pyxalarm", "register_xalarm.py"))


class TestXalarmReportMsgLength(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="xalarm_msg_len_")
        self.addCleanup(shutil.rmtree, self.tmpdir, ignore_errors=True)

        run_dir = os.path.join(self.tmpdir, "xalarm")
        os.mkdir(run_dir)
        report_path = os.path.join(run_dir, "report")

        self.report_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.report_sock.bind(report_path)
        self.report_sock.setblocking(False)
        self.addCleanup(self.report_sock.close)

        for attr, value in (("DIR_XALARM", run_dir), ("PATH_REPORT_ALARM", report_path)):
            patcher = mock.patch.object(sentry_notify, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _report(self, msg):
        accepted = sentry_notify.xalarm_report(ALARM_ID, 2, 1, msg)
        try:
            frame, _ = self.report_sock.recvfrom(MSG_FIELD_BYTES + 64)
        except BlockingIOError:
            frame = None
        return accepted, frame

    def assert_delivered(self, msg):
        accepted, frame = self._report(msg)
        self.assertTrue(accepted, "a message within the limit must be reported")
        self.assertIsNotNone(frame, "a reported message must be sent")
        payload = frame[-xalarm_api.MAX_MSG_LEN:]
        self.assertTrue(payload.startswith(msg.encode("utf-8")), "message content must not be cut")
        self.assertTrue(payload.endswith(b"\x00"), "message must be null terminated")
        desc = register_xalarm.xalarm_getdesc(xalarm_api.alarm_bin2stu(frame))
        self.assertEqual(msg, desc)

    def assert_rejected(self, msg):
        accepted, frame = self._report(msg)
        self.assertFalse(accepted, "a message over the limit must be rejected")
        self.assertIsNone(frame, "a rejected message must not be sent")

    def test_message_field_is_8192_bytes(self):
        self.assertEqual(MSG_FIELD_BYTES, xalarm_api.MAX_MSG_LEN)
        self.assertEqual(MSG_FIELD_BYTES, sentry_notify.MAX_PUC_PARAS_LEN)

    def test_ascii_message_of_8191_bytes_is_delivered(self):
        self.assert_delivered("a" * MSG_MAX_BYTES)

    def test_ascii_message_of_8192_bytes_is_rejected(self):
        self.assert_rejected("a" * MSG_FIELD_BYTES)

    def test_chinese_message_of_8190_bytes_is_delivered(self):
        self.assertEqual(3, len(CN.encode("utf-8")))
        self.assert_delivered(CN * 2730)

    def test_chinese_message_of_8193_bytes_is_rejected(self):
        self.assert_rejected(CN * 2731)

    def test_message_is_measured_in_bytes_not_characters(self):
        self.assert_rejected(CN * MSG_MAX_BYTES)

    def test_mixed_message_filling_the_limit_is_delivered(self):
        msg = (CN + "a" + EMOJI) * 1023 + CN + EMOJI
        self.assertEqual(MSG_MAX_BYTES, len(msg.encode("utf-8")))
        self.assert_delivered(msg)
        self.assert_rejected(msg + "a")

    def test_message_that_is_not_a_utf8_string_is_rejected(self):
        for msg in (b"abc", None, "\ud800"):
            with self.subTest(msg=msg):
                self.assert_rejected(msg)


class TestXalarmMsgLengthApi(unittest.TestCase):
    def test_xalarm_rejects_str_of_8192_bytes(self):
        for msg in ("a" * MSG_FIELD_BYTES, CN * 2731):
            with self.subTest(msg_len=len(msg.encode("utf-8"))):
                with self.assertRaises(ValueError):
                    xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, msg)

    def test_xalarm_accepts_str_of_8191_bytes(self):
        xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "a" * MSG_MAX_BYTES)
        xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, CN * 2730)

    def test_alarm_stu2bin_rejects_message_of_8192_bytes(self):
        alarm = xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "")
        alarm._msg1 = "a" * MSG_FIELD_BYTES
        with self.assertRaises(ValueError):
            xalarm_api.alarm_stu2bin(alarm)

    def test_alarm_stu2bin_pads_message_with_null_bytes(self):
        alarm = xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, CN * 2730)
        frame = xalarm_api.alarm_stu2bin(alarm)
        self.assertEqual(xalarm_api.struct.calcsize(f"@HBBll{xalarm_api.MAX_MSG_LEN}s"), len(frame))
        self.assertTrue(frame.endswith(b"\x00\x00"))

    def test_msg1_setter_rejects_str_of_8192_bytes(self):
        alarm = xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "")
        for msg in ("a" * MSG_FIELD_BYTES, CN * 2731):
            with self.subTest(msg_len=len(msg.encode("utf-8"))):
                with self.assertRaises(ValueError):
                    alarm.msg1 = msg

    def test_msg1_setter_accepts_str_of_8191_bytes(self):
        alarm = xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "")
        alarm.msg1 = "a" * MSG_MAX_BYTES
        alarm.msg1 = CN * 2730

    def test_msg1_setter_accepts_a_decoded_message_field(self):
        alarm = xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "")
        alarm.msg1 = bytes(MSG_FIELD_BYTES)
        with self.assertRaises(ValueError):
            alarm.msg1 = bytes(MSG_FIELD_BYTES + 1)


class TestAlarmMsgTerminated(unittest.TestCase):
    @staticmethod
    def frame(payload):
        return xalarm_api.struct.pack(f"@HBBll{xalarm_api.MAX_MSG_LEN}s", ALARM_ID, 2, 1, 0, 0, payload)

    def test_reported_frame_is_null_terminated(self):
        frame = xalarm_api.alarm_stu2bin(xalarm_api.Xalarm(ALARM_ID, 1, 2, 0, 0, "a" * MSG_MAX_BYTES))
        self.assertTrue(xalarm_api.alarm_msg_terminated(frame))

    def test_frame_filling_the_message_field_is_not_terminated(self):
        self.assertFalse(xalarm_api.alarm_msg_terminated(self.frame(b"b" * MSG_FIELD_BYTES)))

    def test_frame_cut_at_8192_bytes_is_not_terminated(self):
        payload = (CN * 2731).encode("utf-8")
        self.assertGreater(len(payload), MSG_FIELD_BYTES)
        self.assertFalse(xalarm_api.alarm_msg_terminated(self.frame(payload)))


if __name__ == "__main__":
    unittest.main()
