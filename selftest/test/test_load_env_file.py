# coding: utf-8
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# sysSentry is licensed under the Mulan PSL v2.
# You can use this software according to the terms and conditions of the Mulan PSL v2.
# You may obtain a copy of Mulan PSL v2 at:
#     http://license.cos.cl.org.cn/MulanPSL2
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR
# PURPOSE.
# See the Mulan PSL v2 for more details.

"""
Unit tests for the env_file handling of sysSentry.

Covered branches (previously without unit-test coverage):
    - parse_mod_conf validates env_file when a mod is loaded and falls back
      to "" for an invalid file
    - load_env_file falls back to the default environ when the file was
      removed or replaced after the mod was loaded, and releases the
      descriptor exactly once
    - parsing: inherited environ, quotes, comments, malformed entries and
      blacklisted keys
"""

import configparser
import errno
import logging
import os

import pytest

import syssentry.utils as syssentry_utils
from syssentry.global_values import InspectTask
from syssentry.load_mods import parse_mod_conf


def make_task(env_file):
    """create an InspectTask with the given env_file and a stale environ_conf"""
    task = InspectTask("test_env", "ONESHOT", None, None, "/usr/bin/true", None)
    task.env_file = env_file
    task.environ_conf = {"STALE": "1"}
    return task


def write_env_file(tmp_path, content, name="test.env"):
    """write content to a regular file under tmp_path and return its path"""
    env_file = tmp_path / name
    env_file.write_text(content)
    return str(env_file)


def trust_dir(monkeypatch, path):
    """make path the only trusted env_file directory"""
    monkeypatch.setattr(syssentry_utils, "TRUSTED_ENV_FILE_DIRS", (str(path),))


def load_mod_with_env_file(env_file):
    """parse a minimal mod config whose env_file is the given path"""
    conf = configparser.ConfigParser()
    conf.read_string(
        "[common]\n"
        "enabled=yes\n"
        "task_start=/usr/bin/true\n"
        "task_stop=kill $pid\n"
        "type=oneshot\n"
        "env_file=%s\n" % env_file
    )
    return parse_mod_conf("test_env", conf)


def record_open(monkeypatch, target):
    """patch os.open to record the descriptors opened for target"""
    real_open = os.open
    opened = []

    def recording_open(path, *args, **kwargs):
        fd = real_open(path, *args, **kwargs)
        if path == target:
            opened.append(fd)
        return fd

    monkeypatch.setattr(os, "open", recording_open)
    return opened


def record_close(monkeypatch):
    """patch os.close to record the closed descriptors"""
    real_close = os.close
    closed = []

    def recording_close(fd):
        closed.append(fd)
        return real_close(fd)

    monkeypatch.setattr(os, "close", recording_close)
    return closed


def replace_env_file(path, kind):
    """replace the env_file with a fifo or a directory, as if swapped after the mod was loaded"""
    os.unlink(path)
    if kind == "fifo":
        os.mkfifo(path)
    else:
        os.mkdir(path)


class TestEnvFileConfigLoading:
    """Test cases for the env_file validation done when a mod is loaded"""

    def test_valid_env_file_keeps_resolved_path(self, tmp_path, monkeypatch):
        """the env_file of a loaded mod is the resolved path of the valid file"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        link = str(tmp_path / "link.env")
        os.symlink(env_file, link)
        trust_dir(monkeypatch, tmp_path)

        task = load_mod_with_env_file(link)

        assert task.env_file == os.path.realpath(env_file)
        assert task.env_file != link

    @pytest.mark.parametrize(
        "case, log",
        [
            ("missing", "does not exist"),
            ("directory", "is not a regular file"),
            ("untrusted", "is outside trusted directories"),
        ],
    )
    def test_invalid_env_file_falls_back_to_empty_string(self, tmp_path, monkeypatch, caplog, case, log):
        """an invalid env_file is replaced by "" and the mod is still loaded"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        if case == "missing":
            os.unlink(env_file)
        elif case == "directory":
            replace_env_file(env_file, "directory")
        if case != "untrusted":
            trust_dir(monkeypatch, tmp_path)
        caplog.set_level(logging.WARNING)

        task = load_mod_with_env_file(env_file)

        assert task is not None
        assert task.env_file == ""
        assert log in caplog.text


