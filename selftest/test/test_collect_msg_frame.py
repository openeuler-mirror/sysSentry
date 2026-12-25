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

"""Regression test: the collector must be able to answer payloads larger than 9999 bytes.

GET_IO_DATA for a handful of disks already builds a response of tens of KiB. When the
length field of the message header is too narrow, the collector writes a longer field
than the client reads, the client parses a truncated length and reports "Parse failed"
for perfectly valid data.
"""

import importlib.util
import json
import os
import sys
import tempfile
import threading
import time
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.join(REPO_ROOT, "src", "services"))

# The Makefile installs libsentry/python/pySentryCollector/collect_plugin.py next to
# the collector modules; load it under that name so collect_io's relative import works.
_PLUGIN_SRC = os.path.join(
    REPO_ROOT, "src", "libsentry", "python", "pySentryCollector", "collect_plugin.py"
)
if "services.sentryCollector.collect_plugin" not in sys.modules:
    _spec = importlib.util.spec_from_file_location(
        "services.sentryCollector.collect_plugin", _PLUGIN_SRC
    )
    _module = importlib.util.module_from_spec(_spec)
    sys.modules["services.sentryCollector.collect_plugin"] = _module
    _spec.loader.exec_module(_module)

from services.sentryCollector import collect_io, collect_server  # noqa: E402
from libsentry.python.pySentryCollector import collect_plugin  # noqa: E402

PERIOD_TIME = 1
MAX_SAVE = 4
IOTYPES = ["read", "write", "flush", "discard"]
NUM_DISKS = 10
NUM_STAGES = 15


class TestCollectorLargeResponse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.mkdtemp(prefix="sentry_collect_")
        cls._socket_path = os.path.join(cls._tmpdir, "collector.sock")

        collect_server.SENTRY_RUN_DIR = cls._tmpdir
        collect_server.COLLECT_SOCKET_PATH = cls._socket_path
        collect_plugin.COLLECT_SOCKET_PATH = cls._socket_path

        cls.disks = ["nvme%dn%d" % (i, i) for i in range(NUM_DISKS)]
        cls.stages = ["stage%02d" % i for i in range(NUM_STAGES)]

        collect_io.IO_CONFIG_DATA.clear()
        collect_io.IO_CONFIG_DATA.extend([PERIOD_TIME, MAX_SAVE])
        collect_io.IO_GLOBAL_DATA.clear()
        for disk in cls.disks:
            collect_io.IO_GLOBAL_DATA[disk] = {}
            for stage in cls.stages:
                collect_io.IO_GLOBAL_DATA[disk][stage] = {}
                for iotype in IOTYPES:
                    collect_io.IO_GLOBAL_DATA[disk][stage][iotype] = [
                        [1.25, 0, 2.5, 100],
                        [3.5, 0, 4.25, 120],
                        [5.75, 0, 6.0, 140],
                        [7.0, 0, 8.5, 160],
                    ]

        cls.server = collect_server.CollectServer()
        cls.thread = threading.Thread(target=cls.server.server_loop, daemon=True)
        cls.thread.start()
        time.sleep(0.5)

        # The payload has to be big enough to need more than four length digits.
        cls.expected_payload_len = len(
            cls.server.get_io_data(
                {
                    "period": PERIOD_TIME,
                    "disk_list": json.dumps(cls.disks),
                    "stage": json.dumps(cls.stages),
                    "iotype": json.dumps(IOTYPES),
                }
            )
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.stop_event.set()
        cls.thread.join(timeout=5)
        collect_io.IO_GLOBAL_DATA.clear()
        collect_io.IO_CONFIG_DATA.clear()

    def test_payload_exceeds_four_digits(self):
        self.assertGreater(self.expected_payload_len, 9999)

    def test_large_response_roundtrip(self):
        result = collect_plugin.get_io_data(
            PERIOD_TIME, self.disks, self.stages, IOTYPES
        )
        self.assertEqual(0, result["ret"], result.get("message"))
        payload = json.loads(result["message"])
        self.assertEqual(len(self.disks), len(payload))
        for disk in self.disks:
            self.assertEqual(len(self.stages), len(payload[disk]))


if __name__ == "__main__":
    unittest.main()
