# 来源接入

[English](source-integration.md) · [入口](../../AGENTS-zh.md)

修改 Link/Merge、OAuth、映射、同步或平台规范时读取。

开发拆项与案例参考见 [Oura 绑定及数据同步接入用例](oura-integration-case-zh.md)，逐项说明可复用的开发项、工程边界与验收要点。本指南定义共用规则，案例不能替代当前运行能力与限制。

## 平台依据

实现 Link 前阅读本地规范并核对官方文档。记录快照、API、mapper 版本及差异，不能根据目标设计或接口存在就推断已支持。

| 来源 | 本地资料 | 官方资料 | 当前范围 |
| --- | --- | --- | --- |
| Oura | [快照说明](../oura-api/README.md)、[OpenAPI](../oura-api/openapi.json)、[绑定/schema](../oura-api/binding.md) | [v2 文档](https://cloud.ouraring.com/v2/docs) | OAuth/刷新、完整 19 资源渠道采集、已提交修订映射及统一整合；使用合成验证，真实操作需授权 |
| WHOOP | [快照说明](../whoop-api/README.md)、[OpenAPI](../whoop-api/openapi.json) | [API 文档](https://developer.whoop.com/api/) | 连接器未实现，仅提供模型设计输入；partner 接口不代表普通 OAuth 可访问 |

Apple Health 同样为统一模型提供依据（HealthKit 方法、分类、correlation 及原生产生身份），未实现 Apple 连接器。

保留原始规范。修改时验证 JSON、引用及可用的 OpenAPI 语义，不进行无关全文件格式化。JSON 解析不等于完整 OpenAPI 校验；WHOOP 已知缺项见快照说明。

## 采集与整合不变量

仅 Link 管理平台账号、凭据、原始协议、采集、归档、私有类型化渠道模型/存储及映射。业务解析前持久化加密原始字节与上下文，再原子提交完整渠道修订、页回执和映射 outbox。映射只读取已提交渠道版本，不能使用仅在 HTTP 内存中的 DTO。Engine 准备统一候选、调用 Merge、提交统一数据及回执后才确认 outbox。Merge 不调用 Link、访问凭据或写存储。

完整保留 Oura 全部 19 个资源，包括嵌套字段、显式 null/缺失/零、未知附加字段/枚举、元数据及未解码信号。验证已知结构；身份不可用或自然键样本冲突使页失败并保留证据。仅渠道支持的字段留在私有模型，不能用任意平台 JSON 绕过统一实体类型。

每个连接、批次、来源头、候选分组及提交均限定 Owner。保留证据哈希、来源修订、mapper/Merge/策略版本、单位转换、字段血缘及选择理由。分别建模授权缺口、无数据、不可评分和字段缺失。

处理分页、更新、删除证据、重复、部分失败、重试和恢复。空响应不代表删除，迟到旧修订不能覆盖新值或 tombstone。同修订不同内容属于冲突。使用已提交来源头加批次变更整合，不能只整合最后一页。来源选择和策略重建保持实体 ID 稳定。

归档/渠道失败不能推进采集。映射/Merge/核心提交失败保留已提交渠道数据及待处理 outbox；采集可前进，但已整合来源头和 `integrated_through` 不前进。按 Owner/连接/资源/窗口类型/时区分别维护连续 `collected_through` 与 `integrated_through`，快照不声称历史覆盖。离线恢复孤立归档/页并校验终页切片链，再用核心回执排空 outbox。

按注册表资源 → 有界切片 → 游标页顺序处理，只保留一页在途，不预取。每次游标请求保留过滤条件，验证终页/空页/重复/循环 token，限制请求、字节、重试、拆分预算及映射块大小。游标指纹、页记录及整合积压保存在磁盘。每连接运行租约防止重叠运行；HTTP/退避不持有运行写锁。请求前分配获取顺序，提交 guard 内重查连接活跃状态及 Owner。获取顺序不是上游修订，不能识别新请求返回的陈旧数据。修改事务或恢复时另读[运行数据](runtime-data-zh.md)。

## Oura 授权边界

Oura 凭据、会话、Token 及平台 ID 留在 Link 的独立授权库。Engine 通过公共授权操作调用可选 AuthorizationAdapter。用户交互在本地终端进行，智能体不得收集 Secret 或带 code 的回调 URL。凭据操作不通过通用 JSON 分发开放。

保留各 Account 独立授权、Owner/连接身份、会话固定服务器及 wire scope、state/PKCE/issuer 校验和安全错误分类。绑定与恢复细节见[绑定/schema](../oura-api/binding.md)，modern/legacy 差异见快照说明。健康同步使用选定资源；授权请求不携带 scope，由用户在 Oura 页面自主选择。绑定不提供资源/权限筛选，sync 的 `items` 仅筛选采集。验证身份仍需个人资料访问，但不得因此在授权 URL 注入该 scope。未指定的申请范围与实际授予范围分别记录，旧授权不会自动扩大。新绑定默认 Cloud（`legacy`），复用应用时也如此；modern 需显式选择。Cloud 可跳转新版授权服务；可选 callback issuer 使用固定精确白名单（Oura modern issuer 与历史 Cloud 值），显式 modern 仅接受自身 issuer。回调接收器与 Link 使用同一策略，保留 state/PKCE 校验，不从回调参数派生 Token 端点。未知授权保持未知；通过实际 API 响应核验身份和资源访问，不单凭 Token scope 元信息拒绝，真实端点拒绝仍安全报错。刷新在网络前持久记录单次使用尝试，使用绑定固定服务器对并原子保存轮换，结果不确定时要求重新授权。尚未实现撤销和共享 Secret 轮换；健康 purge 不撤销授权。

真实授权和同步需另行取得用户授权。客户端认证诊断同样需显式授权，使用合成无效 code，不得在正常绑定中自动执行。验证使用平台替身和临时存储，不将真实凭据写入夹具或日志。