class TestLoadEnvFileValidation:
    """Test cases for the env_file checks of load_env_file"""

    def test_file_removed_after_mod_load_uses_default_environ(self, tmp_path, monkeypatch, caplog):
        """an env_file deleted after the mod was loaded is not loaded and nothing is closed"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        task = make_task(env_file)
        os.unlink(env_file)
        caplog.set_level(logging.WARNING)
        closed = record_close(monkeypatch)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ)
        assert closed == []
        assert "open env_file" in caplog.text

    def test_symlink_swapped_in_after_mod_load_is_not_followed(self, tmp_path, caplog):
        """a symlink put in place of the env_file after the mod was loaded is not followed"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        target = write_env_file(tmp_path, "SWAPPED=1\n", name="target.env")
        task = make_task(env_file)
        os.unlink(env_file)
        os.symlink(target, env_file)
        caplog.set_level(logging.WARNING)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ)
        assert "open env_file" in caplog.text

    def test_fstat_failure_closes_fd_once(self, tmp_path, monkeypatch, caplog):
        """a failed fstat falls back to the default environ and closes the fd once"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        task = make_task(env_file)
        caplog.set_level(logging.WARNING)
        opened = record_open(monkeypatch, env_file)
        closed = record_close(monkeypatch)

        def failed_fstat(fd):
            raise OSError(errno.EIO, os.strerror(errno.EIO))

        monkeypatch.setattr(os, "fstat", failed_fstat)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ)
        assert closed == opened
        assert "stat env_file" in caplog.text

    @pytest.mark.parametrize("kind", ["fifo", "directory"])
    def test_non_regular_file_closes_fd_once(self, tmp_path, monkeypatch, caplog, kind):
        """an env_file replaced by a fifo or a directory after the mod was loaded is rejected"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        task = make_task(env_file)
        replace_env_file(env_file, kind)
        caplog.set_level(logging.WARNING)
        opened = record_open(monkeypatch, env_file)
        closed = record_close(monkeypatch)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ)
        assert closed == opened
        assert "is not a regular file" in caplog.text

    def test_close_failure_is_not_retried(self, tmp_path, monkeypatch, caplog):
        """a failing close in the not-a-regular-file branch is not retried.

        Only the number of close calls is asserted here: whether the error of
        the first close escapes load_env_file is not part of this test.
        """
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        task = make_task(env_file)
        replace_env_file(env_file, "fifo")
        caplog.set_level(logging.WARNING)
        opened = record_open(monkeypatch, env_file)
        real_close = os.close
        closed = []

        def failing_close(fd):
            closed.append(fd)
            real_close(fd)
            if len(closed) == 1:
                raise OSError(errno.EINTR, os.strerror(errno.EINTR))

        monkeypatch.setattr(os, "close", failing_close)

        try:
            task.load_env_file()
        except OSError:
            pass

        assert closed == opened
        assert "stat env_file" not in caplog.text

    def test_fd_released_after_load(self, tmp_path, monkeypatch):
        """the descriptor opened for a valid env_file is closed after parsing"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\n")
        task = make_task(env_file)
        real_fdopen = os.fdopen
        wrapped = []

        def recording_fdopen(fd, *args, **kwargs):
            file = real_fdopen(fd, *args, **kwargs)
            wrapped.append((fd, file))
            return file

        monkeypatch.setattr(os, "fdopen", recording_fdopen)

        task.load_env_file()

        assert task.environ_conf["FROM_FILE"] == "1"
        assert len(wrapped) == 1
        fd, file = wrapped[0]
        assert file.closed
        with pytest.raises(OSError):
            os.fstat(fd)


class TestLoadEnvFileParsing:
    """Test cases for the env_file parsing of load_env_file"""

    def test_file_overlays_inherited_environ(self, tmp_path, monkeypatch):
        """parsing starts from a copy of os.environ and the file entries override it"""
        env_file = write_env_file(tmp_path, "FROM_FILE=1\nOVERRIDDEN=file\n")
        monkeypatch.setenv("INHERITED", "parent")
        monkeypatch.setenv("OVERRIDDEN", "parent")
        task = make_task(env_file)

        task.load_env_file()

        assert task.environ_conf["INHERITED"] == "parent"
        assert task.environ_conf["OVERRIDDEN"] == "file"
        assert task.environ_conf["FROM_FILE"] == "1"
        assert "STALE" not in task.environ_conf
        assert task.env_file == env_file

    def test_empty_file_keeps_default_environ(self, tmp_path):
        """an empty env_file leaves the default environ untouched"""
        env_file = write_env_file(tmp_path, "")
        task = make_task(env_file)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ)

    def test_quotes_stripped_and_value_keeps_equals(self, tmp_path):
        """double quotes around the value are stripped and '=' inside the value is kept"""
        env_file = write_env_file(tmp_path, 'QUOTED="quoted value"\nWITH_EQUALS=a=b\n')
        task = make_task(env_file)

        task.load_env_file()

        assert task.environ_conf["QUOTED"] == "quoted value"
        assert task.environ_conf["WITH_EQUALS"] == "a=b"

    def test_comments_blank_and_invalid_lines_skipped(self, tmp_path, caplog):
        """comment, blank and '='-less lines are ignored without any warning"""
        env_file = write_env_file(
            tmp_path,
            "# COMMENTED=1\n"
            "\n"
            "   \n"
            "NO_EQUALS_SIGN\n"
            "GOOD=1\n",
        )
        task = make_task(env_file)
        caplog.set_level(logging.WARNING)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ, GOOD="1")
        assert caplog.text == ""

    @pytest.mark.parametrize(
        "line",
        [
            "=value",
            "EMPTY_VALUE=",
            'EMPTY_QUOTES=""',
            "1LEADING_DIGIT=value",
            "WITH-DASH=value",
            "WITH SPACE=value",
        ],
    )
    def test_malformed_entry_skipped_with_warning(self, tmp_path, caplog, line):
        """entries with an empty key, an empty value or an invalid key name are skipped"""
        env_file = write_env_file(tmp_path, "%s\nGOOD=1\n" % line)
        task = make_task(env_file)
        caplog.set_level(logging.WARNING)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ, GOOD="1")
        assert "format is error" in caplog.text
        assert "is unsafe" not in caplog.text

    @pytest.mark.parametrize(
        "key",
        ["LD_PRELOAD", "PATH", "ld_preload", "Bash_Env"],
    )
    def test_dangerous_key_ignored_with_warning(self, tmp_path, caplog, key):
        """blacklisted keys are ignored regardless of letter case"""
        env_file = write_env_file(tmp_path, "%s=/tmp/evil\nGOOD=1\n" % key)
        task = make_task(env_file)
        caplog.set_level(logging.WARNING)

        task.load_env_file()

        assert task.environ_conf == dict(os.environ, GOOD="1")
        assert "env %s is unsafe" % key in caplog.text
        assert "format is error" not in caplog.text
