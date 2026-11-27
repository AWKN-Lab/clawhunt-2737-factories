"""虚构测试数据工厂（ClawHunt #2737，任务编码 S4-E2E-002 样品）。

对象：会员企业、联系人、员工账号、楼层与房源、价格规则表样例。
两类函数：build_* 只生成字典（不落库），create_* 调接口落库（样品里调内存桩
FakeApiClient；真实交付时换成 S2-CRM / S2-IAM / S2-SPACE 的接口桩或 mock）。

确定性：seed 可配置、默认固定 42；同一 seed 两次生成输出 JSON 完全一致。
只用虚构测试数据：企业名一律以「（虚构）」结尾，联系人名一律以「测试」开头，
手机号只用明确虚构的 100 号段（100 不是可分配给个人用户的移动号段，仅作虚构
占位），不含任何真实个人信息与企业信息；禁止对虚构号码做真实短信或电话触达
（见 stubs.send_sms_or_call，调用即报错）。
测试环境隔离：员工测试密码不使用固定值，按 run_id + seed + 账号派生，同一
run_id 下确定、换 run_id 即变，overrides 一律不得指定 password 字段（派生密码
不可被覆盖，尝试即抛错）；员工账号标识绑定 run_id，不同 run 的账号互不共享、
互不覆盖（同一登录服务里先后注册两个 run 的账号不会冲突，跨 run 的密码也无法
互相登录）；账号派生在清洗片段后追加原始 run_id 的 sha256 前 8 位，清洗后相同
的不同原始 run_id（如 run/a 与 run-a）仍派生不同账号；记录 UUID 由 seed 与
run_id 共同绑定；overrides 不得绕过虚构命名规则、不得改写 id 与 run_id，违规
即抛错。正式接入使用独立测试凭据：真实交付
时按独立测试凭据接测试环境登录接口，每个运行（run）用各自的测试凭据，不共用
固定账号密码；样品里的登录仍走 FakeAuthService 模拟登录，真实测试环境登录
尚待验证。
金额一律以「分」存整数。所有记录带 run_id 标签。
"""

from __future__ import annotations

import hashlib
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
# 虚构号段：只用 100（不是可分配给个人用户的移动号段，仅作虚构占位）。
# 170 / 171 / 165 / 167 是实际运营号段，不能保证号码未被真实用户使用，故禁用。
PHONE_PREFIXES = ["100"]
FICTIONAL_PHONE_PREFIX = "100"
# 历史固定测试密码，已禁用：任何记录不得再使用该值。
FORBIDDEN_FIXED_PASSWORD = "Test1234!"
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


def validate_fictional_phone(phone: str) -> bool:
    """虚构手机号校验：11 位、以 100 开头、其余位全为数字。"""
    return (
        isinstance(phone, str)
        and len(phone) == 11
        and phone.startswith(FICTIONAL_PHONE_PREFIX)
        and phone[3:].isdigit()
    )


def _derive_test_password(run_id: str, seed: int, account: str) -> str:
    """按 run_id + seed + 账号派生员工测试密码：同一 run_id 下确定，换 run_id 即变。

    不再使用任何固定测试密码；旧固定值见 FORBIDDEN_FIXED_PASSWORD，已禁用。
    派生密码只由本函数生成，overrides 不得指定 password 字段（见 _apply_overrides）。
    """
    digest = hashlib.sha256(("%s:%s:%s" % (run_id, seed, account)).encode()).hexdigest()
    return "Test-%s!" % digest[:12]


def _sanitize_run_id(run_id: str) -> str:
    """把 run_id 清洗成账号可用片段：只保留字母、数字、下划线与连字符，其余字符换成连字符。"""
    return "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "-" for ch in run_id)


def _run_id_hash(run_id: str) -> str:
    """原始 run_id 的 sha256 前 8 位（十六进制小写）：同一原始 run_id 下确定，
    不同原始 run_id 下不同。只取原始值做哈希，清洗不影响它。"""
    return hashlib.sha256(run_id.encode("utf-8")).hexdigest()[:8]


def _derive_account(run_id: str, role_index: int) -> str:
    """按 run_id 派生员工账号标识：同一 run 内固定，换 run_id 即变。

    格式 emp_<清洗片段>_<原始哈希前8位>_<序号>。只用清洗片段会碰撞：
    run/a 与 run-a 清洗后同为 run-a，旧格式会派生同一账号；追加原始 run_id
    的哈希后，两者的账号仍不同，密码（由账号派生）也不同。账号同样不
    可由 overrides 指定（见 _apply_overrides），否则隔离会被绕过。
    """
    return "emp_%s_%s_%02d" % (_sanitize_run_id(run_id), _run_id_hash(run_id), role_index)


