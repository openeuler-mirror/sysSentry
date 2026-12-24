/* 
 * inspect-generic: cpu_inspect inspector for debug only
 * 
 * Copyright (c) Huawei Technologies Co., Ltd. 2023-2025, All rightes reserved.
 *
 * Author: Yu Liao
 *
 */

#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/delay.h>
#include <linux/cpuinspect.h>
#include <linux/random.h>

static unsigned int g_probability = 5;
static unsigned int g_delayTime = 3;
static unsigned int g_maxProbability = 1000000;

int testcase1(void)
{
    mdelay(g_delayTime);
    return 0;
}

int testcase2(void)
{
    mdelay(g_delayTime);
    return 0;
}

int testcase3(void)
{
    mdelay(g_delayTime);
    if (g_probability > g_maxProbability)
        g_probability = g_maxProbability;
    
    return (get_random_u64() % (g_maxProbability / g_probability)) ? 0 : 1;
}

int (*testcases[])(void) = {
    testcase1,
    testcase2,
    testcase3
};

static const unsigned int case_num = ARRAY_SIZE(testcases);

static int nonconf_start_inspect_group(unsigned int group)
{
    if (testcases[group]())
        return group;
    
    return 0;
}

static struct cpu_inspector nonconf_inspector = {
    .name = "test",
    .start_inspect = nonconf_start_inspect_group,
    .owner = THIS_MODULE,
};

/**
 * init_ladder - initializes the governor
 */
static __init int init_nonconf(void)
{
    nonconf_inspector.group_num = case_num;
    return cpuinspect_register_inspector(&nonconf_inspector);
}

static __exit void exit_nonconf(void)
{
    cpuinspect_unregister_inspector(&nonconf_inspector);
}

MODULE_LICENSE("GPL");
module_param(g_probability, uint, 0644);
module_init(init_nonconf);
module_exit(exit_nonconf);

