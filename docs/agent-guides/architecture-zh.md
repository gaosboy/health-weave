# 架构与契约

[English](architecture.md) · [入口](../../AGENTS-zh.md)

修改分层、公共类型、账户语义或组件装配时读取。

## 职责

- `core/language/`：可执行的 Python 模型、接口、单位及验证。配置只保存普通类型化参数，不建立自定义规则语言。
- `core/engine/`：账户、连接、同步、整合、查询、事务及恢复。调用注入的 Link/Merge，不管理全局插件或执行分析器。保留 `service.py` 和 `sync.py`，按实际实现需要再拆分。
- `core/adapters/`：来源与整合实现。每个来源自行管理平台账号、凭据及原始协议，适配器自行装配扩展。
- `core/toolchain/`：公共操作，应用健康读写通过此层进入 Engine。
- `core/applications/`：CLI、API、Skill、分析器及报告。应用侧装配并执行分析组件。
- `core/infrastructure/`：通用技术 I/O、加密及密钥库，不建立占位子系统。
- `core/bootstrap.py`：`bootstrap()` 仅装配依赖，不创建账户或发现插件。

适配器和应用分别在自己的 `plugins.py` 中显式装配扩展。组件声明 `contract_version="1"` 和组件版本，装配时校验接口及身份。Engine 接收装配后的实例，不发现、安装或加载插件。组件是受信任的 Python 对象，不是沙箱代码。

## 身份与健康契约

`Account` 是唯一账户模型。Owner 和调用者是同一实体的角色：`account_id` 拥有数据，`actor_account_id` 发起操作。即使维护其他家庭成员的数据，`self` 仍解析为调用者。连接、任务、查询、整合、重放、缓存和删除均保持 Owner 范围。平台账号由 Link 私有管理。

Language 定义公共健康模型；应用不得建立第二套平台形状的健康模型或直接读取存储表。保留字段来源、单位转换、测量方法及选择理由。区分字段缺失、显式 null、零、待评分/不可评分、授权不足和无数据。不能把名称相似的测量或平台评分视为可互换。

当前只实现静息心率和步数标量 Observation 类型，演示及分析器使用静息心率。目标模型中的睡眠、训练、评分和 HealthProfile 尚未实现。

## 聚焦资料与检查

- 职责和兼容性变更阅读[架构](../design/architecture.md)；实体、字段、时间或单位变更阅读[健康模型](../design/health-model.md)。
- 声明目标契约已实现前，查阅[运行能力](../design/runtime.md)。
- 分层、组件或核心实体改名时更新[名词表](../glossary.md)。
- 通过[测试索引](../../tests/README.md)选择边界、Language 和组件测试。涉及同步或应用行为时，另读对应任务指南。
