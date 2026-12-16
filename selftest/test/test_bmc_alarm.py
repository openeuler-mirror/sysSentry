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
Unit tests for the basic functions of syssentry.bmc_alarm.

Covered functions (previously without unit-test coverage):
    - find_value_is_in_enum
    - convert_hex_char_to_int
    - reverse_byte
    - parse_hbmc_report
"""

import pytest

from syssentry.bmc_alarm import (
    HBMCRepairType,
    HBMCRepairResultType,
    HBMCIsolationType,
    ReportType,
    find_value_is_in_enum,
    convert_hex_char_to_int,
    reverse_byte,
    parse_hbmc_report,
)


class TestFindValueIsInEnum:
    """Test cases for find_value_is_in_enum"""

    @pytest.mark.parametrize(
        "value, enum_cls",
        [
            (0x00, ReportType),
            (7, HBMCRepairType),
            (8, HBMCRepairType),
            (9, HBMCRepairType),
            (10, HBMCRepairType),
            (0, HBMCRepairResultType),
            (129, HBMCRepairResultType),
            (160, HBMCRepairResultType),
            (1, HBMCIsolationType),
            (6, HBMCIsolationType),
        ],
    )
    def test_value_in_enum(self, value, enum_cls):
        assert find_value_is_in_enum(value, enum_cls) is True

    @pytest.mark.parametrize(
        "value, enum_cls",
        [
            (1, ReportType),
            (6, HBMCRepairType),
            (11, HBMCRepairType),
            (5, HBMCIsolationType),
            (2, HBMCIsolationType),
            (1, HBMCRepairResultType),
            (200, HBMCRepairResultType),
        ],
    )
    def test_value_not_in_enum(self, value, enum_cls):
        assert find_value_is_in_enum(value, enum_cls) is False


class TestConvertHexCharToInt:
    """Test cases for convert_hex_char_to_int"""

    @pytest.mark.parametrize(
        "data, bit, expected",
        [
            ("0a07", 0, 10),
            ("0a07", 1, 7),
            ("ff", 0, 255),
            ("FF", 0, 255),
            ("00", 0, 0),
            ("deadbeef", 0, 0xDE),
            ("deadbeef", 1, 0xAD),
            ("deadbeef", 2, 0xBE),
            ("deadbeef", 3, 0xEF),
        ],
    )
    def test_valid_hex(self, data, bit, expected):
        assert convert_hex_char_to_int(data, bit) == expected

    @pytest.mark.parametrize(
        "data, bit",
        [
            ("zz", 0),
            ("gg", 0),
            ("0a", 1),  # short data: char slice becomes "" -> int("") raises
            ("a", 1),   # short data
        ],
    )
    def test_invalid_or_short_raises_value_error(self, data, bit):
        with pytest.raises(ValueError):
            convert_hex_char_to_int(data, bit)


class TestReverseByte:
    """Test cases for reverse_byte"""

    @pytest.mark.parametrize(
        "data, expected",
        [
            (["a", "b", "c", "d"], ("d", "c", "b", "a")),
            ([1, 2, 3, 4], (4, 3, 2, 1)),
            (("w", "x", "y", "z"), ("z", "y", "x", "w")),
            ([0, 1, 2, 3], (3, 2, 1, 0)),
        ],
    )
    def test_reverse(self, data, expected):
        assert reverse_byte(data) == expected


class TestParseHbmcReport:
    """Test cases for parse_hbmc_report"""

    @staticmethod
    def _make_data(repair_type_raw="00", repair_result="00", isolation="01",
                   tail="00" * 25):
        # bit0: report_type(00), bit1: repair_type raw(+7 offset),
        # bit2: repair_result, bit3: isolation_type, then remaining other info
        return "00" + repair_type_raw + repair_result + isolation + tail

    def test_success_path(self, monkeypatch):
        """A well-formed message with a successful ipmitool response."""
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: "db 07 00 Completed",
        )
        # should not raise
        parse_hbmc_report(self._make_data())

    @pytest.mark.parametrize("repair_type_raw", ["04", "05", "ff", "10"])
    def test_invalid_repair_type_raises(self, monkeypatch, repair_type_raw):
        """repair_type (+7) must be one of the HBMCRepairType values."""
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: "db 07 00",
        )
        with pytest.raises(ValueError):
            parse_hbmc_report(self._make_data(repair_type_raw=repair_type_raw))

    def test_invalid_repair_result_raises(self, monkeypatch):
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: "db 07 00",
        )
        # 0x05 is not a valid HBMCRepairResultType value
        with pytest.raises(ValueError):
            parse_hbmc_report(self._make_data(repair_result="05"))

    @pytest.mark.parametrize("isolation", ["00", "02", "05", "07"])
    def test_invalid_isolation_type_raises(self, monkeypatch, isolation):
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: "db 07 00",
        )
        with pytest.raises(ValueError):
            parse_hbmc_report(self._make_data(isolation=isolation))

    def test_execute_command_failure_raises(self, monkeypatch):
        """When execute_command returns None, parse_hbmc_report raises ValueError."""
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: None,
        )
        with pytest.raises(ValueError):
            parse_hbmc_report(self._make_data())

    def test_unexpected_response_code_raises(self, monkeypatch):
        """When the ipmitool response lacks the success code, raise ValueError."""
        monkeypatch.setattr(
            "syssentry.bmc_alarm.execute_command",
            lambda cmd, timeout=None: "xx 01 02 error",
        )
        with pytest.raises(ValueError):
            parse_hbmc_report(self._make_data())
