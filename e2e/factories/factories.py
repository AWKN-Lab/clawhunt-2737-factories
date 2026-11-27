"""虚构测试数据工厂（ClawHunt #2737，任务编码 S4-E2E-002 样品）。

对象：会员企业、联系人、员工账号、楼层与房源、价格规则表样例。
两类函数：build_* 只生成字典（不落库），create_* 调接口落库（样品里调内存桩
FakeApiClient；真实交付时换成 S2-CRM / S2-IAM / S2-SPACE 的接口桩或 mock）。

确定性：seed 可配置、默认固定 42；同一 seed 两次生成输出 JSON 完全一致。
只用虚构测试数据：企业名一律以「（虚构）」结尾，联系人名一律以「测试」开头，
手机号只用 170 / 171 / 165 / 167 虚拟运营商号段，不含任何真实个人信息与企业信息。
金额一律以「分」存整数。所有记录带 run_id 标签。
"""

from __future__ import annotations

import json
import random
import uuid
from datetime import datetime, timedelta, timezone

from faker import Faker

from .credit import generate_uscc
from .stubs import FakeApiClient, FakeAuthService

DEFAULT_SEED = 42

STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
INDUSTRY_LABELS = ["人工智能", "生物医药", "新材料", "高端制造", "数字经济", "绿色能源", "现代服务", "文化创意"]
CONTACT_POSITIONS = ["总经理", "招商总监", "行政主管", "财务负责人", "运营经理"]
# 7 类员工账号（任务原文）。
EMPLOYEE_ROLES = ["招商顾问", "运营主管", "会所负责人", "会员经理", "前台", "财务", "管理员"]
# 虚构号段：只用虚拟运营商号段，不用真实号段。
PHONE_PREFIXES = ["170", "171", "165", "167"]
MEMBERSHIP_TIERS = ["基础会籍", "成长会籍", "尊享会籍"]
SPACE_TYPES = ["独立办公室", "开放工位区", "共享空间"]
TERM_MONTHS = [1, 3, 6, 12]
PAYMENT_METHODS = ["月付", "季付", "年付", "一次性付清"]
# 每档会籍 × 每类空间的月租基数（分 / 工位 / 月），定价公式见 build_pricing_rule。
BASE_MONTHLY_CENTS = {
    ("基础会籍", "独立办公室"): 120000,
    ("基础会籍", "开放工位区"): 80000,
    ("基础会籍", "共享空间"): 30000,
    ("成长会籍", "独立办公室"): 180000,
    ("成长会籍", "开放工位区"): 120000,
    ("成长会籍", "共享空间"): 45000,
    ("尊享会籍", "独立办公室"): 260000,
    ("尊享会籍", "开放工位区"): 180000,
    ("尊享会籍", "共享空间"): 60000,
}
PAYMENT_FACTOR = {"月付": 100, "季付": 97, "年付": 90, "一次性付清": 85}  # 百分比，越长越优惠
BASE_TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _ts(index: int) -> str:
    return (BASE_TIME + timedelta(seconds=index)).strftime("%Y-%m-%dT%H:%M:%SZ")


