# WHOOP 开放平台资料

[openapi.json](openapi.json) 是用户提供的 OpenAPI specification，本次准备工作原样纳入版本管理，没有重新下载或改写内容。[WHOOP API 官方文档](https://developer.whoop.com/api/)是接入时核对资源、授权及最新平台要求的依据。

## 快照信息

- 核对日期：2026-11-26；不是声明原文件的发布时间或下载时间。
- 标题：WHOOP API；OpenAPI 格式版本：3.0.1。
- 文件包含 22 条路径，45 处 `$ref`；本地引用均可解析。
- SHA-256：`de135299f59318bf87700fa8b9c9d439a72804a1f53d9b636f2762852364cc06`。

## 使用范围

规范同时包含普通用户 OAuth 资源、v1/v2 活动 ID 映射和 trusted partner 资源。首期用户健康数据接入关注 profile、body measurement、cycle、sleep、recovery 和 workout；不能据完整文件推断普通用户授权具备 partner 权限。官方文档将这两类授权分别说明。

实施 Link 前核对版本、scope、分页、更新/删除、限流及事件语义，另行形成映射与能力清单。本次尚未实现 WHOOP 接入，也未执行真实授权或 API 请求。

## 已验证与限制

已通过 JSON 解析和本地 `$ref` 解析检查。原文件的 `info` 未提供 OpenAPI 要求的 `version` 字段，因此不能称为已通过完整语义校验；当前环境也未安装 OpenAPI 语义校验工具。保留原文件，并在接入前核对官方规范、记录缺项处理方式，不自行编造平台版本。

JSON 语法检查命令：

```sh
python3 -m json.tool docs/whoop-api/openapi.json > /dev/null
```

根目录 `scripts/export_openapi.py` 当前的默认输入和输出说明针对 Oura；本阶段不使用它生成 WHOOP 文档。
