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
Unit tests for the basic config-parsing functions of syssentry.load_mods.

Covered functions (previously without unit-test coverage):
    - chk_enabled_conf
    - chk_type_conf
    - parse_heartbeat_conf
    - parse_period_delay
    - mod_name_verify
"""

import configparser

import pytest

from syssentry import load_mods
from syssentry.sentry_config import SentryConfig


def make_conf(items):
    """build a ConfigParser with a single 'common' section from a dict"""
    cp = configparser.ConfigParser()
    cp["common"] = dict(items)
    return cp


class TestChkEnabledConf:
    """Test cases for chk_enabled_conf"""

    @pytest.mark.parametrize("value", ["yes", "no"])
    def test_valid_enabled_flag(self, value):
        assert load_mods.chk_enabled_conf(make_conf({"enabled": value})) is True

    @pytest.mark.parametrize(
        "value", ["YES", "No", "true", "1", "0", "maybe", "", " yes "]
    )
    def test_invalid_enabled_flag(self, value):
        assert load_mods.chk_enabled_conf(make_conf({"enabled": value})) is False

    def test_enabled_missing(self):
        assert load_mods.chk_enabled_conf(make_conf({"type": "oneshot"})) is False


class TestChkTypeConf:
    """Test cases for chk_type_conf"""

    @pytest.mark.parametrize("task_type", ["oneshot", "period"])
    def test_valid_type_with_start_stop(self, task_type):
        conf = make_conf(
            {"type": task_type, "task_start": "cmd_start", "task_stop": "cmd_stop"}
        )
        assert load_mods.chk_type_conf(conf) is True

    @pytest.mark.parametrize("task_type", ["ONESHOT", "Period", "bad", "", "cycle"])
    def test_invalid_type(self, task_type):
        conf = make_conf(
            {"type": task_type, "task_start": "cmd_start", "task_stop": "cmd_stop"}
        )
        assert load_mods.chk_type_conf(conf) is False

    @pytest.mark.parametrize(
        "items, label",
        [
            ({"task_start": "cmd_start", "task_stop": "cmd_stop"}, "type missing"),
            ({"type": "oneshot", "task_stop": "cmd_stop"}, "task_start missing"),
            ({"type": "oneshot", "task_start": "cmd_start"}, "task_stop missing"),
        ],
    )
    def test_missing_required_key(self, items, label):
        assert load_mods.chk_type_conf(make_conf(items)) is False


class TestParseHeartbeatConf:
    """Test cases for parse_heartbeat_conf"""

    @pytest.mark.parametrize("value, expected", [("60", 60), ("120", 120), ("3600", 3600)])
    def test_valid_heartbeat_interval(self, value, expected):
        assert load_mods.parse_heartbeat_conf(make_conf({"heartbeat_interval": value})) == expected

    @pytest.mark.parametrize("value", ["1", "30", "59"])
    def test_positive_below_60_clamped_to_60(self, value):
        assert load_mods.parse_heartbeat_conf(make_conf({"heartbeat_interval": value})) == 60

    @pytest.mark.parametrize("value", ["abc", "12.5", "", "0x10", "-1", "-100", "0"])
    def test_invalid_value_falls_back(self, value):
        # invalid / non-positive inputs are normalised to -1
        assert load_mods.parse_heartbeat_conf(make_conf({"heartbeat_interval": value})) == -1


class TestParsePeriodDelay:
    """Test cases for parse_period_delay"""

    @pytest.mark.parametrize("value, expected", [("1", 1), ("60", 60), ("300", 300)])
    def test_valid_interval(self, value, expected):
        assert load_mods.parse_period_delay(make_conf({"interval": value})) == expected

    def test_interval_missing_uses_global_default(self, monkeypatch):
        monkeypatch.setattr(SentryConfig, "inspect_delay", 42)
        assert load_mods.parse_period_delay(make_conf({"enabled": "yes"})) == 42

    @pytest.mark.parametrize("value", ["abc", "12.5", "", "0x10", "0", "-1", "-100"])
    def test_invalid_interval_uses_global_default(self, monkeypatch, value):
        monkeypatch.setattr(SentryConfig, "inspect_delay", 42)
        assert load_mods.parse_period_delay(make_conf({"interval": value})) == 42


class TestModNameVerify:
    """Test cases for mod_name_verify"""

    @staticmethod
    def test_valid_mod_name(tmp_path, monkeypatch):
        (tmp_path / "good_mod.mod").write_text("")
        monkeypatch.setattr(load_mods, "TASKS_STORAGE_PATH", str(tmp_path))
        assert load_mods.mod_name_verify("good_mod") is True

    @staticmethod
    def test_nonexistent_mod(tmp_path, monkeypatch):
        monkeypatch.setattr(load_mods, "TASKS_STORAGE_PATH", str(tmp_path))
        assert load_mods.mod_name_verify("nonexistent") is False

    @staticmethod
    @pytest.mark.parametrize("name", ["bad-mod", "bad mod", "bad/mod", "bad.mod", "bad$mod"])
    def test_invalid_name_characters(tmp_path, monkeypatch, name):
        monkeypatch.setattr(load_mods, "TASKS_STORAGE_PATH", str(tmp_path))
        assert load_mods.mod_name_verify(name) is False

    @staticmethod
    @pytest.mark.parametrize("name", ["", "../x", "../../etc/passwd", ".", ".."])
    def test_path_traversal_or_empty_rejected(tmp_path, monkeypatch, name):
        monkeypatch.setattr(load_mods, "TASKS_STORAGE_PATH", str(tmp_path))
        assert load_mods.mod_name_verify(name) is False

    @staticmethod
    def test_wrong_extension_not_verified(tmp_path, monkeypatch):
        (tmp_path / "good_mod.txt").write_text("")
        monkeypatch.setattr(load_mods, "TASKS_STORAGE_PATH", str(tmp_path))
        assert load_mods.mod_name_verify("good_mod") is False
