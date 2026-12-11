# 验证

[English](verification.md) · [入口](../../AGENTS-zh.md)

选择检查或验证变更时读取。通过[测试索引](../../tests/README.md)选择聚焦测试，确认实际输出后再声明成功。

任意功能开发或行为变更还须由当前单元的独立评估 Session 给出结论。按[独立开发与评估指南](independent-evaluation-zh.md)在实现前确定验收用例，确切候选取得 `PASS` 后方可进入下一单元。

## 环境与基础命令

Python 3.11+，当前文件锁支持 macOS/Linux。在仓库根目录使用唯一项目 `.venv/`。环境缺失或安装元数据变化时创建/安装：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

实现变更交付前运行相关测试及完整测试集：

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m pip check
.venv/bin/health-weave --runtime-dir "$PWD/.runtime/demo" demo
```

合成演示复用账户/连接，产生三条静息心率（60、70、80 bpm），均值 70 bpm。检查返回的 HTML 报告和清单存在且可用，生成产物保持忽略。不得把真实授权或默认运行目录重置用作冒烟检查。

平台快照变更还需运行：

```sh
.venv/bin/python -m json.tool docs/oura-api/openapi.json > /dev/null
.venv/bin/python -m json.tool docs/whoop-api/openapi.json > /dev/null
```

同时验证本地引用和可用的 OpenAPI 语义。JSON 语法检查不等于 OpenAPI 有效性，WHOOP 缺少 `info.version` 的情况见[快照说明](../whoop-api/README.md)。

## 按影响选择检查

- 模型、Engine、同步及存储：账户范围、加密/缺密钥、映射失败、回滚、恢复、幂等、来源修订/删除、选源及组件替换。
- 应用：固定分析快照、缓存/发布、CLI/API/Skill 行为及共享资源。
- OAuth：平台替身、临时密钥/存储、回调/错误处理、端点/scope 配对及迁移/恢复行为。
- 打包/安装变更：可编辑安装、依赖一致性、脱离源码执行 wheel、随包资源和消费 Skill 内容。使用外部临时目录，不在项目留下额外环境或构建残留。
- 纯文档变更：本地链接（变更涉及锚点时包括锚点）、目录索引、双语一致性、README 语言规约，以及与当前代码/运行说明的一致性。不执行无关真实平台操作。

框架测试不验证真实 OAuth、平台分页、Token 轮换、完整删除或所有 keyring/平台组合。相关时报告这些限制。新增能力声明须有实现依据，不能只引用目标设计。

提交前审查最终差异和暂存内容，运行 `git diff --check`，检查最终 Git 状态。记录命令/结果及未运行检查。交付约定见[交付](delivery-zh.md)。