def _apply_overrides(rec: dict, overrides: dict, kind: str) -> dict:
    """应用 overrides 并做虚构命名与隔离校验，违规即抛错（不得绕过）。

    禁止改写 id 与 run_id（身份与运行绑定字段）；禁止指定 password 字段——派生
    密码只由 _derive_test_password 按 run_id 生成，任何 overrides 传入的密码
    （哪怕与派生值相同）一律拒绝；禁止指定 account 字段——账号标识绑定 run_id，
    传入固定账号会破坏运行隔离。企业名必须以「（虚构）」结尾，联系人名必须以
    「测试」开头且手机号必须通过虚构校验，员工显示名必须以「测试」开头且密码
    不得为已禁用的固定测试密码。
    """
    if any(k in overrides for k in ("id", "run_id")):
        raise ValueError("overrides must not rewrite id or run_id")
    if "password" in overrides:
        raise ValueError("overrides must not specify password (derived per run_id)")
    if "account" in overrides:
        raise ValueError("overrides must not specify account (bound to run_id)")
    rec.update(overrides)
    if kind == "company" and not rec["name"].endswith("（虚构）"):
        raise ValueError("company name must end with fictional suffix")
    if kind == "contact":
        if not rec["name"].startswith("测试"):
            raise ValueError("contact name must start with test prefix")
        if not validate_fictional_phone(rec["phone"]):
            raise ValueError("contact phone must use fictional 100 prefix")
    if kind == "employee":
        if not rec["display_name"].startswith("测试"):
            raise ValueError("employee display name must start with test prefix")
        if rec["password"] == FORBIDDEN_FIXED_PASSWORD:
            raise ValueError("fixed test password is forbidden")
    return rec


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
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-company-%s-%s-%d" % (self.seed, self.run_id, index))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "name": "示例%s%02d科技有限公司（虚构）" % (stem, index + 1),
            "uscc": generate_uscc(self.rng),
            "industry": self.rng.choice(INDUSTRY_LABELS),
            "address": self.faker.street_address(),
            "run_id": self.run_id,
            "created_at": _ts(index),
        }
        return _apply_overrides(rec, overrides, "company")

    def build_companies(self, count: int = 100) -> list[dict]:
        return [self.build_company(i) for i in range(count)]

    # -- 联系人 -----------------------------------------------------------
    def build_contact(self, company: dict, index: int, **overrides) -> dict:
        stem = STEMS[index % len(STEMS)]
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-contact-%s-%s-%s-%d" % (self.seed, self.run_id, company["id"], index))),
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
        return _apply_overrides(rec, overrides, "contact")

    # -- 员工账号 ---------------------------------------------------------
    def build_employee(self, role: str, index: int = 0, **overrides) -> dict:
        role_index = EMPLOYEE_ROLES.index(role)
        account = _derive_account(self.run_id, role_index)
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-employee-%s-%s-%d" % (self.seed, self.run_id, role_index))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "account": account,
            "display_name": "测试%s01" % role,
            "role": role,
            "password": _derive_test_password(self.run_id, self.seed, account),
            "run_id": self.run_id,
            "created_at": _ts(role_index),
        }
        return _apply_overrides(rec, overrides, "employee")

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
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-space-%s-%s-%d-%s" % (self.seed, self.run_id, floor, space_type))),
            "org_id": "org-fictional-001",
            "site_id": "site-fictional-001",
            "floor": floor,
            "space_type": space_type,
            "seats": seats,
            "counts_toward_occupancy": counts,
            "run_id": self.run_id,
            "created_at": _ts(index),
        }
        return _apply_overrides(rec, overrides, "space")

    # -- 价格规则表样例 ---------------------------------------------------
    def build_pricing_rule(self, tier: str, space_type: str, term_months: int, payment: str, **overrides) -> dict:
        base = BASE_MONTHLY_CENTS[(tier, space_type)]
        amount_cents = base * term_months * PAYMENT_FACTOR[payment] // 100
        rec = {
            "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2737-price-%s-%s-%s-%s-%s-%d" % (self.seed, self.run_id, tier, space_type, payment, term_months))),
            "tier": tier,
            "space_type": space_type,
            "term_months": term_months,
            "payment": payment,
            "amount_cents": amount_cents,
            "run_id": self.run_id,
        }
        return _apply_overrides(rec, overrides, "pricing")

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
