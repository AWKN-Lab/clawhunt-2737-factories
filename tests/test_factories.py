# -*- coding: utf-8 -*-
"""虚构测试数据工厂测试（ClawHunt #2737，S4-E2E-002）。

覆盖 4 条平台验收标准：
  AC1 同一 seed 两次生成 100 家企业，输出 JSON 的 diff 为空；
  AC2 生成的统一社会信用代码 100% 通过校验位检查；
  AC3 企业名以「（虚构）」结尾、联系人名以「测试」开头；
  AC4 7 类员工各生成 1 个账号并成功登录测试环境（样品里登录走内存替身
      FakeAuthService，只做模拟登录、返回模拟 token；真实测试环境登录
      尚待验证，真实交付时换成测试环境登录接口；pytest 输出附在
      evidence/pytest-20261128.log）。
"""

from __future__ import annotations

import json

import pytest

from e2e.factories.credit import CHARSET, WEIGHTS, compute_check_digit, validate_uscc
from e2e.factories.factories import (
    EMPLOYEE_ROLES,
    FORBIDDEN_FIXED_PASSWORD,
    MEMBERSHIP_TIERS,
    PAYMENT_METHODS,
    PHONE_PREFIXES,
    SPACE_TYPES,
    TERM_MONTHS,
    DataFactory,
    _run_id_hash,
    _sanitize_run_id,
    validate_fictional_phone,
)
from e2e.factories.stubs import FakeApiClient, FakeAuthService, send_sms_or_call


def _independent_validate(code: str) -> bool:
    """测试内独立重算校验位（不调被测的 validate_uscc，只复用公开的字符集与权重表）。"""
    if len(code) != 18 or any(ch not in CHARSET for ch in code):
        return False
    total = sum(CHARSET.index(ch) * w for ch, w in zip(code[:17], WEIGHTS))
    c = 31 - (total % 31)
    if c == 31:
        c = 0
    return CHARSET[c] == code[17]


# -- AC1：同一 seed 两次生成，输出 JSON 的 diff 为空 -------------------------

def test_same_seed_twice_identical_json():
    a = DataFactory(seed=42).dump_companies_json(100)
    b = DataFactory(seed=42).dump_companies_json(100)
    assert a == b


def test_same_seed_twice_identical_records():
    a = DataFactory(seed=42).build_companies(100)
    b = DataFactory(seed=42).build_companies(100)
    assert a == b


def test_different_seed_differs():
    a = DataFactory(seed=42).dump_companies_json(100)
    b = DataFactory(seed=43).dump_companies_json(100)
    assert a != b


def test_sample_json_file_matches_regeneration():
    from pathlib import Path

    sample = Path(__file__).resolve().parent.parent / "evidence" / "sample-companies-100.json"
    assert sample.is_file()
    assert json.loads(sample.read_text(encoding="utf-8")) == json.loads(DataFactory(seed=42).dump_companies_json(100))


# -- AC2：统一社会信用代码 100% 通过校验位检查 ------------------------------

def test_uscc_known_vector_valid():
    # GB 32100 标准示例码，真值锚点。
    assert validate_uscc("91350100M000100Y43") is True
    assert _independent_validate("91350100M000100Y43") is True


def test_uscc_known_vector_tampered_invalid():
    assert validate_uscc("91350100M000100Y44") is False
    assert _independent_validate("91350100M000100Y44") is False


def test_uscc_wrong_length_invalid():
    assert validate_uscc("91350100M000100Y4") is False
    assert validate_uscc("") is False


def test_uscc_all_100_pass_checksum():
    companies = DataFactory(seed=42).build_companies(100)
    assert len(companies) == 100
    failed = [c["uscc"] for c in companies if not validate_uscc(c["uscc"])]
    assert failed == []
    failed2 = [c["uscc"] for c in companies if not _independent_validate(c["uscc"])]
    assert failed2 == []


def test_uscc_check_digit_formula_spot():
    # 17 位本体 + 算出的校验位，拼起来必须通过校验。
    body = "91350100M000100Y4"
    assert validate_uscc(body + compute_check_digit(body)) is True


