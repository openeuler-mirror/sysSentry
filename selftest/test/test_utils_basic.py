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

"""
Unit tests for the basic functions of syssentry.utils.

Covered functions (previously without unit-test coverage):
    - is_dangerous_env_key
    - cmdline_path
    - recv_all
    - get_current_time_string
"""

import datetime
import socket

import pytest

from syssentry.utils import (
    is_dangerous_env_key,
    cmdline_path,
    recv_all,
    get_current_time_string,
)


class TestIsDangerousEnvKey:
    """Test cases for is_dangerous_env_key"""

    @pytest.mark.parametrize(
        "env_name",
        [
            "LD_PRELOAD",
            "LD_LIBRARY_PATH",
            "PATH",
            "PYTHONPATH",
            "NODE_PATH",
            "PERL5LIB",
            "PERL5OPT",
            "BASH_ENV",
            "ENV",
            "IFS",
            "HOME",
            "HISTFILE",
            "JAVA_TOOL_OPTIONS",
            "LUA_INIT",
            "RUBYOPT",
            "R_PROFILE_USER",
            "TMPDIR",
            "MALLOC_CHECK_",
        ],
    )
    def test_dangerous_keys(self, env_name):
        assert is_dangerous_env_key(env_name) is True

    @pytest.mark.parametrize(
        "env_name, dangerous",
        [
            ("ld_preload", True),
            ("ld_library_path", True),
            ("path", True),
            ("pythonpath", True),
            ("home", True),
            ("Home", True),
            ("Bash_Env", True),
            ("Env", True),
        ],
    )
    def test_case_insensitive(self, env_name, dangerous):
        assert is_dangerous_env_key(env_name) is dangerous

    @pytest.mark.parametrize(
        "env_name",
        [
            "USER",
            "LANG",
            "TERM",
            "SHELL",
            "DISPLAY",
            "MY_LD_FOO",      # prefix is not exactly LD_ (LD_FOO would be, MY_LD_FOO is not)
            "SAFE_PATH_VAR",
            "PYTHONPATH_SAFE", # PYTHONPATH_ does not match ^PYTHONPATH$
        ],
    )
    def test_safe_keys(self, env_name):
        assert is_dangerous_env_key(env_name) is False


class TestCmdlinePath:
    """Test cases for cmdline_path"""

    @pytest.mark.parametrize(
        "pid, expected",
        [
            (1234, "/proc/1234/cmdline"),
            (0, "/proc/0/cmdline"),
            (1, "/proc/1/cmdline"),
            (-1, "/proc/-1/cmdline"),
            (99999, "/proc/99999/cmdline"),
        ],
    )
    def test_cmdline_path(self, pid, expected):
        assert cmdline_path(pid) == expected


class FakeSocket:
    """A minimal stand-in for a socket used by recv_all"""

    def __init__(self, chunks=None, error=None):
        self._chunks = list(chunks) if chunks else []
        self._error = error
        self.recv_calls = 0

    def recv(self, n):
        self.recv_calls += 1
        if self._error is not None:
            raise self._error
        if not self._chunks:
            return b""
        return self._chunks.pop(0)


class TestRecvAll:
    """Test cases for recv_all"""

    @pytest.mark.parametrize("length", [0, -1, -100])
    def test_non_positive_length_returns_empty(self, length):
        assert recv_all(FakeSocket(), length) == b""

    def test_single_chunk(self):
        sock = FakeSocket(chunks=[b"abcdefg"])
        assert recv_all(sock, 7) == b"abcdefg"
        assert sock.recv_calls == 1

    def test_multiple_chunks(self):
        sock = FakeSocket(chunks=[b"abc", b"defg"])
        assert recv_all(sock, 7) == b"abcdefg"

    def test_exact_length_one_byte_at_a_time(self):
        sock = FakeSocket(chunks=[b"a", b"b", b"c"])
        assert recv_all(sock, 3) == b"abc"

    def test_connection_closed_early_raises(self):
        sock = FakeSocket(chunks=[b"ab"])
        with pytest.raises(ConnectionError):
            recv_all(sock, 7)

    def test_empty_socket_raises_when_length_positive(self):
        sock = FakeSocket(chunks=[])
        with pytest.raises(ConnectionError):
            recv_all(sock, 4)

    def test_socket_error_propagated(self):
        err = socket.timeout("timed out")
        sock = FakeSocket(error=err)
        with pytest.raises(socket.timeout):
            recv_all(sock, 4)


class TestGetCurrentTimeString:
    """Test cases for get_current_time_string"""

    def test_format_is_parseable(self):
        s = get_current_time_string()
        # the string must be exactly 19 chars and parseable as the expected format
        assert len(s) == 19
        datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")

    def test_is_utc_plus_8(self):
        s = get_current_time_string()
        utc8 = datetime.timezone(datetime.timedelta(hours=8))
        # strptime yields a naive datetime; attach the UTC+8 tzinfo to compare
        parsed = datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=utc8)
        now_utc8 = datetime.datetime.now(utc8).replace(microsecond=0)
        # the reported time should be within a minute of the real UTC+8 wall clock
        delta = abs((parsed - now_utc8).total_seconds())
        assert delta <= 60

    def test_returns_string(self):
        assert isinstance(get_current_time_string(), str)
