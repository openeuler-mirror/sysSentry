# coding: utf-8
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# sysSentry is licensed under the Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.coscl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FITNESS FOR A
# PARTICULAR PURPOSE.
# See the Mulan PSL v2 for more details.

"""Regression tests for inspect.conf Interval validation."""

import pytest

from syssentry.sentry_config import DEFAULT_INSPECT_DELAY, SentryConfig


@pytest.fixture(autouse=True)
def restore_inspect_delay():
    old_value = SentryConfig.inspect_delay
    yield
    SentryConfig.inspect_delay = old_value


@pytest.mark.parametrize("value", ["0", "-1", "-100"])
def test_init_param_rejects_non_positive_interval(tmp_path, value):
    conf_path = tmp_path / "inspect.conf"
    conf_path.write_text(f"[inspect]\nInterval={value}\n", encoding="utf-8")

    assert SentryConfig.init_param(str(conf_path)) is False
    assert SentryConfig.inspect_delay == DEFAULT_INSPECT_DELAY


def test_init_param_accepts_positive_interval(tmp_path):
    conf_path = tmp_path / "inspect.conf"
    conf_path.write_text("[inspect]\nInterval=7\n", encoding="utf-8")

    assert SentryConfig.init_param(str(conf_path)) is True
    assert SentryConfig.inspect_delay == 7


def test_init_param_missing_file_keeps_default(tmp_path):
    missing = tmp_path / "missing.conf"

    assert SentryConfig.init_param(str(missing)) is False
    assert SentryConfig.inspect_delay == DEFAULT_INSPECT_DELAY


@pytest.mark.parametrize("value", ["", "abc", "1.5"])
def test_init_param_non_integer_keeps_default(tmp_path, value):
    conf_path = tmp_path / "inspect.conf"
    conf_path.write_text(f"[inspect]\nInterval={value}\n", encoding="utf-8")

    assert SentryConfig.init_param(str(conf_path)) is False
    assert SentryConfig.inspect_delay == DEFAULT_INSPECT_DELAY
