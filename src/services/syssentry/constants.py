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
some common constants
"""

# alarm id info
MAX_NUM_OF_ALARM_ID = 128
MIN_ALARM_ID = 1001
MAX_ALARM_ID = (MIN_ALARM_ID + MAX_NUM_OF_ALARM_ID - 1)

# alarm_clear_time config value
DEFAULT_ALARM_CLEAR_TIME = 15
MAX_ALARM_CLEAR_TIME = 2 ** 31 - 1

# conflict config values
CONFLICT_VALUES_SET = ("up", "down", "kill")

# valid config dir
TRUSTED_ENV_FILE_DIRS = ("/etc/sysconfig", "/etc/sysSentry")

# Unsafe environment variable information
ENV_BLACKLIST_PATTERNS = [
    r"^LD_",                 # LD_PRELOAD, LD_LIBRARY_PATH 等（可劫持动态链接）
    r"^MALLOC_",             # 一系列控制堆内存分配行为的变量，可能被用于触发非预期状态或拒绝服务
    r"^BASH_ENV$",           # Bash 自动执行脚本
    r"^ENV$",                # POSIX sh 自动执行脚本
    r"^IFS$",                # Shell 内部字段分隔符（可能破坏命令解析）
    r"^PATH$",               # 危险！可让子进程执行恶意程序
    r"^PYTHONPATH$",         # 可让Python导入恶意模块
    r"^PYTHONHOME$",         # 可改变Python标准库/模块搜索路径
    r"^PYTHONSTARTUP$",      # 交互式Python启动时自动执行脚本
    r"^PYTHONINSPECT$",      # 使Python进程在结束后进入交互模式
    r"^PYTHONWARNINGS$",     # 可改变Python警告处理及导入行为
    r"^PYTHONBREAKPOINT$",   # 可指定Python breakpoint() 调用的目标
    r"^PYTHONUSERBASE$",     # 可改变Python用户级模块路径
    r"^GCONV_PATH$",         # 可劫持glibc字符集转换模块
    r"^GLIBC_TUNABLES$",     # 可改变glibc动态链接/运行时行为
    r"^LOCPATH$",            # 可劫持locale数据加载路径
    r"^BASH_FUNC_",          # Bash导出函数变量（BASH_FUNC_name%%）
    r"^SHELLOPTS$",          # 可改变Shell运行时选项
    r"^BASHOPTS$",           # 可改变Bash运行时选项
    r"^NODE_PATH$",          # Node.js 模块路径劫持
    r"^NODE_OPTIONS$",       # Node.js 运行时选项（可加载任意模块/代码）
    r"^PERL5LIB$",           # Perl 库路径劫持
    r"^PERL5OPT$",           # Perl解释器的启动选项环境变量
    r"^TMPDIR$",             # 某些场景下可能导致文件覆盖
    r"^HOME$",               # 可能改变配置文件读取路径
    r"^HISTFILE$",           # 可能覆盖历史记录
    r"^JAVA_TOOL_OPTIONS$",  # 此变量可以传入JVM启动参数，在程序运行前执行任意代码
    r"^_JAVA_OPTIONS$",      # 与 JAVA_TOOL_OPTIONS 等价的JVM启动参数注入
    r"^LUA_INIT$",           # Lua解释器会在运行主脚本前执行此变量中的代码或指定的文件
    r"^RUBYOPT$",            # Ruby解释器预设命令行参数，如果被攻击者控制，就可能被用来注入恶意代码
    r"^R_PROFILE_USER$",     # 该变量指向的文件‌不校验所有权或签名‌，若被恶意篡改，任意R代码会静默执行，可能导致命令注入
    r"^PROMPT_COMMAND$",     # Bash 交互提示符前执行的命令
    r"^PS4$",                # Shell 跟踪提示符，可触发命令替换
    r"^LESSOPEN$",           # less 输入过滤器，可执行任意命令
    r"^LESSCLOSE$",          # less 退出过滤器，可执行任意命令
]