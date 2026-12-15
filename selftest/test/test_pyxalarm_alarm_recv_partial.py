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

"""Regression test: a short socket recv must not discard alarm frame bytes."""

import socket
import threading
import time
import unittest

from xalarm.register_xalarm import ALARM_REPORT_LEN, AlarmRegister
from xalarm.xalarm_api import Xalarm, alarm_stu2bin


class TestAlarmRecvPartialFrame(unittest.TestCase):
    def test_alarm_recv_assembles_frame_split_across_recv(self):
        recv_sock, send_sock = socket.socketpair()
        recv_sock.setblocking(False)

        register = object.__new__(AlarmRegister)
        register.id_filter = [True] * 128
        register.socket = recv_sock
        register.thread_should_stop = False
        received = []
        register.callback = lambda info: received.append(info.alarm_id)

        worker = threading.Thread(target=register.alarm_recv)
        worker.daemon = True
        worker.start()
        try:
            frame = alarm_stu2bin(Xalarm(1002, 1, 1, 1000, 0, "split frame"))
            self.assertEqual(len(frame), ALARM_REPORT_LEN)

            # Deliver the fixed-size frame in two pieces, like a partial socket read.
            send_sock.sendall(frame[:1000])
            time.sleep(0.2)
            send_sock.sendall(frame[1000:])

            deadline = time.time() + 2
            while not received and time.time() < deadline:
                time.sleep(0.02)
            self.assertEqual(received, [1002])
        finally:
            register.thread_should_stop = True
            worker.join(timeout=2)
            send_sock.close()
            recv_sock.close()


if __name__ == "__main__":
    unittest.main()
