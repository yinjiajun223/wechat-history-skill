# 来源与致谢 / Sources and acknowledgments

本仓库独立实现查询适配、统计和输出逻辑。下列软件、模型和源码均未随发行包分发。第三方许可不受本仓库非商业条款影响。

- [TheRaptors/wechat-cli](https://github.com/TheRaptors/wechat-cli) · TheRaptors 及贡献者 · Apache-2.0。只读接口依据 [history 命令](https://github.com/TheRaptors/wechat-cli/blob/6770e1e0c0847e193fb3e3b22e4cd6b93de9aacc/wechat_cli/commands/history.py) 和 [消息格式](https://github.com/TheRaptors/wechat-cli/blob/6770e1e0c0847e193fb3e3b22e4cd6b93de9aacc/wechat_cli/core/messages.py) 独立适配。上游 README 提及 freestylefly/wechat-cli 及 TANGandXUE/wcdb-key-tool。本项目不集成其初始化和密钥处理逻辑。
- [yinjiajun223/wechat-cli](https://github.com/yinjiajun223/wechat-cli) · TheRaptors 的派生仓库，仅用于版本对照。未将其作为另一个独立后端。
- [jackwener/wx-cli](https://github.com/jackwener/wx-cli) · 早期原型曾参考本地查询和分页方式。原型 npm 平台包 0.3.0 声明 Apache-2.0。未分发该包，当前适配器不支持 wx 命令。
- 可选、由用户独立安装的组件包括 [Pillow](https://github.com/python-pillow/Pillow)（MIT-CMU）、[OpenCV](https://github.com/opencv/opencv)（Apache-2.0，发行包中的第三方库另计）、[faster-whisper](https://github.com/SYSTRAN/faster-whisper)（MIT）。请以所安装版本的 LICENSE 和模型许可为准。
- [Agent Skills](https://agentskills.io/) · 参考技能目录和元数据格式。微信、WeChat 及其他产品名称仅供描述兼容性，归各权利人所有。无官方合作或背书。