# -- AC3：命名规则 ----------------------------------------------------------

def test_company_names_end_with_fictional():
    companies = DataFactory(seed=42).build_companies(100)
    bad = [c["name"] for c in companies if not c["name"].endswith("（虚构）")]
    assert bad == []


def test_company_names_unique():
    companies = DataFactory(seed=42).build_companies(100)
    names = [c["name"] for c in companies]
    assert len(set(names)) == 100


def test_uscc_unique():
    companies = DataFactory(seed=42).build_companies(100)
    codes = [c["uscc"] for c in companies]
    assert len(set(codes)) == 100


def test_contact_names_start_with_test():
    f = DataFactory(seed=42)
    companies = f.build_companies(10)
    contacts = [f.build_contact(c, j) for c in companies for j in range(3)]
    assert len(contacts) == 30
    bad = [c["name"] for c in contacts if not c["name"].startswith("测试")]
    assert bad == []


def test_contact_phones_fictional_segments():
    f = DataFactory(seed=42)
    company = f.build_company(0)
    phones = [f.build_contact(company, j)["phone"] for j in range(50)]
    assert all(len(p) == 11 and p[:3] in PHONE_PREFIXES for p in phones)


def test_contact_has_position_and_decision_flag():
    f = DataFactory(seed=42)
    company = f.build_company(0)
    c = f.build_contact(company, 0)
    assert c["position"]
    assert isinstance(c["is_decision_maker"], bool)
    assert c["company_id"] == company["id"]


def test_company_industry_from_label_dict():
    from e2e.factories.factories import INDUSTRY_LABELS

    companies = DataFactory(seed=42).build_companies(100)
    assert all(c["industry"] in INDUSTRY_LABELS for c in companies)


def test_all_records_carry_run_id():
    f = DataFactory(seed=42, run_id="run-test-001")
    companies = f.build_companies(5)
    assert all(c["run_id"] == "run-test-001" for c in companies)
    contacts = [f.build_contact(c, 0) for c in companies]
    assert all(c["run_id"] == "run-test-001" for c in contacts)
    assert all(e["run_id"] == "run-test-001" for e in f.build_employees())


# -- AC4：7 类员工各 1 个账号并成功登录 --------------------------------------

def test_seven_employee_roles():
    assert EMPLOYEE_ROLES == ["招商顾问", "运营主管", "会所负责人", "会员经理", "前台", "财务", "管理员"]
    employees = DataFactory(seed=42).build_employees()
    assert len(employees) == 7
    assert [e["role"] for e in employees] == EMPLOYEE_ROLES


def test_seven_employees_login_ok():
    f = DataFactory(seed=42)
    client, auth = FakeApiClient(), FakeAuthService()
    tokens = []
    for role in EMPLOYEE_ROLES:
        rec = f.create_employee(client, auth, role)
        token = f.login_employee(auth, rec["account"], rec["password"])
        assert token.startswith("simulated-token-")
        tokens.append(token)
    assert len(set(tokens)) == 7
    assert len(client.list("employees")) == 7


def test_login_token_is_simulated():
    # M1：样品登录是模拟登录，返回模拟 token，不是真实测试环境登录。
    assert FakeAuthService.IS_SIMULATED is True
    auth = FakeAuthService()
    assert auth.environment == "simulated-test-only"
    auth.register("emp_00", "Test-abcdef123456!")
    token = auth.login("emp_00", "Test-abcdef123456!")
    assert token == "simulated-token-emp_00"
    assert not token.startswith("token-emp_")


def test_login_wrong_password_fails():
    f = DataFactory(seed=42)
    auth = FakeAuthService()
    rec = f.build_employee("财务")
    auth.register(rec["account"], rec["password"])
    with pytest.raises(ValueError):
        auth.login(rec["account"], "WrongPassword!")


def test_login_unknown_account_fails():
    auth = FakeAuthService()
    with pytest.raises(ValueError):
        auth.login("emp_99", "WrongPassword!")


