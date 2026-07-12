<div align="center">

<img src="tethys_desktop/resources/tethys_icon.png" alt="Tethys Logo" width="120" />

# Tethys: reproducible soundscape analysis

**可复现的声景生态与生态声学分析系统**

Research software · Python 3.9 · Windows / Linux x86_64 · MIT License

[摘要](#摘要) · [系统架构](#系统架构) · [Methods](#methods) · [快速开始](#快速开始) · [复现性](#复现性与验证) · [Data availability](#data-availability) · [文档](#文档导航)

</div>

---

> 本页采用 Nature 风格的科研软件叙事结构，强调短摘要、正文内图示、可复现方法以及独立的数据与代码可用性声明。它用于论文配套代码仓库，不替代 Nature 的正式[稿件格式要求](https://www.nature.com/nature/for-authors/formatting-guide)和[报告与可用性政策](https://www.nature.com/nature-portfolio/editorial-policies/reporting-standards)。

## 摘要

环境录音包含生物声、人为声、气象背景与设备噪声，跨算法处理易造成参数漂移和结果不可追溯。Tethys 将生态声学指标、声音识别、谐波与时间特征、分段及敏感性分析整合为配置驱动流水线。科学计算集中在共享核心层，带检查点的编排器保存运行编号、配置归档、中间结果和主结果。Python、REST/WebSocket 与桌面端复用同一实现，为大规模声景研究提供可审计、可恢复和可重复执行的软件基础。

## 研究范围与主要贡献

Tethys 是研究软件而不是单一统计模型。它将音频计算、模型推理、工作流恢复和质量审计分离，使同一组科学实现可被命令行、API、桌面端和高性能计算脚本复用。

| 能力域 | 主要内容 |
| --- | --- |
| 生态声学指标 | 基于 scikit-maad、librosa 与 SciPy 的时域、频域和声景指标，支持按频带输出 |
| 声音识别 | BirdNET 鸟类声音识别与 YAMNet AudioSet 声音事件分类 |
| H-T 指标 | Fourier Balance 谐波拓扑指标与基于谱通量新颖度的时间事件指标 |
| 分段分析 | 同一次运行中生成全录音结果与逐时间段结果，并支持分段参数覆盖 |
| 敏感性分析 | 网格搜索、贝叶斯优化、Morris 筛选、Sobol 指数和共线性审计 |
| 批处理与恢复 | 批次中间结果、检查点续算、失败文件登记、配置归档和结果聚合 |
| 多接口使用 | Python API、示例脚本、REST/WebSocket API 与 Vue 3 桌面端 |
| 结果输出 | Excel、Pickle、JSON、CSV 及分析图表 |

## 系统架构

<p align="center">
  <img src="docs/Architecture/nature_main_architecture.png" alt="Tethys computational architecture" width="820" />
</p>

**Figure 1 | Computational architecture of Tethys.** Audio files and JSON configuration enter a fault-tolerant orchestration layer. Reusable signal-processing backends and analyzers generate traceable intermediate and master outputs, while sensitivity analysis and validation remain explicit quality-control layers.

### 分层职责

| 层级 | 路径 | 职责 |
| --- | --- | --- |
| 科学计算层 | `tethys_system\analyzer\`、`tethys_system\core\` | 音频特征、生态声学指标、H-T 指标和模型推理 |
| 科学分析层 | `tethys_system\analysis\` | 敏感性、共线性和统计分析 |
| 编排层 | `tethys_system\pipeline\` | 文件发现、分析器调度、批处理、断点续算和聚合 |
| 服务层 | `tethys_api\` | 配置、任务、项目、文件系统、预览和状态接口 |
| 交互层 | `tethys_desktop\` | Vue 3 界面、桌面窗口和资源文件 |
| 质量层 | `tests\` | 单元测试、集成测试和回归测试 |

详细设计见 [中文架构文档](docs/Architecture_CN.md) 和 [架构深度文档](docs/Architecture/01_System_Overview.md)。

## Methods

### 输入与配置

系统以 WAV 音频和 JSON 配置为主要输入。配置明确记录分析器启停状态、频谱参数、模型阈值、地理信息、分段策略、批大小、并行度和输出格式。示例配置位于 `examples\config.json`，研究预设集中在 `defaultconfig\`。运行时参数不应写入科学计算代码，以保证同一代码版本可重放不同实验条件。

### 计算与编排

`tethys_system\core\` 提供共享信号处理后端，`tethys_system\analyzer\` 负责单文件指标与模型推理，`tethys_system\pipeline\orchestrator.py` 负责文件发现、批次调度、失败隔离、检查点和最终聚合。API 与桌面端仅调用这些既有计算所有者，不维护平行算法。具体公式、参数含义和理论依据见 [H-T 指标说明](docs/H_T_Metrics_CN.md)、[分段分析说明](docs/Segmented_Analysis_CN.md)和[理论文档](docs/Theory.md)。

### 可追溯性与质量控制

每次运行保存运行编号、配置哈希、配置归档、批次中间文件、检查点和失败文件记录。最终 Excel 与 Pickle 结果由同一批次数据聚合生成。敏感性、共线性和鲁棒性分析保留在 `tethys_system\analysis\`，避免将参数选择与基础指标实现混合。测试覆盖核心后端、分析器、编排、检查点、分段、API 相关服务和回归场景。

## 仓库结构

<details>
<summary><strong>展开源码与文档目录</strong></summary>

```text
tethys-dynamics\
|-- tethys_system\
|   |-- analyzer\
|   |-- core\
|   |-- analysis\
|   |-- pipeline\
|   |-- postprocess\
|   `-- utils\
|-- tethys_api\
|-- tethys_desktop\
|-- tests\
|-- examples\
|-- defaultconfig\
|-- docs\
|-- design\
|-- scripts\
|-- tools\
|-- hpc\
|-- build.py
|-- launcher.py
|-- tethys.bat
|-- setup.py
|-- setup.bat
`-- setup.sh
```

</details>

## 快速开始

### 环境要求

| 项目 | 建议 |
| --- | --- |
| 操作系统 | Windows 10/11 |
| Python | 3.9，与仓库内 TFLite Runtime wheel 匹配 |
| 环境管理 | Anaconda 或 Miniconda |
| Node.js 与 npm | 仅构建桌面端前端时需要 |
| 内存 | 最低 8 GB，批量分析建议 16 GB 或更高 |

### 1. 获取源码

在 GitHub 仓库页面复制 HTTPS 地址，然后执行：

```powershell
$repositoryUrl = Read-Host "Repository HTTPS URL"
git clone $repositoryUrl
cd .\tethys-dynamics
```

### 2. Windows 自动安装

```powershell
.\setup.bat
```

安装脚本会创建 `tethys-env`、安装核心与桌面端 Python 依赖、安装 Windows TFLite Runtime wheel，并以 editable 模式安装本项目。

### 3. 构建并启动桌面端

```powershell
cd .\tethys_desktop\app
npm install
npm run build
cd ..\..
conda run -n tethys-env python .\launcher.py
```

`launcher.py` 会寻找可用的本地 API 与前端端口，因此实际端口可能不同于默认值。也可运行 `tethys.bat` 使用 Windows 统一启动菜单。

### 4. 运行核心示例

```powershell
conda run -n tethys-env python .\examples\full_analysis_example.py
```

示例会读取 `examples\config.json` 和 `examples\data\`，执行两次流水线以验证首次分析与检查点恢复，并将结果写入 `examples\output\`。

### 5. 单独启动 API

```powershell
conda run -n tethys-env python -m tethys_api --host 127.0.0.1 --port 17890
```

启动后可访问 `http://127.0.0.1:17890/health` 检查服务状态，或访问 `http://127.0.0.1:17890/docs` 查看 OpenAPI 文档。

### 6. Python API

```python
from tethys_system.pipeline.orchestrator import Orchestrator
from tethys_system.utils.config import set_config_path

set_config_path(r"examples\config.json")

orchestrator = Orchestrator(
    input_dir=r"examples\data",
    output_dir=r"examples\output",
    project_name="tethys_demo",
    resume_latest=False,
)
result = orchestrator.run()

if result["status"] != "completed":
    raise RuntimeError(result)

print(f"[OK] Processed {result['processed']}/{result['total']} files")
print(f"[OK] Output: {result['run_info']['output_dir']}")
```

## 配置与输出

### 配置入口

| 路径 | 用途 |
| --- | --- |
| `examples\config.json` | 完整示例配置 |
| `examples\config_segmented.json` | 分段分析示例 |
| `defaultconfig\` | 快速扫描、鸟类多样性、H-T 验证、敏感性分析和出版级预设 |
| `defaultconfig\segmented_chord_template.json` | 分段和弦分析模板 |

配置的顶层结构为 `input`、`global` 和 `analyzer`。建议从最接近研究目标的预设复制配置，不要在计算代码中硬编码路径或参数。完整字段见 [配置说明](docs/Configuration_CN.md)。

### 输出契约

默认运行目录采用项目、站点和运行编号分层：

```text
<output_dir>\<project_name>\<site_name>\
|-- config_history\
`-- runs\<run_id>\
    |-- intermediate\
    |   `-- batch_<N>_results.<pkl|xlsx>
    |-- master_analysis_results.xlsx
    |-- master_analysis_results.pkl
    |-- tethys_checkpoint.json
    |-- tethys_batch_state.json
    `-- tethys_failed_files.json
```

当 `batch_output_format` 为 `pkl` 时，最终同时生成 Excel 与 Pickle 主结果；检查点文件用于恢复未完成任务。`Orchestrator.run()` 返回包含 `status`、`processed`、`total` 和 `run_info` 的字典。

## 复现性与验证

### 验证命令

修改模块后先运行最相关测试文件，确认通过后再运行完整测试集：

```powershell
conda run -n tethys-env python -m pytest -q .\tests\utils\test_checkpoint.py
conda run -n tethys-env python -m pytest -q
conda run -n tethys-env python -m pytest --cov=tethys_system
```

### 当前验证基线

| 项目 | 已验证结果 |
| --- | --- |
| 验证日期 | 2026-07-12 |
| 环境 | Windows、Conda `tethys-env`、Python 3.9 |
| 完整测试集 | 411 passed；6 个非阻断性第三方库或短音频警告 |
| 真实样例运行 | 1 个 WAV 文件，`status = completed`，`processed = total = 1` |
| 结果内容 | 主结果 1 行、252 列，Excel 与 Pickle 均成功生成 |
| 恢复行为 | 第二次执行跳过已处理文件，并从同一批次结果重新聚合 |
| 服务入口 | API 帮助、构建帮助和 `/health` 返回值验证通过 |

端到端运行只有在测试退出码为 `0`、处理状态为 `completed`、处理数等于总数、主结果存在且二次执行能够正确恢复时才视为成功。验证输出写入系统临时目录，不作为仓库资产提交。

### 解释边界

上述结果证明当前软件基线能够执行、聚合和恢复，但不构成生态学结论或模型外部有效性证据。使用 Tethys 撰写论文时，仍需独立报告采样设计、样本量、排除规则、空间和时间覆盖、随机化或盲法的适用性、统计不确定性、效应量、多重检验控制以及数据许可条件。

## 文档导航

| 文档 | 内容 |
| --- | --- |
| [文档总览](docs/README.md) | 完整文档索引 |
| [中文用户指南](docs/UserGuide_CN.md) | 安装、配置与日常使用 |
| [中文架构说明](docs/Architecture_CN.md) | 系统分层、数据流和模块职责 |
| [中文配置说明](docs/Configuration_CN.md) | JSON 配置字段与示例 |
| [中文 H-T 指标说明](docs/H_T_Metrics_CN.md) | 谐波与时间指标理论 |
| [中文分段分析说明](docs/Segmented_Analysis_CN.md) | 分段配置和输出契约 |
| [中文敏感性分析说明](docs/Sensitivity_Analysis_CN.md) | 参数敏感性流程 |
| [API 参考](docs/API_Reference.md) | REST 与 WebSocket 接口 |
| [HPC 部署指南](hpc/README.md) | 集群环境与任务提交 |

## Data availability

`examples\data\` 仅用于软件复现和接口测试，不代表任何论文的完整研究数据集。公开仓库只能保留来源明确、允许再分发且体积受控的样例音频。使用本系统产生论文结果时，稿件应另行说明原始音频、分析所需最小数据集、元数据和派生结果的访问方式，并提供数据仓库 DOI、登录号或明确的受限访问条件；大型研究数据不应直接提交到源码仓库。

## Code availability

生成分析结果所需的自定义代码、配置模板、测试和运行入口均由本仓库管理。论文分析必须固定到明确的 Git commit 或 GitHub Release，并同时保存实际配置文件、运行编号和配置哈希。正式投稿或发表前，应将对应 release 归档至可生成 DOI 的长期存储库，并在稿件中给出永久标识符及访问限制。当前仓库采用 [MIT License](LICENSE)，但第三方模型、样例音频和预编译 wheel 仍受各自许可约束。

## 引用与版本归档

论文应同时引用固定的软件版本和支持具体科学方法的原始文献。当前仓库尚未声明永久 DOI，因此不应将开发分支描述为不可变归档。发布论文配套版本时，建议添加 `CITATION.cff`，创建带版本号的 GitHub Release，将该 release 归档到 Zenodo 或 Code Ocean，并在代码可用性声明中记录 DOI、commit、配置文件和运行编号。

## Nature 投稿配套检查

| 项目 | 本仓库覆盖情况 |
| --- | --- |
| 简洁摘要与正文图示 | README 已提供摘要、Figure 1 和紧邻图注 |
| 生产级图件 | README 使用 1024 px PNG 预览；正式投稿仍需导出矢量或期刊要求的高分辨率图件 |
| Methods 与复现说明 | README 与 `docs\` 提供软件方法、配置和验证入口 |
| Data availability | 已提供仓库级声明；论文仍需补充研究数据 DOI 或访问条件 |
| Code availability | 已提供仓库级声明；论文版本仍需固定 release、commit 和永久 DOI |
| Reporting Summary | 取决于具体生态研究设计，必须在投稿时单独完成 |
| 统计、伦理与许可 | 必须按具体研究独立报告，不能由软件 README 代替 |
| 作者贡献、经费和利益冲突 | 属于稿件信息，应由作者团队在投稿文件中补充 |

## 仓库发布维护

<details>
<summary><strong>展开 GitHub 发布清单</strong></summary>

<br>

以下清单按“源码仓库可运行、可测试、可复现，同时避免上传本地生成物”的原则整理。

### 必须上传

| 分类 | 路径 | 发布要求 |
| --- | --- | --- |
| 核心源码 | `tethys_system\` | 完整上传，保留包结构与内置数据 |
| API 源码 | `tethys_api\` | 完整上传 REST、WebSocket、模型和服务代码 |
| 桌面端源码 | `tethys_desktop\` | 上传源文件与资源；不要上传依赖缓存 |
| 测试 | `tests\` | 完整上传单元、集成和回归测试 |
| 示例 | `examples\` | 上传脚本、配置和少量可授权样例音频；排除运行输出 |
| 预设配置 | `defaultconfig\` | 完整上传研究配置模板及说明 |
| 文档与设计 | `docs\`、`design\` | 上传文档、最终图表和可复现的图表生成脚本 |
| 项目说明 | `README.md`、`LICENSE` | GitHub 首页与 MIT 许可证 |
| 开发约定 | `AGENTS.md`、`GEMINI.md`、`CLAUDE.md` | 确认不含密钥、私人路径或内部信息后上传 |
| Python 环境 | `requirements.txt`、`requirements-desktop.txt`、`setup.py` | 保证核心、桌面端和可编辑安装可复现 |
| 安装脚本 | `setup.bat`、`setup.sh` | 分别支持 Windows 与 Linux x86_64 |
| 构建与启动 | `build.py`、`launcher.py`、`tethys.bat`、`tethys_desktop.spec` | 保留桌面端构建、启动和打包入口 |
| 测试配置 | `pytest.ini` | 保留测试发现与警告策略 |
| Git 规则 | `.gitignore` | 必须上传，并覆盖下方“不应上传”内容 |
| 离线运行时 | `tflite_runtime-2.5.0.post1-cp39-cp39-win_amd64.whl`、`tflite_runtime-2.5.0.post1-cp39-cp39-linux_x86_64.whl` | 当前安装脚本直接依赖，移动前必须同步修改脚本 |
| 运维脚本 | `scripts\`、`hpc\` | 上传可复用脚本、配置模板和说明文档 |
| Windows 辅助 | `create_shortcut.vbs` | 用于生成本机快捷方式；上传脚本，不上传生成的快捷方式 |

### 整理后再上传

- `tools\`：只上传可复用的 `*.py` 工具和必要测试夹具；排除 `.xlsx`、`.log`、诊断 `.txt` 和临时 `.json` 输出。
- `generate_sensitivity_report.py`：建议参数化输入与输出后移至 `scripts\reports\`，避免依赖本机已有的 `examples\output\`。
- `_birdnet_latlon_diag.py`：如需保留，应移至 `tools\diagnostics\` 或转换为正式测试，不建议作为根目录脚本发布。
- `examples\data\`：只保留体积小、来源清楚且允许再分发的样例音频，并在文档中记录来源与许可证。
- `docs\figure\`：保留最终图、源脚本和必要源文件；排除 `_err.txt` 等生成日志。
- `tethys_desktop\app\dist\`：源码仓库通常不提交；如需免构建分发，应放入 GitHub Release，而不是与源文件混合。

### 不应上传

- 密钥与本机配置：`.env`、`.mcp.json`、令牌、账号信息、绝对数据路径和私人服务器地址。
- 依赖与缓存：`node_modules\`、`__pycache__\`、`.pytest_cache\`、`.coverage`、`htmlcov\`。
- 构建与安装产物：`build\`、`dist\`、`tethys_system.egg-info\`、可执行文件和安装包输出。
- 分析生成物：`examples\output\`、`artifacts\`、批次结果、主结果工作簿、检查点、图表缓存和大型原始数据。
- 日志与临时文件：`error.log`、`error_log.txt`、`hpc\check_output.txt`、工具诊断输出和临时修复文件。
- 本机快捷方式：`Tethys Desktop.lnk`。
- 编辑器与代理状态目录：`.vscode\`、`.history\`、`.cursor\`、`.serena\`、`.claude\`、`.codex\`、`.gemini\`、`.qoder\`、`.taskmaster\`。
- 未纳入正式架构的试验目录：`TESTUI\`、根目录 `analysis\` 等应先审查、归档或迁移，再决定是否公开。
- 一次性修复脚本：`fix_backslash.py` 完成修复后不应继续进入正式仓库。

> 当前两个 TFLite Runtime wheel 体积较小，且被安装脚本硬编码依赖，因此本次发布应保留在仓库根目录。未来若迁移到 GitHub Release 或制品仓库，必须同时更新 `setup.bat`、`setup.sh` 和安装文档，并重新完成端到端安装验证。

</details>

## 贡献规范

1. 新功能应优先复用 `tethys_system\` 中的现有计算后端，避免在 API 或桌面端复制算法。
2. 科学计算变更必须有可追溯文献、明确公式、参数含义和针对性测试。
3. 修改模块后先运行对应测试文件；通过后再运行完整测试集。
4. Python 代码遵循 PEP 8，代码注释与控制台输出使用 ASCII 安全字符。
5. 提交信息建议采用 Conventional Commits，例如 `feat:`、`fix:`、`docs:`、`test:`。

## 许可证

本项目采用 [MIT License](LICENSE)。第三方模型、样例音频、运行时 wheel 和其他数据资产可能适用各自许可证；公开发布前请分别核对其再分发条款。

## 致谢

Tethys 使用或集成了 scikit-maad、librosa、SciPy、BirdNET、YAMNet、FastAPI、Vue.js、SALib、Optuna 等开源项目。感谢生态声学、音频分析和科学计算社区的长期贡献。

---

<div align="center">

**Tethys Soundscape Analysis System**

用于可复现、可扩展、可验证的声景研究

</div>
