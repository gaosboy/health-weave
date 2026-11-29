# Oura 开放平台资料

[openapi.json](openapi.json) 是原始 OpenAPI 快照，快照标识为 1.43，`info.version` 为 `2.0`。SHA-256：`235e5f2f762756fc37ea24a894d184a4cdb92743c7d2b909b13ace924bd8a73d`。

实现接入前，核对[官方文档](https://cloud.ouraring.com/v2/docs)的资源、scope、分页、更新/删除和限流要求，记录实际使用的 API 与映射版本。Oura 接入尚未实现。

原始规范保留原样，直接查阅 JSON 与官方文档，不维护重复导出。JSON 语法检查：

```sh
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
```

语法检查不代表完整 OpenAPI 语义校验或平台联调。