# -- M2：虚构 100 号段 + 禁止真实触达 ----------------------------------------

def test_contact_phones_use_fictional_100_prefix():
    f = DataFactory(seed=42)
    company = f.build_company(0)
    phones = [f.build_contact(company, j)["phone"] for j in range(50)]
    assert all(validate_fictional_phone(p) for p in phones)
    assert all(p.startswith("100") for p in phones)
    assert all(p[:3] not in ("170", "171", "165", "167") for p in phones)


def test_fictional_phone_validator_rejects_real_segments():
    assert validate_fictional_phone("10012345678") is True
    for prefix in ("170", "171", "165", "167", "138", "139"):
        assert validate_fictional_phone(prefix + "12345678") is False
    assert validate_fictional_phone("1001234567") is False
    assert validate_fictional_phone("1001234567a") is False


def test_real_contact_is_forbidden():
    # M2：禁止真实短信或电话触达，任何调用都直接抛错。
    with pytest.raises(RuntimeError):
        send_sms_or_call("10012345678", "hello")
    with pytest.raises(RuntimeError):
        send_sms_or_call("17012345678", "hello")


# -- 楼层与房源 -------------------------------------------------------------

def test_office_has_seats():
    f = DataFactory(seed=42)
    space = f.build_space(floor=3, space_type="独立办公室")
    assert space["seats"] > 0
    assert space["counts_toward_occupancy"] is True


def test_open_area_has_seats():
    f = DataFactory(seed=42)
    space = f.build_space(floor=2, space_type="开放工位区")
    assert space["seats"] > 0
    assert space["counts_toward_occupancy"] is True


def test_shared_space_not_counted_toward_occupancy():
    f = DataFactory(seed=42)
    space = f.build_space(floor=1, space_type="共享空间")
    assert space["seats"] == 0
    assert space["counts_toward_occupancy"] is False


def test_unknown_space_type_rejected():
    f = DataFactory(seed=42)
    with pytest.raises(ValueError):
        f.build_space(floor=1, space_type="空中花园")


# -- 价格规则表 -------------------------------------------------------------

def test_pricing_table_full_combination():
    f = DataFactory(seed=42)
    table = f.build_pricing_table()
    assert len(table) == len(MEMBERSHIP_TIERS) * len(SPACE_TYPES) * len(TERM_MONTHS) * len(PAYMENT_METHODS)
    assert len(table) == 144


def test_pricing_amounts_in_cents_int():
    f = DataFactory(seed=42)
    table = f.build_pricing_table()
    assert all(isinstance(r["amount_cents"], int) and r["amount_cents"] > 0 for r in table)


def test_pricing_longer_payment_cheaper_per_month():
    f = DataFactory(seed=42)
    monthly = f.build_pricing_rule("基础会籍", "独立办公室", 12, "月付")["amount_cents"] // 12
    yearly = f.build_pricing_rule("基础会籍", "独立办公室", 12, "年付")["amount_cents"] // 12
    assert yearly < monthly


# -- build_* 与 create_*、count、overrides ----------------------------------

def test_build_does_not_persist_create_does():
    f = DataFactory(seed=42)
    client = FakeApiClient()
    f.build_company(0)
    assert client.list("companies") == []
    f.create_company(client, 0)
    assert len(client.list("companies")) == 1


def test_count_batch_param():
    f = DataFactory(seed=42)
    assert len(f.build_companies(5)) == 5
    assert len(f.build_companies(0)) == 0


def test_overrides_applied():
    f = DataFactory(seed=42)
    c = f.build_company(0, industry="人工智能", name="示例甲01科技有限公司（虚构）")
    assert c["industry"] == "人工智能"
    c2 = f.build_contact(f.build_company(0), 0, position="总经理")
    assert c2["position"] == "总经理"


# -- M3：测试环境隔离与数据校验 ---------------------------------------------

