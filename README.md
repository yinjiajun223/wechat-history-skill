# wechat-history-skill

**微信私聊与群聊的本地统计、趋势分析和匿名可视化。** 适用于 Codex、Claude Code 等支持 Agent Skills 的工具。基础查询使用 Python 3.10+ 标准库。默认输出汇总，不返回消息正文。

[English](README_EN.md) · [下载 v1.0.0](https://github.com/yinjiajun223/wechat-history-skill/releases/tag/v1.0.0) · [非商业许可](LICENSE) · [参考项目](THIRD_PARTY_NOTICES.md)

> 仅限个人非商业学习、研究及技术交流。只处理你有权使用的数据。项目公开源码，使用自定义非商业许可，不属于 OSI 开源许可。与腾讯、微信无隶属关系。

## 1. 安装

Windows、macOS、Linux 均使用相同脚本。安装 Python 3.10 或更新版本，Windows 可将以下 python 换成 py -3，macOS/Linux 可换成 python3。仅使用导出文件不需要微信客户端或外部 CLI。

**已有同名技能时请停止，避免覆盖或加载两份。** 以下方式任选其一。

### 通过 npm / npx 安装（推荐）

安装 Node.js 和 npm 后，按宿主选择一条命令。请先检查同名技能，尤其是自定义版本。下方 -y 跳过安装器确认，可能覆盖已有文件，想逐步确认可去掉 -y。

```sh
# Codex
npx skills@1.12.1 add yinjiajun223/wechat-history-skill -g -a codex --skill wechat-history --copy -y

# Claude Code
npx skills@1.12.1 add yinjiajun223/wechat-history-skill -g -a claude-code --skill wechat-history --copy -y
```

npx 运行 [Vercel Skills](https://github.com/vercel-labs/skills) 安装器，从 GitHub 默认分支复制技能到个人目录。1.12.1 是安装器版本。仍需 Python，查询本机微信还需独立配置外部 CLI。安装后重新打开会话。要固定技能版本，请使用下方 ZIP 或 Git 方式。

### 其他安装方式

| 方式 | 操作 |
|---|---|
| ZIP | 在 [Releases](https://github.com/yinjiajun223/wechat-history-skill/releases/latest) 下载 wechat-history-v1.0.0.zip，校验 SHA256SUMS.txt，解压后将 wechat-history 文件夹放入下方技能目录 |
| 技能安装器 | 在支持 GitHub 仓库安装的工具中，指定仓库 yinjiajun223/wechat-history-skill、版本 v1.0.0、技能根目录和安装名 wechat-history |
| Git | 在终端执行下方命令，只选择自己的宿主 |

```sh
# Codex 个人技能
git clone --depth 1 --branch v1.0.0 https://github.com/yinjiajun223/wechat-history-skill.git "$HOME/.agents/skills/wechat-history"

# Claude Code 个人技能
git clone --depth 1 --branch v1.0.0 https://github.com/yinjiajun223/wechat-history-skill.git "$HOME/.claude/skills/wechat-history"
```

确认目标目录直接包含 SKILL.md。重新打开会话，在 Codex 里引用 `$wechat-history`，Claude Code 使用 `/wechat-history`。宿主需要允许本地 Python 运行。卸载时仅移除本次安装的技能目录，另存的报告和外部工具各自管理。

## 2. 先用虚构数据试跑

进入技能目录执行以下命令。请为每次报告选择新文件名。

```sh
python -X utf8 scripts/history.py --doctor
python -X utf8 scripts/history.py --file examples/demo.json --chat 演示群 --since 2026-01-01 --until 2026-01-02 --report demo.html
```

预期 count 为 3，active_days 为 2。浏览器打开 demo.html 即可查看匿名发言量、按月趋势与活跃小时，页面没有外链和正文。报告会显示查询范围和完整性提示，命令结果会返回生成路径。cli_detected 为 false 不影响文件模式。

在对话中可以这样使用：

- `$wechat-history 只统计我指定的单会话 CSV，按月分析活跃变化，输出本地 HTML，不展示原文。`
- `$wechat-history 用已配置的本机 CLI 查询“读书小组”本周提到“书单”的消息。先告诉我条数和范围。`
- `$wechat-history 分析这个聊天里的互动模式，先解释要提交给模型的数据，等我同意再读正文。`

## 3. 可选的本地微信查询

用户独立选择、审查并安装 [TheRaptors/wechat-cli](https://github.com/TheRaptors/wechat-cli)，在自己的账户完成合法授权配置。本项目不分发可执行文件、不处理密钥、不执行初始化、不修改微信数据库。外部工具可能有自身缓存、权限和平台限制。请先确认使用符合适用规则。

1. 确认 PATH 中有可信的 wechat-cli 原生或 Python 控制台入口，在终端运行 `wechat-cli history --help`。应支持 --format json、--start-time、--end-time、--limit 和 --offset。Windows 的 .cmd/.bat 启动器及当前工作目录下的同名程序不会被调用。检测只检查路径，不证明后端可用。
2. 适配目标为上游 [0.2.6 源码接口](https://github.com/TheRaptors/wechat-cli/tree/6770e1e0c0847e193fb3e3b22e4cd6b93de9aacc)。上游 README 的 npm 名称指向其他发布方，不能仅凭命令同名判断兼容。`wx` 不是本项目的命令入口。
3. 用准确名称或外部工具支持的唯一标识执行。重名时只用唯一标识。下面的名称和日期为示意。

```sh
python -X utf8 scripts/history.py --chat "读书小组" --since 2026-01-01 --until 2026-01-31 --keyword "书单" --limit 500 --offset 0
```

程序只调用 history。返回会话名或标识不符合预期、时间越界、超时或格式不支持时停止。返回 `messages_structured` 的当前 CLI 可提供稳定 sender_id。旧版 CLI 仍可用，但发送者只能作为未核实标签。外部 CLI 返回的昵称只是线索，不能保证区分重名。

### Windows 实机验证

在一套已获授权的 Windows 微信环境中，使用 v1.0.0 发行包和独立安装的 [TheRaptors/wechat-cli 0.2.6](https://github.com/TheRaptors/wechat-cli/tree/6770e1e0c0847e193fb3e3b22e4cd6b93de9aacc) 完成只读联调。下列检查均通过。

- CLI 检测、私聊和群聊查询、跨日筛选、关键词匹配、分页及无匹配结果处理。
- 离线 HTML 统计报告生成。默认输出未包含聊天正文，未确认授权时，脚本拒绝了正文摘录请求。
- 对私聊样本逐条独立核对，消息时间与发送者归属均与本地记录一致。此项为测试时的独立核对，日常查询仍不能仅凭昵称认定身份。

实机验证与自动化 CI 分开进行。该结果仅覆盖上述 Windows 环境和版本组合。macOS、Linux 的真实微信查询以及 AI 宿主集成尚未实测。

## 4. 文件格式与统计口径

每个文件只放一个授权会话，UTF-8 编码，时间使用本地 YYYY-MM-DD HH:MM 或带秒。支持 [JSON 示例](examples/demo.json) 的对象、消息数组或下列 CSV。无会话字段的文件视为用户指定的单个会话，无法自动判断身份，请先自行确认。其他导出格式需要先映射字段。

```csv
chat,time,sender_id,sender,content
演示群,2026-01-01 08:30,a,小甲,明天见
演示群,2026-01-01 08:31,b,小乙,好
```

- 必填 time、content。建议提供字符串 sender_id 与显示名 sender。外部 CLI 若返回 `messages_structured`，技能会优先使用其中的结构化消息。通过 --self-id 指定你确认的本人标识。idN 为结构化标识代号，labelN 为未经核实的昵称代号，unverified 为未知。昵称可能重名，带冒号的行可能被误分，匿名编号不能跨页合并。
- --since 和 --until 均包含当天。--limit 默认 500，最大 200000。--offset 从最近一页向前跳过记录。输出按时间升序。文件模式读入整个文件后筛选再分页。外部 CLI 先分页再过滤关键词，可能返回零条且仍有前页，此时 `warnings` 会包含 `keyword_scoped_to_page`。
- 结果中的 `identity_mode` 表示身份来源，`stable_sender_count`、`label_sender_count` 和 `unknown_sender_count` 分别统计稳定 ID、未核实昵称和未知发送者。`self_id_provided` 与 `self_id_matched` 说明 `--self-id` 是否提供且命中。`query` 保存会话、日期、关键词、分页参数和数据源，便于核对报告对应的查询。
- `warnings` 是机器可读的警告代码数组。常见代码包括 `unverified_sender_labels`、`unknown_senders`、`self_id_unmatched`、`keyword_scoped_to_page`、`partial_data` 和 `more_pages`。`more_pages` 出现时使用返回的 `next_offset` 继续查询。`partial_data` 出现时不能声称数据完整。不要重复累计重叠页。hours 从 0 点到 23 点，adjacent_sender_changes 是当前结果相邻已标注发言者变化次数，不能用作回复率或亲密度。
- 指定 `--report` 后，JSON 结果会增加 `report_path`。报告文件始终使用新路径，不覆盖已有文件。
- 用户明确要求查看参与者名称时使用 `--show-senders`。该模式会显示数据源返回的昵称，并在 `sender_legend` 中保留对应的 sender_id；重名和未核实昵称仍需人工确认。默认模式继续使用匿名别名。
- 取得单独媒体授权后可使用 `--media --consent` 请求外部 CLI 返回本地媒体路径。结果中的 `media_items` 只记录数据源提供的路径，不会自动读取或上传附件。
- 错误时先按错误提示检查路径、UTF-8、字段类型、日期、同名报告和上游配置。CLI 超时为 120 秒，可缩小日期范围或降低 --limit。报告不会覆盖旧文件，请指定新的 `.html` 路径。不要提交真实聊天、令牌或完整日志排错。

## 5. 隐私与 AI 边界

默认脚本只在本地计算统计，不联网、不采集遥测、不自动发送消息。宿主可能把用户输入、命令参数、统计结果和获准查看的内容发送给模型服务商。外部 CLI 和 AI 宿主各自的日志与留存不由本脚本控制。

首次向模型提供正文前，技能要求明确确认范围和脱敏风险。仅同意后使用 --consent --excerpts N（1–200000 条，每条最多 500 字符），可重复 --mask 指定额外别名。N 应覆盖本次明确授权的数量范围。请求更大的日期或数量范围前重新确认。下方仅用虚构数据：

```sh
python -X utf8 scripts/history.py --file examples/demo.json --chat 演示群 --since 2026-01-01 --until 2026-01-02 --consent --excerpts 2 --mask 公园
```

已知称呼、常见邮箱、网址、长号码等会尝试遮盖。脱敏可能遗漏地点、姓名、上下文和变体，不能保证匿名。敏感场景请仅使用统计。命令行参数可能保存在 shell 历史或工具日志中。授权标志只是调用方声明，不能代替当事人同意。

## 6. 可选媒体

仅对用户明确选择的普通本地文件启用。`media.py` 可解码旧版单字节 XOR 微信 `.dat` 图片。新版 V2 `.dat` 需要额外的 AES 密钥，程序不会读取或猜测密钥。无法直接读取未导出的微信加密附件。请在独立虚拟环境中按需安装 Pillow、opencv-python-headless 或 faster-whisper。音频需已有本地兼容模型目录，程序禁止自动下载。图片缩略图、视频四帧拼图都包含原始视觉信息，需指定新文件并单独确认是否允许交给视觉模型。抽帧不解释音轨。转写文本输出到终端，可能识别错误。

```sh
python -m pip install Pillow opencv-python-headless
python scripts/media.py photo.png --output preview.jpg --consent
python scripts/media.py photo.dat --output preview.jpg --consent
python scripts/media.py clip.mp4 --output frames.jpg --consent
python -m pip install faster-whisper
python scripts/media.py voice.wav --audio-model "/path/to/local-model" --mask 示例名 --consent
```

## 7. 测试、许可和权利反馈

运行 `python -X utf8 -m unittest discover -s tests -v`。 [三平台 CI](https://github.com/yinjiajun223/wechat-history-skill/actions) 仅验证 Python 核心和模拟 CLI，不测试真人数据、外部工具、AI 宿主或媒体精度。

[LICENSE](LICENSE) 限制本项目原创内容的使用。禁止商用、未经授权获取或传播他人信息。使用者自行核实数据权限及适用法律。第三方权利和许可见 [致谢](THIRD_PARTY_NOTICES.md)。本项目按现状提供，不能保证分析准确或全部免责。

如认为内容侵犯权益，请在 [Issues](https://github.com/yinjiajun223/wechat-history-skill/issues) 提供涉及的公开链接、权利依据和处理诉求，维护者核实后将更正、移除或采取其他适当措施。请勿公开聊天原文、身份证明、凭据或个人隐私。
