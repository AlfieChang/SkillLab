# 贡献说明

请先阅读 [Agent 工作流程](docs/agent-workflow.md) 和 [安全说明](SECURITY.md)。报告问题只用合成输入，给出复现步骤、预期结果和已验证的平台。不要附真实盘点页。

1. 一个分支处理一个问题。改动功能先写能复现问题的测试。
2. 运行 README 的离线测试和示例。修改界面时核对合成示例、空白状态、移动端与控制台。
3. 选择需要的文件暂存。引入源码路径时同步修改 .gitignore 和 tools/check_repo.py 的允许清单，解释原因。
4. 核对暂存文件及文本，运行 `git diff --cached --check` 和 `python -B -X utf8 tools/check_repo.py`。不要绕过敏感文件保护。
5. 用仓库模板提交改动说明、实际测试、已知限制和撤销方法。


另运行 python -B -X utf8 tools/test_check_repo.py -v，验证暂存区、异常路径与隐私边界。