def test_employee_password_differs_across_run_id():
    # M3：员工测试密码按 run_id 派生，同一 run_id 下确定，换 run_id 即变。
    a = DataFactory(seed=42, run_id="run-a").build_employee("财务")
    b = DataFactory(seed=42, run_id="run-b").build_employee("财务")
    c = DataFactory(seed=42, run_id="run-a").build_employee("财务")
    assert a["password"] != b["password"]
    assert a["password"] == c["password"]
    assert a["password"] != FORBIDDEN_FIXED_PASSWORD


def test_fixed_password_is_rejected():
    # M3：旧固定测试密码已禁用，登录用它必然失败，建账号时传它直接抛错。
    f = DataFactory(seed=42)
    auth = FakeAuthService()
    rec = f.build_employee("财务")
    auth.register(rec["account"], rec["password"])
    with pytest.raises(ValueError):
        auth.login(rec["account"], FORBIDDEN_FIXED_PASSWORD)
    with pytest.raises(ValueError):
        f.build_employee("财务", password=FORBIDDEN_FIXED_PASSWORD)


def test_uuid_bound_to_run_id():
    # M3：记录 UUID 由 seed 与 run_id 共同绑定，换 run_id 则 UUID 变。
    a = DataFactory(seed=42, run_id="run-a")
    b = DataFactory(seed=42, run_id="run-b")
    c = DataFactory(seed=42, run_id="run-a")
    assert a.build_company(0)["id"] != b.build_company(0)["id"]
    assert a.build_company(0)["id"] == c.build_company(0)["id"]
    assert a.build_employee("财务")["id"] != b.build_employee("财务")["id"]
    assert a.build_employee("财务")["id"] == c.build_employee("财务")["id"]
    assert a.build_company(0)["run_id"] == "run-a"
    assert b.build_company(0)["run_id"] == "run-b"


def test_override_bad_company_name_rejected():
    f = DataFactory(seed=42)
    with pytest.raises(ValueError):
        f.build_company(0, name="示例甲01科技有限公司")
    with pytest.raises(ValueError):
        f.build_company(0, name="真实公司名称")


def test_override_bad_contact_name_or_phone_rejected():
    f = DataFactory(seed=42)
    company = f.build_company(0)
    with pytest.raises(ValueError):
        f.build_contact(company, 0, name="张三")
    with pytest.raises(ValueError):
        f.build_contact(company, 0, phone="17012345678")
    with pytest.raises(ValueError):
        f.build_contact(company, 0, phone="13812345678")


def test_override_id_and_run_id_forbidden():
    f = DataFactory(seed=42)
    with pytest.raises(ValueError):
        f.build_company(0, id="forged-id")
    with pytest.raises(ValueError):
        f.build_company(0, run_id="run-forged")
    with pytest.raises(ValueError):
        f.build_employee("财务", id="forged-id")


# -- M10：禁止 overrides 覆盖派生密码；账号运行隔离；独立测试凭据 --------

def test_override_password_forbidden():
    # M10：password 字段一律不得由 overrides 指定，尝试即报错——任意密码、
    # 与派生值相同的密码、已禁用的固定密码，三种都不行。
    f = DataFactory(seed=42)
    derived = f.build_employee("财务")["password"]
    with pytest.raises(ValueError):
        f.build_employee("财务", password="Anything123!")
    with pytest.raises(ValueError):
        f.build_employee("财务", password=derived)
    with pytest.raises(ValueError):
        f.build_employee("财务", password=FORBIDDEN_FIXED_PASSWORD)
    # password 字段禁令不分记录类型：非员工记录传 password 同样拒绝。
    with pytest.raises(ValueError):
        f.build_company(0, password="Anything123!")


def test_override_account_forbidden():
    # M10：account 字段同样不得由 overrides 指定，传入固定账号会破坏运行隔离。
    f = DataFactory(seed=42)
    with pytest.raises(ValueError):
        f.build_employee("财务", account="emp_00")
    with pytest.raises(ValueError):
        f.build_company(0, account="emp_00")


