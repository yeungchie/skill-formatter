# SKILL Formatter for VS Code

`skfmt` 的轻量 VS Code 客户端，提供文档格式化与选区格式化。

本扩展只注册格式化器，不声明语言，因此不会新增没有语法高亮或补全的 `SKILL` 语言模式。

## 适用范围

默认只格式化 `languageId` 为 `skill` 的文档。插件自己不定义任何语言，语言 ID 由你安装的语言扩展提供。

需要覆盖其他语言或文件后缀时，使用下面两个设置；两者是「或」关系：

| 设置 | 默认值 | 说明 |
| --- | --- | --- |
| `skfmt.languages` | `["skill"]` | 要格式化的语言 ID 列表，不区分大小写 |
| `skfmt.extensions` | `[".il", ".ils", ".skill"]` | 要格式化的文件后缀，例如 `[".il", ".ils"]`；点号可省略，也接受 `*.il` |

例如同时启用 `skill` 和 `other-language`，并覆盖所有 `.il` / `.ils` 文件：

```json
{
  "skfmt.languages": ["skill", "other-language"],
  "skfmt.extensions": [".il", ".ils"]
}
```

只按后缀匹配时，把 `skfmt.languages` 设为 `[]`。未命中的文档不会注册格式化器；手动执行 `Skfmt: Format Document` 会提示该项未启用。

## 安装

在 VS Code 扩展市场搜索 `SKILL Formatter` 安装，或执行：

```sh
code --install-extension YEUNGCHIE.skfmt
```

扩展 ID 为 `YEUNGCHIE.skfmt`。

## 使用

格式化器对 `skfmt.languages` / `skfmt.extensions` 命中的文档开放。可在 Format Document With... 中选择 `SKILL Formatter`；也可以把它设为对应语言的默认格式化器：

```json
"[skill]": {
  "editor.defaultFormatter": "YEUNGCHIE.skfmt"
}
```

其他语言同理，把 `[skill]` 换成目标语言的 ID。`.il` / `.ils` 的语言识别与文件关联由你使用的语言扩展负责，本插件只提供格式化。

`Shift+Alt+F` 是 VS Code 的 Format Document，格式化整个文件；Format Selection 是 `Ctrl+K Ctrl+F`（macOS 为 `Cmd+K Cmd+F`），只替换选中的行。扩展遵循这些标准快捷键，不覆盖 `Ctrl+Shift+F`；如需其他键位，可自行绑定 `skfmt.formatSelection`。

## 命令行解析

扩展按以下顺序查找 CLI：

1. `skfmt.executablePath`
2. PATH 上的 `skfmt`
3. `uvx skfmt`
4. `uv tool run skfmt`

都不可用或 `uvx skfmt` 无法运行时，格式化会被拒绝并提示错误。`uvx` 需要能访问 PyPI；内网或离线环境建议本地安装 `skfmt`，或把 `skfmt.executablePath` 指向可用的可执行文件。

如果 PATH 上的 `skfmt` 在使用过程中被卸载，扩展会在执行失败后清除旧的探测结果，并自动尝试 `uvx skfmt` / `uv tool run skfmt`，无需重启 VS Code。

## 选区格式化

选区格式化会把整份文档和 `--lines a:b` 一起传给 `skfmt format`。只有选中的行会被替换；选区按首个非空行的缩进作为起始缩进，选区外文本逐字保留。

片段不完整、含未确认语法或离开上下文后结构不成立时保持原样，并在输出面板输出提示。若 CLI 试图修改选区外文本，扩展会拒绝本次编辑并报告命令。

## 错误诊断

格式化失败时，弹窗会显示 CLI 返回的最后一条错误摘要；点击“Show Output”可在“SKILL Formatter”输出面板查看完整命令、退出码与 stderr。

## 版本与更新

格式化前会运行 `skfmt --version`，最低要求 `>= 0.2.2`；版本过低或无法解析时拒绝格式化。

扩展每天最多检查一次 PyPI：

- 本地安装的 CLI 过旧时，提示升级。
- 本地未安装、由扩展通过 `uvx skfmt` 运行时，检测到新版会自动刷新一次 uvx 缓存；不会每次格式化都调用 `uvx skfmt@latest`。
- 无法联网时静默跳过，不弹出更新错误。

可设置 `skfmt.checkForUpdates` 为 `false` 关闭检查。

升级本地 CLI：

```sh
uv tool upgrade skfmt
# 或刷新 uvx 缓存
uvx skfmt@latest --version
```

## 设置

| 设置 | 说明 |
| --- | --- |
| `skfmt.executablePath` | 指定 CLI 路径；留空时自动查找 `skfmt` / `uvx` |
| `skfmt.configPath` | 指定 `skfmt.toml`；留空时自动查找 |
| `skfmt.extraArgs` | 追加给 `skfmt format` 的参数 |
| `skfmt.timeoutMs` | 单次格式化超时（毫秒） |
| `skfmt.checkForUpdates` | 是否每天检查 PyPI 更新；默认开启 |
| `skfmt.enableRangeFormatting` | 是否启用选区格式化 |
| `skfmt.languages` | 要格式化的语言 ID 列表；默认 `["skill"]` |
| `skfmt.extensions` | 要格式化的文件后缀列表；默认 `[".il", ".ils", ".skill"]` |
