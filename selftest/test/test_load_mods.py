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

import unittest
import tempfile
import os
import sys
import configparser
from unittest import mock

import syssentry.utils as utils
from syssentry.load_mods import (
    parse_heartbeat_conf,
)
from syssentry.utils import (
    validate_alarm_id,
    validate_alarm_clear_time,
    validate_env_file,
    validate_conflict,
)
from syssentry.global_values import DEFAULT_ALARM_CLEAR_TIME, DEFAULT_CONFLICT
from syssentry.constants import MAX_ALARM_CLEAR_TIME


class TestValidateAlarmId(unittest.TestCase):
    """Test cases for alarm_id validation"""

    def test_valid_alarm_id(self):
        """Test with valid alarm_id values within allowed range"""
        self.assertEqual(validate_alarm_id("test_mod", "1001"), 1001)
        self.assertEqual(validate_alarm_id("test_mod", "1128"), 1128)
        self.assertEqual(validate_alarm_id("test_mod", "1001 "), 1001)
        self.assertEqual(validate_alarm_id("test_mod", " 1001 "), 1001)
        self.assertEqual(validate_alarm_id("test_mod", "   1001"), 1001)
        self.assertEqual(validate_alarm_id("test_mod", "  1128   "), 1128)
        self.assertEqual(validate_alarm_id("test_mod", " 1128 "), 1128)

    def test_invalid_alarm_id(self):
        """Test with invalid alarm_id values outside allowed range or non-integer"""
        self.assertIsNone(validate_alarm_id("test_mod", "0"))
        self.assertIsNone(validate_alarm_id("test_mod", "1"))
        self.assertIsNone(validate_alarm_id("test_mod", "100"))
        self.assertIsNone(validate_alarm_id("test_mod", "12345"))
        self.assertIsNone(validate_alarm_id("test_mod", "abc"))
        self.assertIsNone(validate_alarm_id("test_mod", "12.5"))
        self.assertIsNone(validate_alarm_id("test_mod", "1.0"))
        self.assertIsNone(validate_alarm_id("test_mod", ""))
        self.assertIsNone(validate_alarm_id("test_mod", None))
        self.assertIsNone(validate_alarm_id("test_mod", "  "))
        self.assertIsNone(validate_alarm_id("test_mod", "1abc"))
        self.assertIsNone(validate_alarm_id("test_mod", "abc123"))
        self.assertIsNone(validate_alarm_id("test_mod", "-1"))
        self.assertIsNone(validate_alarm_id("test_mod", "-100"))
        # Python int() accepts spaces around number, this is valid behavior
        self.assertIsNone(validate_alarm_id("test_mod", "  100  "))
        self.assertIsNone(validate_alarm_id("test_mod", "0x10"))  # hex format


