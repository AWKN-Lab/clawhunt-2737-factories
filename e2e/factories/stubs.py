"""虚构测试数据工厂的接口桩与内存替身（仅供样品仓测试用）。

FakeApiClient：create_* 落库的内存目标，代替真实接口。
FakeAuthService：员工账号登录的内存替身，只做模拟登录，返回模拟 token
（simulated-token-<account>），不是真实测试环境登录；AC4 要求的真实测试
环境登录尚待验证，真实交付时换成测试环境登录接口，正式接入使用独立测试
凭据（每个运行用各自的测试凭据，不共用固定账号密码）。
send_sms_or_call：禁止真实短信或电话触达的硬拦截——虚构号码绝不允许外发，
任何调用都直接抛错；样品仓内不存在任何真实发短信或打电话的代码路径。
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


def send_sms_or_call(phone: str, message: str = "") -> None:
    """禁止真实触达：虚构测试号码不得收发真实短信或电话，调用即报错。"""
    raise RuntimeError(
        "forbidden: fictional test number %s must never receive real SMS or calls" % phone
    )


class FakeAuthService:
    """内存登录替身（仅模拟）：注册过的账号 + 正确密码才返回模拟 token。

    IS_SIMULATED 为 True 表明这只是模拟登录，不连任何真实登录服务，不发
    任何真实请求；返回的 token 以 simulated-token- 开头，与真实 token 可区分。
    """

    IS_SIMULATED = True

    def __init__(self) -> None:
        # 账号标识绑定 run_id（见 factories._derive_account）：不同 run 的账号
        # 互不相同，故同一服务里先后注册两个 run 的账号不会冲突；同一 run 内
        # 重复注册同一账号仍抛错（register 见下）。
        self.accounts: dict[str, str] = {}
        self.environment = "simulated-test-only"

    def register(self, account: str, password: str) -> None:
        if account in self.accounts:
            raise ValueError("account already exists: %s" % account)
        self.accounts[account] = password

    def login(self, account: str, password: str) -> str:
        if account not in self.accounts:
            raise ValueError("account not found: %s" % account)
        if self.accounts[account] != password:
            raise ValueError("invalid password")
        return "simulated-token-%s" % account
