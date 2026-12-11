# 架构与契约

[English](architecture.md) · [入口](../../AGENTS-zh.md)

修改分层、源码结构、公共类型、账户语义或组件装配时读取。

## 源码结构

| 路径 | 职责 |
| --- | --- |
| `core/language/` | 可执行模型、单位、校验和组件契约。`channel.py` 定义已提交渠道修订，`integration.py` 定义整合器入口、结果和查询上下文，`health/` 定义统一实体。 |
| `core/engine/` | 账户、连接、同步、查询、事务与恢复。`channel_sync.py` 计划采集，编排待办、恢复和离线重整合。`channel_integration.py` 负责关联查询与原子更新。`storage/` 定义核心数据库。`sync.py` 同时服务独立合成 Observation 流程。 |
| `core/adapters/` | `link/` 管理平台授权、协议、加密证据和私有渠道存储。`integration/` 按渠道组织整合器，每套整合器包含标准入口和领域规则。`merge/` 服务合成 Observation 流程。 |
| `core/toolchain/operations.py` | 绑定调用者的公共操作，提供授权、同步与恢复、统一健康和设备查询、整合及数据维护。 |
| `core/applications/` | `cli/`、`api/` 和 `skill/` 将请求适配到公共操作。`commands.py` 提供共享分发。`analyzers/`、`reports/` 与 `common/output.py` 负责分析、渲染与发布。 |
| `core/infrastructure/` | 共享 I/O、加密、密钥库、文件锁、回调处理和产物路径。 |
| `core/bootstrap.py` 与 `core/config.py` | 装配依赖和解析运行路径。账户初始化通过显式公共操作完成。 |

适配器和应用在各自的 `plugins.py` 装配扩展。组件使用受信任的 Python 实现，声明契约和组件版本。装配时校验所需方法、组件身份，以及每个启用的渠道模型是否恰好注册一个整合器。Engine 编排已装配的依赖，应用运行分析器和渲染器。

## 账户归属与整合

`Account` 是唯一账户模型。`account_id` 标识数据所属账户，`actor_account_id` 标识调用者，`self` 指调用者。连接、任务、数据、查询、缓存和清理均限定目标账户。

Link 保存完整渠道数据。Language 定义独立的统一健康和设备模型，应用通过 ToolChain 访问统一记录。保留来源证据、字段状态、测量语义、单位和转换规则。

渠道处理顺序为归档 → 提交渠道修订及待办 → 整合器 → 提交统一记录、关联及回执 → 确认待办。框架按单条已提交渠道记录生成类型化输出，每条输出均为单一来源。按稳定渠道记录 ID 和子键覆盖和撤回结果，分别跟踪采集与整合覆盖。

接口和 schema 变更需要显式版本。不支持的健康库 schema 应明确报错。显式重置健康数据时保留账户、连接和授权。

## 相关规约

- [架构设计](../design/architecture.md)与[健康模型](../design/health-model.md)定义完整契约和实体语义。
- [来源接入](source-integration-zh.md)定义规则分发、身份、持久化和恢复要求。
- 声明功能已实现前核对[运行能力](../design/runtime.md)。层、组件或实体改名时更新[名词表](../glossary.md)。
