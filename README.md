# SkillLab

**给 Codex 和 WorkBuddy 的本地技能台账与对照评测工具。** 只用 Python 标准库和浏览器，可以在离线环境下盘点技能、复核版本变化、回放选技题和比较同一道题的两份结果。

**Local skill inventory and paired evaluations for Codex and WorkBuddy.** Start with a synthetic demo. No account, server, package installer or API key required. Local scans and evaluation data stay outside the Git release set.

![SkillLab 合成示例预览](docs/preview.png)

## 先看示例

使用 Python 3.12 或更高版本。在仓库根目录执行以下命令，然后打开 `outputs/demo.html`。

```sh
python -B -X utf8 lab.py demo
```

示例在临时目录里生成虚构的技能入口、同名差异、候选卡和评测记录，不读取你的技能目录。示例中的分数只用于演示如何计算。直接打开仓库中的模板文件只会看到空白台账。

## 三个最常用的操作

| 需求 | 命令 | 结果 |
| --- | --- | --- |
| 盘点本机 | `python -B -X utf8 lab.py scan` | 读取可用目录，生成 `outputs/SkillLab.html` |
| 查看基线变化 | `python -B -X utf8 lab.py status` | 最近一次快照编号、记录数和差异摘要 |
| 重新生成页面 | `python -B -X utf8 lab.py render` | 用已保存的本机快照重建，不访问模型 |

Windows 使用 `python` 或 `py -3`，macOS 和 Linux 可用 `python3`。核心程序只依赖标准库。可选的外部小样仅针对经过人工审核的 Windows 环境。

### 看懂证据层次

- **仅在盘**　指定目录里找到了技能文件。默认检查当前用户的 Codex 用户技能、共享技能、系统技能、插件缓存及 WorkBuddy 个人目录和分组。两端同名不会自动相互覆盖。
- **可见**　来自独立采集的 Codex 会话入口清单。没有导入清单时，只显示磁盘结果。WorkBuddy 目录存在不能证明宿主已启用。
- **选技评测**　比较实际选择和可接受答案。菜单选择题与日常自动触发分开记录，`-` 表示无需专项技能。
- **局部行为**　小样通过只能说明特定输入和受检脚本表现符合预期。未配置、过期或跳过的结果不算通过。
- **实际增益**　用同题、同环境和可验证标准比较 A 与 B。返回值包含逐题变化，不能只看平均分。

## 从盘点开始

第一次扫描后核对页面。若要设置版本对照起点，执行 `lab.py pin` 并附上 `status` 的完整编号。盘点不到任何技能时仍可浏览空页面，不能用空目录覆盖一份有内容的基线。更新前请另行备份实际技能文件，指纹不能恢复源代码。

可选会话清单只含名称和带时区的采集时间。请用当前宿主分页列出的真实名字替换示意值，并保存到 `local/host.json`。遇到同名、缺失或权限不明的情况，先保留原状。

```json
{"source":"Codex skills.list","observed":"2026-01-01T10:00:00+08:00","names":["sample-format","sample-compare"]}
```

也可通过 `python -B -X utf8 lab.py scan --host local/new-host.json` 导入。采集时间与扫描时间分别记录。后续扫描会沿用最后一次导入的清单，无法替客户端完成自动发现。

### 搜索与显式调用

在「技能台账」搜索 `sample-format` 时，完整同名排在最前面，其次是名称中含有该词的入口。只在使用边界、仓库、权限等字段提及它的条目仍会保留，旁边会显示匹配原因。搜索忽略大小写，导出摘要遵循当前筛选范围和顺序。

选择「仅显式调用」可查看声明需点名调用的入口。扫描识别 `SKILL.md` 中的 `disable-model-invocation: true`，也识别大小不超过 64 KiB 的 UTF-8 `agents/openai.yaml` 中下列缩进写法。只读取普通文件中的直接子键，不解析完整 YAML。此标记说明配置声明，实际能否使用仍需核对宿主。

```yaml
policy:
  allow_implicit_invocation: false
```

在 Codex 用户或共享技能目录中，主技能下有独立名称且声明仅显式调用的别名（例如 `main/old/SKILL.md` 或 `main/skills/old/SKILL.md`）即使未列入会话清单，也会保留「仅在盘」记录和文件指纹。未列出的普通子目录和示例不单独登记。多个嵌套入口的目录同名时，编号会加上所在目录以区分来源，原先按旧编号填写的规则或复核意见需重新核对。

