# dashboard 开发提交 02（v1 草稿，待用户确认）

本轮从 `a503fe5af5e27a218a7e29f3cba3018aa4d520cf` 开始。精确候选为 `e0b6306c561e66a98fdf0c0c9132694cd02c1b07`。本说明另行提交。

- [已确认报告 01](evaluation-01.md) SHA-256 已核对为 `31c0034441c5b8c0b6c43779a981b6a9c8615af6ed64da1c9ea1360ae3bf5913`。
- [冻结契约 v1](evaluation-contract-v1.md) SHA-256 为 `25953feec306ddfe939ca9cc582012e9f430f9b9e012f3b1637f1c3e42ef3ca3`。用例和执行文件摘要与契约一致，评估文件未修改。

## R1 / C3 修复

仅仪表板启用内部 atomic_write 的 rollback_on_error 选项。原写锁与修订检查保持不变。在私有页面目录内用临时硬链接保留旧文件，原子替换并同步目录后移除链接。替换后同步失败时，原子恢复旧页或撤销首次发布，再尝试同步目录。错误仍通过原 CLI 失败路径返回。其他调用方默认行为、公共接口和 HTML 均未变。

## 开发验证

检出候选，在根目录使用项目 Python 和临时合成运行目录执行。

```sh
export PYTHONPATH="$PWD"
P=/Users/gaosboy/Projects/health-weave/.venv/bin/python
"$P" -m unittest discover -s tests -p test_dashboard_export.py
"$P" -m unittest discover -s tests/evaluation/dashboard
"$P" -m unittest discover -s tests -p test_applications.py
"$P" -m unittest discover -s tests
"$P" -m pip check
```

依次通过 3、9、8、284 项，依赖检查无损坏。冻结 A3 覆盖替换失败与写锁。新增开发回归通过 CLI demo 建立临时数据，仅对页面目录 fsync 持续注入 EIO，并确认注入时 UTC 页面已经可读。修复前首次发布和刷新两个子例均失败。修复后均退出 1，返回 ok=false 和 RUNTIME_UNAVAILABLE。首次发布无残留文件，刷新时上海旧页字节不变。解除注入后新进程成功导出 UTC，仅留私有单文件。

按契约轮包脚本执行至浏览器暂停前，确认 core 与资源来自临时解包目录。合成 demo 三条记录均值 70 bpm，报告与清单存在，默认路径导出成功，UTC 最新日 2026-01-03。暂存差异空白检查通过。

## 限制

刷新需要输出文件系统支持硬链接，创建失败时保留旧页并报错。替换与回滚之间并发读者可能短暂看到新页。持续目录同步故障下已验证运行时路径恢复，不能保证断电后的磁盘状态。未模拟进程被强杀或回滚重命名本身失败。本轮未复测未改动的浏览器展示，未访问真实健康环境。待用户审阅后交独立验收。
