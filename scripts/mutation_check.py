#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""变异自证：证明测试真能抓住回归，不是恒绿。

A 相：原样跑 pytest 全过。
B 相：依次注入 8 个变异（每次只改一处，跑完立即恢复并核对 SHA256）：
  M1 校验位恒返回 "0"，预期 test_uscc_known_vector_valid 失败；
  M2 企业名去掉「（虚构）」后缀，预期 test_company_names_end_with_fictional 失败；
  M3 登录替身密码错误也放行，预期 test_login_wrong_password_fails 失败；
  M4 虚构号段 100 改成实际运营号段 170，预期
      test_contact_phones_use_fictional_100_prefix 失败；
  M5 overrides 改写 id / run_id 的拦截被拿掉，预期
      test_override_id_and_run_id_forbidden 失败；
  M6 overrides 指定 password 的拦截被拿掉，预期
      test_override_password_forbidden 失败；
  M7 员工账号改回固定值（不再绑定 run_id），预期
      test_employee_account_bound_to_run_id 失败；
  M8 账号派生拿掉原始 run_id 哈希（只剩清洗片段），预期
      test_sanitized_run_ids_do_not_collide 失败。
任一相不符合预期即 exit 1；全部符合打印 MUTATION CHECK: PASS。
用法：python3 scripts/mutation_check.py [pytest解释器]
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CREDIT = ROOT / "e2e" / "factories" / "credit.py"
FACTORIES = ROOT / "e2e" / "factories" / "factories.py"
STUBS = ROOT / "e2e" / "factories" / "stubs.py"

MUTANTS = [
    (
        "M1-check-digit-always-zero",
        CREDIT,
        "    return CHARSET[c]",
        '    return "0"  # MUTATED: check digit always zero',
        ["tests/test_factories.py::test_uscc_known_vector_valid"],
    ),
    (
        "M2-drop-fictional-suffix",
        FACTORIES,
        '        "name": "示例%s%02d科技有限公司（虚构）" % (stem, index + 1),',
        '        "name": "示例%s%02d科技有限公司" % (stem, index + 1),  # MUTATED: fictional suffix dropped',
        ["tests/test_factories.py::test_company_names_end_with_fictional"],
    ),
    (
        "M3-login-always-ok",
        STUBS,
        '        if self.accounts[account] != password:\n            raise ValueError("invalid password")',
        '        if self.accounts[account] != password:\n            pass  # MUTATED: wrong password still passes',
        ["tests/test_factories.py::test_login_wrong_password_fails"],
    ),
    (
        "M4-fictional-prefix-to-real-segment",
        FACTORIES,
        'PHONE_PREFIXES = ["100"]',
        'PHONE_PREFIXES = ["170"]  # MUTATED: fictional prefix replaced by real segment',
        ["tests/test_factories.py::test_contact_phones_use_fictional_100_prefix"],
    ),
    (
        "M5-override-id-guard-removed",
        FACTORIES,
        '    if any(k in overrides for k in ("id", "run_id")):\n        raise ValueError("overrides must not rewrite id or run_id")',
        '    if any(k in overrides for k in ("id", "run_id")):\n        pass  # MUTATED: id/run_id override guard removed',
        ["tests/test_factories.py::test_override_id_and_run_id_forbidden"],
    ),
    (
        "M6-override-password-guard-removed",
        FACTORIES,
        '    if "password" in overrides:\n        raise ValueError("overrides must not specify password (derived per run_id)")',
        '    if "password" in overrides:\n        pass  # MUTATED: password override guard removed',
        ["tests/test_factories.py::test_override_password_forbidden"],
    ),
    (
        "M7-account-unbound-from-run-id",
        FACTORIES,
        "        account = _derive_account(self.run_id, role_index)",
        '        account = "emp_%02d" % role_index  # MUTATED: account no longer bound to run_id',
        ["tests/test_factories.py::test_employee_account_bound_to_run_id"],
    ),
    (
        "M8-run-id-hash-removed",
        FACTORIES,
        '    return "emp_%s_%s_%02d" % (_sanitize_run_id(run_id), _run_id_hash(run_id), role_index)',
        '    return "emp_%s_%02d" % (_sanitize_run_id(run_id), role_index)  # MUTATED: raw run_id hash removed',
        ["tests/test_factories.py::test_sanitized_run_ids_do_not_collide"],
    ),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(py: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [py, "-m", "pytest", "-q", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )


def main() -> int:
    py = sys.argv[1] if len(sys.argv) > 1 else sys.executable
    targets = (CREDIT, FACTORIES, STUBS)
    originals = {p: p.read_text(encoding="utf-8") for p in targets}
    shas_before = {p: sha(p) for p in targets}

    a = run(py, ["tests/"])
    last = a.stdout.strip().splitlines()[-1] if a.stdout.strip() else ""
    print("A-phase:", last)
    if a.returncode != 0:
        print("MUTATION CHECK: FAIL (A phase did not pass)")
        print(a.stdout[-2000:], a.stderr[-2000:])
        return 1

    caught = 0
    for name, target, anchor, mutated, tests in MUTANTS:
        assert anchor in originals[target], "mutation anchor not found: %s" % name
        target.write_text(originals[target].replace(anchor, mutated, 1), encoding="utf-8")
        try:
            b = run(py, tests)
        finally:
            target.write_text(originals[target], encoding="utf-8")
        ok = b.returncode != 0 and sha(target) == shas_before[target]
        print("%s: returncode=%s restored_sha_ok=%s" % (name, b.returncode, sha(target) == shas_before[target]))
        if not ok:
            print("MUTATION CHECK: FAIL (%s not caught or file not restored)" % name)
            print(b.stdout[-2000:], b.stderr[-2000:])
            return 1
        caught += 1

    c = run(py, ["tests/"])
    last = c.stdout.strip().splitlines()[-1] if c.stdout.strip() else ""
    print("C-phase:", last)
    if c.returncode != 0 or any(sha(p) != shas_before[p] for p in targets):
        print("MUTATION CHECK: FAIL (C phase did not pass or file changed)")
        return 1

    print("MUTATION CHECK: PASS (mutants caught %d/8)" % caught)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