def test_employee_account_bound_to_run_id():
    # M10：账号标识绑定 run_id，同一 run 内固定，换 run 即变，7 类账号互不相同。
    a = DataFactory(seed=42, run_id="run-a")
    b = DataFactory(seed=42, run_id="run-b")
    c = DataFactory(seed=42, run_id="run-a")
    assert a.build_employee("财务")["account"] != b.build_employee("财务")["account"]
    assert a.build_employee("财务")["account"] == c.build_employee("财务")["account"]
    assert "run-a" in a.build_employee("财务")["account"]
    assert "run-b" in b.build_employee("财务")["account"]
    accounts = [e["account"] for e in a.build_employees()]
    assert len(set(accounts)) == 7


def test_accounts_isolated_across_runs():
    # M10：不同 run 的账号互不共享、互不覆盖——同一登录服务与同一接口桩里，
    # 两个 run 各 7 个账号全部注册成功、全部登录成功，token 14 个全不同；
    # 跨 run 的密码无法互相登录。
    fa = DataFactory(seed=42, run_id="run-a")
    fb = DataFactory(seed=42, run_id="run-b")
    client, auth = FakeApiClient(), FakeAuthService()
    tokens = []
    rec_a = rec_b = None
    for role in EMPLOYEE_ROLES:
        ra = fa.create_employee(client, auth, role)
        rb = fb.create_employee(client, auth, role)
        tokens.append(fa.login_employee(auth, ra["account"], ra["password"]))
        tokens.append(fb.login_employee(auth, rb["account"], rb["password"]))
        if role == "财务":
            rec_a, rec_b = ra, rb
    assert len(set(tokens)) == 14
    employees = client.list("employees")
    assert len(employees) == 14
    assert len({e["account"] for e in employees}) == 14
    assert len({e["run_id"] for e in employees}) == 2
    with pytest.raises(ValueError):
        fb.login_employee(auth, rec_b["account"], rec_a["password"])
    with pytest.raises(ValueError):
        fa.login_employee(auth, rec_a["account"], rec_b["password"])


# -- M14：原始 run_id 哈希防清洗碰撞 ----------------------------------------

def test_sanitized_run_ids_do_not_collide():
    # M14 反例：run/a 与 run-a 清洗后相同，但原始 run_id 不同，账号必须不同、
    # 密码必须不同；只用清洗片段的旧格式会在此反例上派生同一账号。
    assert _sanitize_run_id("run/a") == _sanitize_run_id("run-a") == "run-a"
    assert _run_id_hash("run/a") != _run_id_hash("run-a")
    fa = DataFactory(seed=42, run_id="run/a")
    fb = DataFactory(seed=42, run_id="run-a")
    for role in EMPLOYEE_ROLES:
        ra, rb = fa.build_employee(role), fb.build_employee(role)
        assert ra["account"] != rb["account"]
        assert ra["password"] != rb["password"]
        assert "run-a" in ra["account"] and "run-a" in rb["account"]
    assert len({e["account"] for e in fa.build_employees()} | {e["account"] for e in fb.build_employees()}) == 14


def test_colliding_sanitized_run_ids_isolated():
    # M14 反例：清洗后相同的两个 run，在同一登录服务里各 7 个账号全部注册成功、
    # 全部登录成功，token 14 个全不同；跨 run 的密码无法互相登录。
    fa = DataFactory(seed=42, run_id="run/a")
    fb = DataFactory(seed=42, run_id="run-a")
    client, auth = FakeApiClient(), FakeAuthService()
    tokens = []
    rec_a = rec_b = None
    for role in EMPLOYEE_ROLES:
        ra = fa.create_employee(client, auth, role)
        rb = fb.create_employee(client, auth, role)
        tokens.append(fa.login_employee(auth, ra["account"], ra["password"]))
        tokens.append(fb.login_employee(auth, rb["account"], rb["password"]))
        if role == "财务":
            rec_a, rec_b = ra, rb
    assert len(set(tokens)) == 14
    assert len({e["account"] for e in client.list("employees")}) == 14
    with pytest.raises(ValueError):
        fb.login_employee(auth, rec_b["account"], rec_a["password"])
    with pytest.raises(ValueError):
        fa.login_employee(auth, rec_a["account"], rec_b["password"])