class TestValidateAlarmClearTime(unittest.TestCase):
    """Test cases for alarm_clear_time validation"""

    def test_valid_integer_positive(self):
        """Test with valid positive integer values"""
        self.assertEqual(validate_alarm_clear_time("test_mod", "1"), 1)
        self.assertEqual(validate_alarm_clear_time("test_mod", "15"), 15)
        self.assertEqual(validate_alarm_clear_time("test_mod", "30"), 30)
        self.assertEqual(validate_alarm_clear_time("test_mod", "100"), 100)
        self.assertEqual(validate_alarm_clear_time("test_mod", "3600"), 3600)

    def test_invalid_non_integer(self):
        """Test with non-integer values, should return default"""
        self.assertEqual(validate_alarm_clear_time("test_mod", "abc"), DEFAULT_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", "12.5"), DEFAULT_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", ""), DEFAULT_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", None), DEFAULT_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", "  "), DEFAULT_ALARM_CLEAR_TIME)

    def test_invalid_zero(self):
        """Test with zero value, should return default (must be positive)"""
        self.assertEqual(validate_alarm_clear_time("test_mod", "0"), DEFAULT_ALARM_CLEAR_TIME)

    def test_invalid_negative(self):
        """Test with negative values, should return default"""
        self.assertEqual(validate_alarm_clear_time("test_mod", "-1"), DEFAULT_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", "-100"), DEFAULT_ALARM_CLEAR_TIME)

    def test_overflow_capped_to_max(self):
        """Test that values exceeding MAX_ALARM_CLEAR_TIME are capped to MAX_ALARM_CLEAR_TIME"""
        # boundary: MAX_ALARM_CLEAR_TIME itself is valid and returned as-is
        self.assertEqual(validate_alarm_clear_time("test_mod", str(MAX_ALARM_CLEAR_TIME)), MAX_ALARM_CLEAR_TIME)
        # values just above the cap are clamped down to MAX_ALARM_CLEAR_TIME
        self.assertEqual(validate_alarm_clear_time("test_mod", str(MAX_ALARM_CLEAR_TIME + 1)), MAX_ALARM_CLEAR_TIME)
        # values far beyond the cap (incl. those exceeding sys.maxsize) are also clamped
        self.assertEqual(validate_alarm_clear_time("test_mod", str(sys.maxsize)), MAX_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", str(sys.maxsize + 1)), MAX_ALARM_CLEAR_TIME)
        self.assertEqual(validate_alarm_clear_time("test_mod", str(sys.maxsize * 2)), MAX_ALARM_CLEAR_TIME)

    def test_edge_cases_spaces_accepted(self):
        """Test that spaces around the number are accepted"""
        # Python int() accepts spaces around number, this is valid behavior
        self.assertEqual(validate_alarm_clear_time("test_mod", "  30  "), 30)

    def test_invalid_hex_format(self):
        """Test with hex format string, should return default"""
        self.assertEqual(validate_alarm_clear_time("test_mod", "0x10"), DEFAULT_ALARM_CLEAR_TIME)


class TestValidateEnvFile(unittest.TestCase):
    """Test cases for env_file validation"""

    def test_valid_env_file(self):
        """Test with a valid env file in a trusted directory"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as tmp_file:
            tmp_file.write("TEST_VAR=test_value\n")
            tmp_path = tmp_file.name

        try:
            with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                   (os.path.dirname(tmp_path),)):
                result = validate_env_file("test_mod", tmp_path)
            self.assertEqual(result, os.path.realpath(tmp_path))
        finally:
            os.unlink(tmp_path)

    def test_untrusted_directory_rejected(self):
        """Test that an env file outside trusted directories is rejected"""
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as tmp_file:
            tmp_file.write("TEST_VAR=test_value\n")
            tmp_path = tmp_file.name

        try:
            with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                   ("/etc/sysconfig", "/etc/sysSentry")):
                result = validate_env_file("test_mod", tmp_path)
            self.assertEqual(result, "")
        finally:
            os.unlink(tmp_path)

    def test_path_traversal_escape_rejected(self):
        """A path with '..' that resolves outside a trusted dir is rejected.

        Lexically the input starts under the trusted dir, but after resolving
        '..' it lands in /tmp which is outside. Guards against naive prefix
        matching and validates the realpath-based boundary check.
        """
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as tmp_file:
            tmp_file.write("TEST_VAR=test_value\n")
            tmp_path = tmp_file.name

        try:
            tmp_real = os.path.realpath(tmp_path)
            traversal = os.path.join("/etc/sysconfig", "..", "..", tmp_real.lstrip("/"))
            with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                   ("/etc/sysconfig",)):
                result = validate_env_file("test_mod", traversal)
            self.assertEqual(result, "")
        finally:
            os.unlink(tmp_path)

    def test_sibling_prefix_directory_rejected(self):
        """A directory sharing a textual prefix with a trusted dir is rejected.

        /etc/sysconfig_evil starts with the string "/etc/sysconfig" but is not
        inside it. Validates that containment uses commonpath(), not a naive
        string startswith().
        """
        with tempfile.TemporaryDirectory(prefix="sysconfig_evil_") as evil_dir:
            evil_file = os.path.join(evil_dir, "file.env")
            with open(evil_file, "w") as f:
                f.write("TEST_VAR=test_value\n")
            with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                   ("/etc/sysconfig",)):
                result = validate_env_file("test_mod", evil_file)
            self.assertEqual(result, "")

    def test_symlink_escape_rejected(self):
        """A symlink inside a trusted dir pointing outside is rejected.

        realpath() resolves the symlink to its target outside the trusted dir,
        so the boundary check must reject it. This is the classic
        trust-boundary bypass via symlinks.
        """
        with tempfile.NamedTemporaryFile(mode='w', delete=False) as target_file:
            target_file.write("TEST_VAR=test_value\n")
            target_path = target_file.name

        with tempfile.TemporaryDirectory() as trusted_dir:
            link_path = os.path.join(trusted_dir, "link.env")
            os.symlink(target_path, link_path)
            try:
                with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                       (trusted_dir,)):
                    result = validate_env_file("test_mod", link_path)
                self.assertEqual(result, "")
            finally:
                os.unlink(target_path)

    def test_subdirectory_of_trusted_accepted(self):
        """A file in a subdirectory of a trusted dir is accepted.

        Locks in the 'inside, including nested subdirs' containment semantics
        as a positive boundary case.
        """
        with tempfile.TemporaryDirectory() as trusted_dir:
            nested_dir = os.path.join(trusted_dir, "nested", "deeper")
            os.makedirs(nested_dir)
            nested_file = os.path.join(nested_dir, "file.env")
            with open(nested_file, "w") as f:
                f.write("TEST_VAR=test_value\n")
            with mock.patch.object(utils, "TRUSTED_ENV_FILE_DIRS",
                                   (trusted_dir,)):
                result = validate_env_file("test_mod", nested_file)
            self.assertEqual(result, os.path.realpath(nested_file))

    def test_nonexistent_file(self):
        """Test with a non-existent file path"""
        result = validate_env_file("test_mod", "/nonexistent/path/to/file.env")
        self.assertEqual(result, "")

    def test_empty_path(self):
        """Test with empty path"""
        self.assertEqual(validate_env_file("test_mod", ""), "")
        self.assertEqual(validate_env_file("test_mod", None), "")

    def test_directory_instead_of_file(self):
        """Test when path points to a directory instead of file"""
        result = validate_env_file("test_mod", "/tmp")
        self.assertEqual(result, "")


class TestValidateConflict(unittest.TestCase):
    """Test cases for conflict validation"""

    def test_valid_values_lowercase(self):
        """Test with valid conflict values in lowercase"""
        self.assertEqual(validate_conflict("test_mod", "up"), "up")
        self.assertEqual(validate_conflict("test_mod", "down"), "down")
        self.assertEqual(validate_conflict("test_mod", "kill"), "kill")

    def test_values_with_whitespace(self):
        """Test that whitespace around values is trimmed"""
        self.assertEqual(validate_conflict("test_mod", " up "), "up")
        self.assertEqual(validate_conflict("test_mod", "  down  "), "down")
        self.assertEqual(validate_conflict("test_mod", "\tkill\t"), "kill")

    def test_invalid_values_uppercase(self):
        """Test with uppercase values, should return default"""
        self.assertEqual(validate_conflict("test_mod", "UP"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "DOWN"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "KILL"), DEFAULT_CONFLICT)

    def test_invalid_values_mixed_case(self):
        """Test with mixed case values, should return default"""
        self.assertEqual(validate_conflict("test_mod", "Up"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "Down"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "Kill"), DEFAULT_CONFLICT)

    def test_invalid_values(self):
        """Test with invalid conflict values, should return default"""
        self.assertEqual(validate_conflict("test_mod", "invalid"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "pause"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "stop"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", ""), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", None), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "  "), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "updown"), DEFAULT_CONFLICT)
        self.assertEqual(validate_conflict("test_mod", "up kill"), DEFAULT_CONFLICT)


class TestParseHeartbeatConf(unittest.TestCase):
    """Heartbeat interval parsing must distinguish disabled from too short."""

    @staticmethod
    def heartbeat_conf(value):
        mod_conf = configparser.ConfigParser()
        mod_conf.read_string("[common]\nheartbeat_interval = %s\n" % value)
        return mod_conf

    def test_invalid_values_disable_heartbeat(self):
        for value in ("0", "-5", "abc"):
            with self.subTest(value=value):
                self.assertEqual(parse_heartbeat_conf(self.heartbeat_conf(value)), -1)

    def test_positive_values_below_minimum_are_clamped(self):
        self.assertEqual(parse_heartbeat_conf(self.heartbeat_conf("30")), 60)

    def test_valid_values_are_preserved(self):
        self.assertEqual(parse_heartbeat_conf(self.heartbeat_conf("60")), 60)
        self.assertEqual(parse_heartbeat_conf(self.heartbeat_conf("120")), 120)


class TestDefaultValues(unittest.TestCase):
    """Test that default values are correctly used"""

    def test_default_alarm_clear_time(self):
        """Test that default alarm_clear_time value is 15"""
        self.assertEqual(DEFAULT_ALARM_CLEAR_TIME, 15)

    def test_default_conflict(self):
        """Test that default conflict value is 'up'"""
        self.assertEqual(DEFAULT_CONFLICT, "up")


if __name__ == '__main__':
    unittest.main()