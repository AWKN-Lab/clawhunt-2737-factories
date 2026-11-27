# clawhunt-2737-factories

ClawHunt #2737 样品仓（任务编码 S4-E2E-002）：会员空间平台 · 虚构测试数据工厂：
会员企业、联系人、员工与房源。

在 `e2e/factories` 下用 Python 编写数据工厂（Faker zh_CN，seed 可配置、默认固定 42），
提供 `build_*`（只生成字典）与 `create_*`（调用接口落库）两类函数。对象：会员企业
（名称形如「示例甲01科技有限公司（虚构）」，统一社会信用代码满足 18 位校验位规则，
产业方向取自标签字典）；联系人（姓名形如「测试甲01」，手机号只用明确虚构的 100
号段生成，禁止对虚构号码做真实短信或电话触达，含职务、是否决策人）；员工账号
（招商顾问、运营主管、会所负责人、会员经理、前台、财务、管理员 7 类，测试密码
按 run_id + seed + 账号派生，不用固定密码，overrides 一律不得指定 password
字段，账号标识绑定 run_id、不同 run 的账号互不共享互不覆盖，账号格式为
emp_<清洗片段>_<原始 run_id 的 sha256 前 8 位>_<序号>，清洗后相同的不同原始
run_id（如 run/a 与 run-a）仍派生不同账号，记录 UUID 由
seed 与 run_id 共同绑定，overrides 不得绕过虚构命名规则、不得改写 id 与
run_id）；楼层与房源（独立办公室
含工位数、开放工位区含工位数、共享空间标记为不计出租率）；价格规则表样例
（会籍档位 × 空间类型 × 租期 × 付款方式，金额以分为整数）。支持 count 批量参数
与 overrides 覆盖（覆盖受校验约束，违规即抛错）；所有记录带 run_id 标签。

只用虚构测试数据，不含任何真实个人信息、企业信息与客户名称。

## 一键复跑

```bash
bash setup.sh
```

输出末尾须为 `SELFTEST: PASS`。三步：pytest → 变异自证 → MANIFEST 核验。

## 单独跑测试

```bash
python3 -m pytest -q tests/
python3 scripts/mutation_check.py
```

## 生成样例输出（100 家企业）

```bash
python3 -c "from e2e.factories.factories import DataFactory; open('evidence/sample-companies-100.json','w').write(DataFactory(seed=42).dump_companies_json(100))"
```

样例输出已生成在 `evidence/sample-companies-100.json`（100 家企业）。

## 对接点（真实交付时）

- `create_*` 目前调内存桩 `FakeApiClient`；真实交付时换成 S2-CRM（会员企业、联系人）、
  S2-IAM（员工账号）、S2-SPACE（楼层、房源、价格规则）的接口桩或 mock。
- 员工登录目前走内存替身 `FakeAuthService`，只做模拟登录、返回模拟 token
  （simulated-token- 开头），不是真实测试环境登录；真实测试环境登录尚待验证，
  真实交付时换成测试环境登录接口，正式接入使用独立测试凭据（每个运行用各自
  的测试凭据，不共用固定账号密码），7 类员工各 1 个账号模拟登录成功的 pytest
  输出见 `evidence/pytest-20261128-r3.log`。
- 手机号只用明确虚构的 100 号段（100 不是可分配给个人用户的移动号段）；
  170 / 171 / 165 / 167 是实际运营号段，已禁用。`stubs.send_sms_or_call` 对
  任何真实短信或电话触达调用都直接抛错，样品仓内不存在真实外发代码路径。
- 统一社会信用代码按 GB 32100-2015 算校验位，标准示例码 91350100M000100Y43 校验通过。

## 证据

- `evidence/pytest-20261128-r3.log`：pytest 输出（47 passed）。
- `evidence/mutation-check-20261128-r3.log`：变异自证输出（8 个变异全部被测试抓住）。
- `evidence/sample-companies-100.json`：同一 seed 生成的 100 家企业样例输出。
- `evidence/selftest-setup-sh-20261128-r3.log`：`bash setup.sh` 的输出（自测的输出文件，
  写入即改变自身哈希，故不列入 MANIFEST 清单）。

## 技术约定

后端 Python 3.11+；金额一律以「分」存整数；配置与密钥只从环境变量读取；
不引入向境外发送数据的第三方 SDK。
