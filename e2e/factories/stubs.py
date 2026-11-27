"""虚构测试数据工厂的接口桩与内存替身（仅供样品仓测试用）。

FakeApiClient：create_* 落库的内存目标，代替真实接口。
FakeAuthService：员工账号登录的内存替身，代替测试环境登录接口；
密码错误必须抛错（见变异自证 M3），不得无条件放行。
"""

from __future__ import annotations


class FakeApiClient:
    """内存接口桩：create 落库，list 读回。"""

    def __init__(self) -> None:
        self.store: dict[str, list[dict]] = {}

    def create(self, kind: str, record: dict) -> dict:
        rec = dict(record)
        self.store.setdefault(kind, []).append(rec)
        return rec

    def list(self, kind: str) -> list[dict]:
        return list(self.store.get(kind, []))


class FakeAuthService:
    """内存登录替身：注册过的账号 + 正确密码才返回 token。"""

    def __init__(self) -> None:
        self.accounts: dict[str, str] = {}

    def register(self, account: str, password: str) -> None:
        if account in self.accounts:
            raise ValueError("account already exists: %s" % account)
        self.accounts[account] = password

    def login(self, account: str, password: str) -> str:
        if account not in self.accounts:
            raise ValueError("account not found: %s" % account)
        if self.accounts[account] != password:
            raise ValueError("invalid password")
        return "token-%s" % account
