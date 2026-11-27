"""统一社会信用代码（GB 32100-2015）校验位计算与校验。

算法：前 17 位字符按字符集取值，乘权 1,3,9,27,19,26,16,17,20,29,25,13,8,24,10,30,28
求和；校验码 = 31 - (和 mod 31)，31 时取 0，再映射回字符集。
字符集（不含 I、O、S、V、Z）：0123456789ABCDEFGHJKLMNPQRTUWXY

已知真值锚点：91350100M000100Y43（GB 32100 标准示例码）须校验通过，
末位改 3 -> 4 须校验失败；见 tests/test_factories.py。
"""

from __future__ import annotations

import random

CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
WEIGHTS = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
# 第 9-17 位主体标识码可用字符（不含 0/1 易混淆位，取字符集子集）。
BODY_CHARS = "23456789ABCDEFGHJKLMNPQRTUWXY"
# 登记管理机关行政区划码样例（虚构测试用，仅取 6 位数字格式）。
AREA_CODES = ["110105", "310115", "440305", "330106", "320508", "510107"]


def compute_check_digit(body17: str) -> str:
    """算出 17 位本体的校验位字符。"""
    if len(body17) != 17:
        raise ValueError("body must be 17 chars, got %d" % len(body17))
    total = 0
    for ch, w in zip(body17, WEIGHTS):
        total += CHARSET.index(ch) * w
    c = 31 - (total % 31)
    if c == 31:
        c = 0
    return CHARSET[c]


def validate_uscc(code: str) -> bool:
    """校验 18 位统一社会信用代码是否通过校验位检查。"""
    if not isinstance(code, str) or len(code) != 18:
        return False
    if any(ch not in CHARSET for ch in code):
        return False
    try:
        return compute_check_digit(code[:17]) == code[17]
    except ValueError:
        return False


def generate_uscc(rng: random.Random) -> str:
    """用给定随机源生成一串通过校验位检查的 18 位统一社会信用代码（虚构）。"""
    body = "91" + rng.choice(AREA_CODES) + "".join(rng.choice(BODY_CHARS) for _ in range(9))
    return body + compute_check_digit(body)
