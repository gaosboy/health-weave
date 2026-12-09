# 来源接入

[English](source-integration.md) · [入口](../../AGENTS-zh.md)

修改 Link/Merge、OAuth、映射、同步或平台规范时读取。

## 平台依据

实现 Link 前阅读本地规范并核对官方文档。记录快照、API、mapper 版本及差异，不能根据目标设计或接口存在就推断已支持。

| 来源 | 本地资料 | 官方资料 | 当前范围 |
| --- | --- | --- | --- |
| Oura | [快照说明](../oura-api/README.md)、[OpenAPI](../oura-api/openapi.json)、[绑定/schema](../oura-api/binding.md) | [v2 文档](https://cloud.ouraring.com/v2/docs) | 仅 OAuth 绑定，无健康 mapper/同步 |
| WHOOP | [快照说明](../whoop-api/README.md)、[OpenAPI](../whoop-api/openapi.json) | [API 文档](https://developer.whoop.com/api/) | 未实现；partner 接口不代表普通 OAuth 可访问 |

保留原始规范。修改时验证 JSON、引用及可用的 OpenAPI 语义，不进行无关全文件格式化。JSON 解析不等于完整 OpenAPI 校验；WHOOP 已知缺项见快照说明。

## 采集与整合不变量

仅 Link 管理平台账号、凭据、原始协议、采集、归档及映射。原始响应字节先可靠归档，再返回映射候选或提交活数据。Merge 消费统一候选并返回提案，不调用 Link、访问凭据或直接写存储。

每个连接、批次、来源头、候选分组及提交均限定 Owner。保留证据哈希、来源修订、mapper/Merge/策略版本、单位转换、字段血缘及选择理由。分别建模授权缺口、无数据、不可评分和字段缺失。

处理分页、更新、删除证据、重复、部分失败、重试和恢复。空响应不代表删除，迟到旧修订不能覆盖新值或 tombstone。同修订不同内容属于冲突。使用已提交来源头加批次变更整合，不能只整合最后一页。来源选择和策略重建保持实体 ID 稳定。

归档、映射或提交失败不得推进有效来源头。保留可恢复证据及幂等回执，独立批次应仍可恢复。修改事务或恢复时另读[运行数据](runtime-data-zh.md)。

## Oura 授权边界

Oura 凭据、会话、Token 及平台 ID 留在 Link 的独立授权库。Engine 通过公共授权操作调用可选 AuthorizationAdapter。用户交互在本地终端进行，智能体不得收集 Secret 或带 code 的回调 URL。凭据操作不通过通用 JSON 分发开放。

保留各 Account 独立授权、Owner/连接身份、会话固定服务器及 wire scope、state/PKCE/issuer 校验和安全错误分类。绑定与恢复细节见[绑定/schema](../oura-api/binding.md)，modern/legacy 差异见快照说明。不要悄悄增加健康同步、刷新、撤销或 Secret 轮换，这些不是当前能力。健康 purge 不撤销授权。

真实授权和同步需另行取得用户授权。客户端认证诊断同样需显式授权，使用合成无效 code，不得在正常绑定中自动执行。验证使用平台替身和临时存储，不将真实凭据写入夹具或日志。
