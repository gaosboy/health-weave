# Apple Health 渠道导入计划（v3.1，已确认）

| 单元 | 基线和依赖 | 交付 |
| --- | --- | --- |
| 1. `unified-health-model` | 派发基线 `1d03bfad143821de26ff9412f0edb29d18b82ba4`，现有 Language、Engine 和 ToolChain | 实现账户级 `HealthProfile`、字段级更新、独立 `Sleep` 及既定测量和活动模型，更新统一设计并独立验收。[单元规格 v3.1](unified-health-model/unit-spec.md) |
| 2. `apple-health-service` | 派发基线 `47ee3043bed0a1a40df9ea87c9274a40660b4aaf` 已合入独立验收通过的模型 | 本地 HTTP 服务、活跃账户列表、Apple 用户关联、MD5 校验、渠道整合器、API 参考和模拟脚本。[单元规格 v3.1](apple-health-service/unit-spec.md) · [HTTP 契约 v2](apple-health-service/api-contract.md) |

初审确认 v3.1 后按顺序推进两个单元。每个单元的独立评估会话先冻结契约和测试，再由开发会话提交确切 Git 候选供验收。服务单元基于验收后的模型，验收从 HTTP 请求一路核对到公开的档案、睡眠与健康查询，并核对全过程的 Account 归属。

1. 冻结档案字段、来源证据、睡眠事件与阶段关联、时间及聚合语义、撤回和离线重建契约。更新 `docs/design/health-model.md` 等相关设计和注册，完成独立模型测试。Apple Health 的语义决定新契约，Oura 整合器升级由后续任务处理。
2. 实现 Apple Health Link、渠道模型和存储，复用加密归档、运行锁、渠道修订与离线恢复。将 Apple Health 映射到已验收的实体，并走现有整合回执、关联与撤回流程。
3. 实现 HTTP CLI、活跃账户查询和配对绑定，验证上传请求体 MD5、账户归属与响应契约。交付 HealthKit 引用、API 参考与合成客户端。
4. 用两个合成账户验证从查询、关联、上传、读取档案，到撤回及离线重整合的全流程。运行全套测试、依赖检查和合成演示，检查差异和暂存内容并本地提交。

本轮计划为复杂信号、路线、临床、营养及药物对象提供完整渠道导入。它们的统一实体候选和独立验收边界记录在[模型规格](unified-health-model/unit-spec.md#后续领域模型)，后续按实际消费场景启动。