### 本地扩展

| 本地文件 | 用途 |
| --- | --- |
| `local/candidates.json` | 候选清单，参照 [示例](examples/candidates.json)。仓库填 `owner/repo`，只代表来源 |
| `local/settings.json` | 分类、用法、排除场景、依赖提醒和分工，见下例 |
| `local/selection.json` | 可选选技记录，包含 cases、answers、source、date 和 catalog。catalog 是排序后名称数组的 inventory.digest 值 |
| `local/comparison.json` | 可选对照记录，包含 suite、run 和被测技能的完整 sha，导入前确认脱敏 |
| `local/state/` | 当前快照、基线、历史变化、复核意见、小样记录 |
| `local/experiments/` | 本地冻结的题目、配对输出和结果 |
| `outputs/` | 本地离线页面，包含盘点信息，不要公开 |

```json
{
  "rules": {
    "Codex/用户/sample-format": {
      "group":"文档",
      "use":"统一表格日期",
      "avoid":"不猜测缺失值",
      "scope":"本地草稿"
    }
  },
  "dependencies":{"sample-format":"核对格式化工具是否可选"},
  "boundaries":[["日期处理","缺失值留空。","格式化工具","不得猜测时区。"]]
}
```

### 复核意见

在页面里记录建议，再导出复核单。浏览器草稿随本地文件路径和快照变化，重要内容请及时导出。将文件置于 `local/`，先执行 `python -B -X utf8 lab.py review local/review.json` 预览。确认后附加 `--confirm` 和终端给出的完整摘要。改动过的条目需要重新核实。登记意见不会安装、停用、删除或同步技能。

## 复现一次评测

```sh
python -B -X utf8 lab.py menu examples/menu.json examples/picks.json
python -B -X utf8 lab.py pair examples/suite.json examples/answers.json
```

示例的三道选技题中有两道命中，配对示例中 A 组通过一题、B 组通过两题。选错另一个技能时，按多类计分同时出现一次误选和一次漏选。单题的 `must` 为多组词，每组至少包含一种可接受的写法；`avoid` 为禁止出现的字面文本。关键词不能替代语义、审美或安全审查。

要做自己的实验，先复制题库到 `local/`，设置唯一 id 和可见且有指纹的目标技能。执行 `lab.py plan local/suite.json`，把生成的 A、B 两份题面分别交给条件一致的独立会话。A 不用该技能，B 明确使用。将原始答卷与环境说明分别填入实验目录的 `answers.json`。再执行 `lab.py record 实验编号`。程序不会代你调用模型。重复运行请使用独立批次，保留失败样本、耗时和返工数据。可选 ms、tokens、corrections 各含 A、B 两个按题排列的非负整数数组。复核意见按题号填写，例如 `{"review":{"day":{"A":true,"note":"复核原文后确认格式可接受"}}}`。原始自动判定仍会保留。

### 可选脚本探针

默认 `scan` 不执行任何被盘点的技能。仅主动运行 `probe` 或 `refresh` 才尝试固定小样。默认没有信任指纹，会跳过并返回 2。不要为了跑通测试自动导入陌生指纹。参见 [安全边界](SECURITY.md)。

## 维护与验证

```sh
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 tools/check_repo.py --head
```

第一条中的页面搜索测试在有 Node.js 时运行，缺少时会标记跳过。第二条在 Git 克隆里检查提交树。源码包不带 Git 元数据时只运行第一条。了解 [协作流程](docs/agent-workflow.md)、[贡献说明](CONTRIBUTING.md)、[版本记录](CHANGELOG.md)。社区参考在 [sources.json](sources.json)，包括 Skillshare、Vercel Skills、Agent Skills 评测和 SkillsBench。

本项目没有捆绑第三方技能、真实工作区和个人运行记录。仓库尚未指定开源许可证，公开可读不代表已授予重用或再分发许可。


## 参与维护

[Agent 协作规范](AGENTS.md) · [Git 工作流](docs/agent-workflow.md) · [贡献说明](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [安全与隐私](SECURITY.md)

本地发布前按路径核对暂存区和敏感数据边界。以下命令仅检查代码仓库，不部署服务或变更远程设置。

~~~sh
python -B -X utf8 tools/test_check_repo.py -v
python -B -X utf8 tools/check_repo.py --head
~~~
