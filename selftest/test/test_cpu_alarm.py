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
Unit tests for the basic functions of sentryPlugins.cpu_sentry.cpu_alarm.

Covered functions (previously without unit-test coverage):
    - is_valid_enum_value
    - check_input_param
    - parser_cpu_alarm_info
    - get_core_id
    - check_fixed_param
"""

import pytest

from sentryPlugins.cpu_sentry.cpu_alarm import (
    Type,
    Module,
    TransTo,
    EventType,
    is_valid_enum_value,
    check_input_param,
    parser_cpu_alarm_info,
    get_core_id,
    check_fixed_param,
)


class TestIsValidEnumValue:
    """Test cases for is_valid_enum_value"""

    @pytest.mark.parametrize(
        "enum_cls, value",
        [
            (Type, 0x00),
            (Type, 0x01),
            (Module, 0x00),
            (TransTo, 0x01),
            (EventType, 0x00),
            (EventType, 0x01),
        ],
    )
    def test_valid_enum_value(self, enum_cls, value):
        assert is_valid_enum_value(enum_cls, value) is True

    @pytest.mark.parametrize(
        "enum_cls, value",
        [
            (Type, 0x02),
            (Type, 99),
            (Module, 0x01),
            (Module, 1),
            (TransTo, 0x00),
            (TransTo, 0x02),
            (EventType, 0x02),
            (EventType, 99),
        ],
    )
    def test_invalid_enum_value(self, enum_cls, value):
        assert is_valid_enum_value(enum_cls, value) is False


class TestCheckInputParam:
    """Test cases for check_input_param"""

    @pytest.mark.parametrize(
        "params",
        [
            [0, 0, 0, 0],
            [1, 1, 255, 1024],
            [0, 0, 128, 512],
            [1, 1, 1, 1],
        ],
    )
    def test_valid_params_no_raise(self, params):
        check_input_param(params)

    @pytest.mark.parametrize(
        "params",
        [
            [0, 2, 0, 0],     # invalid event_type
            [0, 99, 0, 0],    # invalid event_type
            [0, 0, 256, 0],   # socket_id > MAX_SOCKET_ID
            [0, 0, -1, 0],    # socket_id < 0
            [0, 0, 0, 1025],  # core_id > MAX_CORE_ID
            [0, 0, 0, -1],    # core_id < 0
        ],
    )
    def test_invalid_params_raise(self, params):
        with pytest.raises(ValueError):
            check_input_param(params)


class TestParserCpuAlarmInfo:
    """Test cases for parser_cpu_alarm_info"""

    def test_valid_message(self):
        assert parser_cpu_alarm_info("0 0 0 0") == [0, 0, 0, 0]

    def test_valid_message_with_values(self):
        # [command, event_type, socket_id, core_id]
        assert parser_cpu_alarm_info("1 1 5 10") == [1, 1, 5, 10]

    @pytest.mark.parametrize("data", ["", "   "])
    def test_empty_data_raises(self, data):
        with pytest.raises(ValueError):
            parser_cpu_alarm_info(data)

    @pytest.mark.parametrize(
        "data",
        [
            "0 0 0",          # too few params
            "0 0 0 0 0",      # too many params
        ],
    )
    def test_wrong_param_count_raises(self, data):
        with pytest.raises(ValueError):
            parser_cpu_alarm_info(data)

    @pytest.mark.parametrize("data", ["0 0 0 a", "x 0 0 0", "0 0 0 1.5", "0 0 0 0x1"])
    def test_non_integer_raises(self, data):
        with pytest.raises(ValueError):
            parser_cpu_alarm_info(data)

    def test_out_of_range_values_raise(self):
        # valid integers but out of the allowed ranges -> check_input_param raises
        with pytest.raises(ValueError):
            parser_cpu_alarm_info("0 9 0 0")     # bad event_type
        with pytest.raises(ValueError):
            parser_cpu_alarm_info("0 0 0 2000")  # bad core_id


class TestGetCoreId:
    """Test cases for get_core_id"""

    @staticmethod
    def test_within_first_group():
        siblings = [(0, 7), (8, 15), (16, 23)]
        assert get_core_id(5, siblings) == 5

    @staticmethod
    def test_within_second_group_offsets_from_begin():
        siblings = [(0, 7), (8, 15), (16, 23)]
        assert get_core_id(10, siblings) == 2
        assert get_core_id(8, siblings) == 0
        assert get_core_id(15, siblings) == 7

    @staticmethod
    def test_boundary_values():
        siblings = [(0, 7)]
        assert get_core_id(0, siblings) == 0
        assert get_core_id(7, siblings) == 7

    @staticmethod
    def test_out_of_range_returns_minus_one():
        siblings = [(0, 7), (8, 15)]
        assert get_core_id(20, siblings) == -1
        assert get_core_id(16, siblings) == -1

    @staticmethod
    def test_empty_siblings_returns_minus_one():
        assert get_core_id(5, []) == -1


class TestCheckFixedParam:
    """Test cases for check_fixed_param"""

    def test_string_match(self):
        assert check_fixed_param(b"REP", "REP") == "REP"

    def test_string_mismatch_raises(self):
        with pytest.raises(ValueError):
            check_fixed_param(b"REX", "REP")

    @pytest.mark.parametrize("raw, expect", [(b"3", (0, 5)), (b"0", (0, 5)), (b"5", (0, 5))])
    def test_range_match(self, raw, expect):
        assert check_fixed_param(raw, expect) == int(raw)

    def test_range_out_of_bounds_raises(self):
        with pytest.raises(ValueError):
            check_fixed_param(b"9", (0, 5))
        with pytest.raises(ValueError):
            check_fixed_param(b"-1", (0, 5))

    def test_enum_match(self):
        assert check_fixed_param(b"0", Type) == 0
        assert check_fixed_param(b"1", Type) == 1

    def test_enum_mismatch_raises(self):
        with pytest.raises(ValueError):
            check_fixed_param(b"5", Type)

    def test_int_match(self):
        assert check_fixed_param(b"5", 5) == 5

    def test_int_mismatch_raises(self):
        with pytest.raises(ValueError):
            check_fixed_param(b"5", 7)

    def test_empty_data_raises(self):
        with pytest.raises(ValueError):
            check_fixed_param(b"", "REP")

    def test_unsupported_type_raises(self):
        with pytest.raises(NotImplementedError):
            check_fixed_param(b"5", 3.14)
