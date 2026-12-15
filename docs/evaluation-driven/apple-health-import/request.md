# Apple Health 渠道导入需求（v3，待确认）

## 原始需求

> 现在要接入 Apple Health 渠道的数据导入。
> 由于 Apple Health 不支持Open API对接，只能通过iOS App读取数据，所以Apple Health渠道是一个C/S架构，Health-weave启动一个运行在本地的API服务，用于接收数据；HealthWeave iOS App获取授权后，读取全量Health数据，并调用API把数据同步到Health-weave的数据模型中。
>
> 这一轮开发只完成Apple Health渠道数据API服务。
> 接收数据的API服务与其他渠道的适配器遵守相同的规约和流程，根据Apple Health渠道数据模型设计规划API参数和树结构，本地存储的渠道数据模型，整合器，等。
>
> 你要编写一个模拟iOS App调用数据API的脚本，辅助测试和验证。
>
> 设计渠道数据模型和API时要充分调研Apple Health的数据模型设计和数据结构。

## v2 修订

- 本机及显式启用的受信局域网使用 HTTP。增加查询活跃 Health Weave Account 的接口，供 iOS 选择。
- iOS 使用 Apple 用户标识关联现有 Health Weave Account，每次上传明确指定目标 Account ID。Apple 官方提供的标识来自「通过 Apple 登录」。设计采用本地配对确认关联，模拟客户端使用合成身份。
- 明确定义每个 API 的响应、状态码和错误结构。上传对实际请求体计算 MD5，服务先校验，再进入归档及整合流程。
- 身高、体重等进入对应账户的健康档案。保留测量历史与来源，并检查抽象模型是否会让应用误解数据语义。
- 为需要扩展的统一模型安排独立开发单元，优先满足 Apple Health，更新统一模型设计文档。Oura 整合器由用户后续单独升级。

## v3 修订

- 用户确认其余 v2 设计可以执行，并提出两项模型调整。
- `HealthProfile` 是每个 Account 下独立保存的健康档案。各项身体指标用独立的类型化字段表达，按各自来源和时间更新。
- 睡眠用独立的 `Sleep` 统一实体表达，由模型规格定义单次睡眠记录、阶段和评估关系，以及 Apple Health 整合依据。

## 交付范围

- Health Weave 本地 HTTP 接收服务，包含账户查询、关联账户、签名校验和串行上传。iOS 从活跃账户列表选择目标，本地配对凭证在绑定后限定到该连接。
- 依据 HealthKit 官方文档设计按对象类型组织的版本化 API、请求和记录树、渠道数据库及整合器。接收 App 能读到的历史样本、日摘要及特征快照，支持显式删除和后续增量。渠道模型完整保留客户端提交的对象，按已验收的统一实体与语义映射。其余对象保留用于日后重整合。
- 模拟 iOS 脚本通过真实 HTTP API 模拟账户查询、绑定和签名上传。测试覆盖账户归属、MD5、响应、原始归档、渠道修订、整合、重试、恢复和清理。
- iOS App、真机授权和读取由后续开发完成。当前验证使用合成数据和临时运行目录。

本轮方案见[计划 v3](plan.md)、[统一模型规格 v3](unified-health-model/unit-spec.md)和[接收服务规格 v3](apple-health-service/unit-spec.md)。
