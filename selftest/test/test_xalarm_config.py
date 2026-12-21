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
Unit tests for the basic functions of xalarm.xalarm_config.

Covered functions (previously without unit-test coverage):
    - _is_id
    - _is_id_range
    - _parse_id_mask
    - parse_id_mask
"""

import configparser

import pytest

from xalarm.xalarm_config import (
    _is_id,
    _is_id_range,
    _parse_id_mask,
    parse_id_mask,
    MIN_ID_NUMBER,
    MAX_ID_NUMBER,
    MAX_ID_MASK_CAPACITY,
)


class TestIsId:
    """Test cases for _is_id"""

    @pytest.mark.parametrize("value", ["1001", "1128", "100", "0", "99999"])
    def test_pure_digit_string(self, value):
        assert _is_id(value) is True

    @pytest.mark.parametrize(
        "value",
        ["1001a", "abc", "", "1001-1100", "-5", "0x10", " 1001", "1001 ", "12.5"],
    )
    def test_non_pure_digit_string(self, value):
        assert _is_id(value) is False


class TestIsIdRange:
    """Test cases for _is_id_range"""

    @pytest.mark.parametrize("value", ["1001-1100", "1-2", "0-99999", "1001-1001"])
    def test_valid_range(self, value):
        assert _is_id_range(value) is True

    @pytest.mark.parametrize(
        "value",
        ["1001", "1001-1100-1", "abc-def", "", "-", "-5", "1001-", "-1100", "1.2-3"],
    )
    def test_invalid_range(self, value):
        assert _is_id_range(value) is False


class TestParseIdMask:
    """Test cases for _parse_id_mask"""

    @staticmethod
    def test_single_id():
        mask = _parse_id_mask("1001")
        assert len(mask) == MAX_ID_MASK_CAPACITY
        assert sum(mask) == 1
        assert mask[1001 - MIN_ID_NUMBER] is True

    @staticmethod
    def test_comma_separated_ids():
        mask = _parse_id_mask("1001,1002,1003")
        assert sum(mask) == 3
        for i, idx in enumerate(range(0, 3)):
            assert mask[idx] is True

    @staticmethod
    def test_range():
        mask = _parse_id_mask("1001-1003")
        assert sum(mask) == 3
        assert mask[0] is True and mask[1] is True and mask[2] is True

    @staticmethod
    def test_mixed_ids_and_ranges():
        mask = _parse_id_mask("1001-1003,1005")
        assert sum(mask) == 4
        assert mask[0] and mask[1] and mask[2] and mask[4]

    @staticmethod
    def test_full_range_covers_all():
        mask = _parse_id_mask("1001-1128")
        assert sum(mask) == MAX_ID_MASK_CAPACITY

    @staticmethod
    def test_id_below_min_is_ignored():
        mask = _parse_id_mask("900")
        assert sum(mask) == 0

    @staticmethod
    def test_id_above_max_is_ignored():
        mask = _parse_id_mask("1500")
        assert sum(mask) == 0

    @staticmethod
    def test_reversed_range_is_ignored():
        mask = _parse_id_mask("1100-1001")
        assert sum(mask) == 0

    @staticmethod
    def test_invalid_item_is_ignored_but_valid_ones_kept():
        mask = _parse_id_mask("abc,1001")
        assert sum(mask) == 1
        assert mask[0] is True

    @staticmethod
    def test_empty_string_yields_all_false():
        mask = _parse_id_mask("")
        assert len(mask) == MAX_ID_MASK_CAPACITY
        assert sum(mask) == 0

    @staticmethod
    def test_whitespace_is_trimmed():
        mask = _parse_id_mask(" 1001 , 1002 ")
        assert sum(mask) == 2

    @staticmethod
    def test_range_clamped_to_min_and_max():
        # range starts below MIN and ends above MAX -> clamped to full range
        mask = _parse_id_mask("1-99999")
        assert sum(mask) == MAX_ID_MASK_CAPACITY

    @staticmethod
    def test_mask_initialized_to_false():
        mask = _parse_id_mask("1001")
        # all entries except the one set must remain False
        assert all(v is False for i, v in enumerate(mask) if i != 0)


class TestParseIdMaskConfig:
    """Test cases for parse_id_mask (ConfigParser entry point)"""

    @staticmethod
    def test_with_id_mask():
        cp = configparser.ConfigParser()
        cp["filter"] = {"id_mask": "1001,1003"}
        mask = parse_id_mask(cp)
        assert mask is not None
        assert sum(mask) == 2

    @staticmethod
    def test_no_filter_section_returns_none():
        cp = configparser.ConfigParser()
        cp["other"] = {"key": "value"}
        assert parse_id_mask(cp) is None

    @staticmethod
    def test_filter_section_without_id_mask_returns_none():
        cp = configparser.ConfigParser()
        cp["filter"] = {"other": "value"}
        assert parse_id_mask(cp) is None