class DataFactory:
    """seed 固定的虚构数据工厂。"""

    def __init__(self, seed: int = DEFAULT_SEED, run_id: str | None = None) -> None:
        self.seed = seed
        self.run_id = run_id or "run-%s" % seed
        self.rng = random.Random(seed)
        self.faker = Faker("zh_CN")
        self.faker.seed_instance(seed)

    # -- 会员企业 ---------------------------------------------------------
    def build_company(self, index: int, **overrides) -> dict:
        stem = STEMS[index % len(STEMS)]
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-company-%s-%d" % (self.seed, index))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "name": "示例%s%02d科技有限公司（虚构）" % (stem, index + 1),
            "uscc": generate_uscc(self.rng),
            "industry": self.rng.choice(INDUSTRY_LABELS),
            "address": self.faker.street_address(),
            "run_id": self.run_id,
            "created_at": _ts(index),
        }
        rec.update(overrides)
        return rec

    def build_companies(self, count: int = 100) -> list[dict]:
        return [self.build_company(i) for i in range(count)]

    # -- 联系人 -----------------------------------------------------------
    def build_contact(self, company: dict, index: int, **overrides) -> dict:
        stem = STEMS[index % len(STEMS)]
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-contact-%s-%s-%d" % (self.seed, company["id"], index))),
            "company_id": company["id"],
            "org_id": company["org_id"],
            "site_id": company["site_id"],
            "name": "测试%s%02d" % (stem, index + 1),
            "phone": self.rng.choice(PHONE_PREFIXES) + "".join(self.rng.choice("0123456789") for _ in range(8)),
            "position": self.rng.choice(CONTACT_POSITIONS),
            "is_decision_maker": self.rng.choice([True, False]),
            "run_id": self.run_id,
            "created_at": _ts(index),
        }
        rec.update(overrides)
        return rec

    # -- 员工账号 ---------------------------------------------------------
    def build_employee(self, role: str, index: int = 0, **overrides) -> dict:
        role_index = EMPLOYEE_ROLES.index(role)
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-employee-%s-%d" % (self.seed, role_index))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "account": "emp_%02d" % role_index,
            "display_name": "测试%s01" % role,
            "role": role,
            "password": "Test1234!",
            "run_id": self.run_id,
            "created_at": _ts(role_index),
        }
        rec.update(overrides)
        return rec

    def build_employees(self) -> list[dict]:
        return [self.build_employee(role) for role in EMPLOYEE_ROLES]

    # -- 楼层与房源 -------------------------------------------------------
    def build_space(self, floor: int, space_type: str, index: int = 0, **overrides) -> dict:
        if space_type == "独立办公室":
            seats = self.rng.randint(4, 40)
            counts = True
        elif space_type == "开放工位区":
            seats = self.rng.randint(10, 120)
            counts = True
        elif space_type == "共享空间":
            seats = 0
            counts = False  # 共享空间标记为不计出租率
        else:
            raise ValueError("unknown space type: %s" % space_type)
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-space-%s-%d-%s" % (self.seed, floor, space_type))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "floor": floor,
            "space_type": space_type,
            "seats": seats,
            "counts_toward_occupancy": counts,
            "run_id": self.run_id,
            "created_at": _ts(index),
        }
        rec.update(overrides)
        return rec

    # -- 价格规则表样例 ---------------------------------------------------
    def build_pricing_rule(self, tier: str, space_type: str, term_months: int, payment: str, **overrides) -> dict:
        base = BASE_MONTHLY_CENTS[(tier, space_type)]
        amount_cents = base * term_months * PAYMENT_FACTOR[payment] // 100
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-price-%s-%s-%s-%d" % (tier, space_type, payment, term_months))),
            "tier": tier,
            "space_type": space_type,
            "term_months": term_months,
            "payment": payment,
            "amount_cents": amount_cents,
            "run_id": self.run_id,
        }
        rec.update(overrides)
        return rec

    def build_pricing_table(self) -> list[dict]:
        return [
            self.build_pricing_rule(t, s, m, p)
            for t in MEMBERSHIP_TIERS
            for s in SPACE_TYPES
            for m in TERM_MONTHS
            for p in PAYMENT_METHODS
        ]

    # -- create_*：调接口落库 ----------------------------------------------
    def create_company(self, client: FakeApiClient, index: int, **overrides) -> dict:
        return client.create("companies", self.build_company(index, **overrides))

    def create_contact(self, client: FakeApiClient, company: dict, index: int, **overrides) -> dict:
        return client.create("contacts", self.build_contact(company, index, **overrides))

    def create_employee(self, client: FakeApiClient, auth: FakeAuthService, role: str, **overrides) -> dict:
        rec = self.build_employee(role, **overrides)
        auth.register(rec["account"], rec["password"])
        return client.create("employees", rec)

    def login_employee(self, auth: FakeAuthService, account: str, password: str) -> str:
        return auth.login(account, password)

    # -- 样例输出 ---------------------------------------------------------
    def dump_companies_json(self, count: int = 100) -> str:
        return json.dumps(self.build_companies(count), ensure_ascii=False, indent=2, sort_keys=True)
