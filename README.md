# skfmt

一个面向 Cadence SKILL 源码的保守格式化器。默认做结构重排：调整空白、缩进与括号位置，把 S 风格调用归一为 C 风格，并为 `ycTry` 的多语句处理器补 `progn` 花括号；除此之外不改变标识符、字符串、注释正文或语义。遇到未确认的读取器语法时，整个顶层 form 原样保留。输出固定为 C 风格，不提供 S 风格输出。

支持的语法 form 与格式化前后差异见 [docs/supported-forms.md](https://github.com/yeungchie/skill-formatter/blob/main/docs/supported-forms.md)。

布局方案的执行顺序与冲突裁决优先级见 [docs/layout-rules.md](https://github.com/yeungchie/skill-formatter/blob/main/docs/layout-rules.md)。

## 安装

需要 Python 3.12+ 与 [uv](https://docs.astral.sh/uv/)。

```sh
uv tool install 'skfmt[full]'   # 带帮助美化
# 或：uv tool install skfmt    # 零第三方依赖，纯文本
uv tool list                    # 应显示 skfmt
```

不安装也可以临时运行：

```sh
uvx --from 'skfmt[full]' skfmt --version
uvx skfmt --version
```

`rich` / `rich-argparse` 只影响帮助与配置模板的显示；不装 `[full]` 时，格式化、检查、diff、配置读写与退出码完全一致。

### 无第三方依赖运行（内网/离线）

把仓库目录拷贝到只有 Python 3.12 的机器后，不需要安装 `uv`、`skfmt` 或 `rich`，把 `src` 加入模块搜索路径即可：

```sh
# Linux/macOS
PYTHONPATH=src python -m skfmt --version
PYTHONPATH=src python -m skfmt format file.il
PYTHONPATH=src python -m skfmt check src/

# Windows PowerShell
$env:PYTHONPATH = "src"
python -m skfmt --version
python -m skfmt format file.il
```

`rich` 与 `rich-argparse` 只用于帮助和 `config template` 的美化；导入失败时自动退化为纯文本，格式化结果与退出码不变。即使已安装 rich，也可以设置 `SKFMT_PLAIN=1` 强制使用纯文本。

格式化与 `--write` 只依赖标准库中的 `os`、`argparse` 等内置或纯 Python 模块，不导入 `ctypes`，写入也不经过 `tempfile` / `random` 链路；缺少 `ctypes` 等可选扩展的精简 Python 同样可用。

编辑器需要的是一个名为 `skfmt` 的可执行命令。内网机器没有安装入口时，可以建一个包装脚本，例如 Unix：

```sh
#!/bin/sh
PYTHONPATH=/path/to/skill-formatter/src exec python3 -m skfmt "$@"
```

保存为 `~/bin/skfmt` 并 `chmod +x`，再把 Vim 的 `g:skfmt_executable` 或 VS Code 的 `skfmt.executablePath` 指向它。

## 命令行

```sh
skfmt format file.il                 # 输出到 stdout
skfmt format -w file.il              # 原地写入
skfmt check file.il                  # 只检查，有差异 exit 1
skfmt diff file.il                   # 输出 unified diff
cat file.il | skfmt format           # stdin 过滤模式
skfmt format --lines 10:20 file.il   # 只格式化第 10-20 行
skfmt check src/                     # 递归检查目录（默认匹配 *.il / *.ils）
skfmt config template > skfmt.toml   # 打印配置模板
```

子命令：

| 子命令 | 说明 |
| --- | --- |
| `format` | 格式化文件或 stdin；默认写到 stdout，`-w` 原地写入 |
| `check` | 报告需要格式化的输入并输出结果摘要；有差异 exit 1 |
| `diff` | 输出 unified diff；有差异 exit 1 |
| `config` | 打印模板、读取/写入配置值、查看当前生效的配置文件 |

选项（`-w` 仅用于 `format`，其余由三个格式化子命令共用）：

| 选项 | 说明 |
| --- | --- |
| `PATH` | 文件、目录或 `-`（stdin）；目录按 `format.file_patterns` 递归展开（默认 `*.il` / `*.ils`）；重复路径按解析后的绝对路径去重，保留首次出现的写法与顺序 |
| `-w, --write` | 仅 `format`：原子写入；失败不写任何字节 |
| `--lines A:B` | 只格式化 A:B 行；1 基、含两端、可重复、支持 `A:` / `:B`；片段不完整或含未确认语法时保持原样（`--strict` 下报错） |
| `--line-width N` | 全局行宽上限；覆盖配置 `format.width`，默认 120 |
| `--base-indent N` | 指定选区片段或最外层 form 的起始缩进 |
| `--stdin-path PATH` | stdin 输入对应的真实文件路径；用于查找配置并按文件模式补 `; END` |
| `--config PATH` | 指定 `skfmt.toml`，不再向上查找 |
| `--cats NAME[:VALUE] ...` | 只启用列出的分类；空格或逗号分隔、可重复，自动补齐依赖分类 |
| `--strict` | 未确认或歧义语法警告视为错误 |
| `--best-effort` | 未确认语法使用保守空白布局；选区中受影响片段保持原样 |
| `-v, --verbose` | 向 stderr 输出配置来源、每个输入状态与警告 |
| `--zh` / `--en` | 强制中文 / 英文帮助与诊断；两者互斥 |

`--strict` 与 `--best-effort` 互斥。

退出码：`0` 成功；`1` check/diff 有差异；`2` 用法、IO、解析/校验失败或 strict 警告；`130` 被 Ctrl+C 中断。

`format` 一次到位：格式化后的结果再次 `format` 不会变化，直接 `check` 应通过。该不变性由回归测试与实战测试门禁保障，不在用户运行时额外校验。

`stdin` 格式化模式在输入解码、配置读取或格式化出错时会把输入原字节写回 stdout 并返回 2，保证 `:%!skfmt format` 与编辑器不会丢文本。

`stdin` 读取到 EOF 为止；POSIX 终端用 `Ctrl+D` 结束输入，Windows 控制台通常用 `Ctrl+Z`，或改用管道/重定向输入。

`Ctrl+C` 视为中止：返回 130，不再处理后续输入；中断前已原子写入的文件保持已写入状态。

帮助信息支持中文/英文：只读取 `$LANG`，值以 `zh` 开头时显示中文，其他或未设置时显示英文；也可用互斥的 `--zh` / `--en` 强制指定。Windows 默认没有 `LANG`，需要中文时设置 `LANG=zh_CN.UTF-8` 或直接使用 `--zh`。它们可写在子命令前后，例如 `skfmt --zh check` 与 `skfmt check --zh` 等价。这两个开关只影响帮助、警告与诊断，不改变格式化结果。

`config` 子命令：

| 子命令 | 说明 |
| --- | --- |
| `template` | 打印带注释的 `skfmt.toml` 模板 |
| `get KEY` | 打印 `KEY` 的生效值；没有配置文件时取默认值 |
| `set KEY VALUE` | 写入发现到的配置文件；没有时在当前目录创建 `skfmt.toml` |
| `trace` | 打印当前生效的配置文件；没有时输出为空 |

## 格式分类

默认全部开启：

| 分类 | 作用 |
| --- | --- |
| `eol` | LF、去行尾空白、结尾换行 |
| `blank-lines` | 连续空行压成一个；顶层语句空行、注释组前空行，组后按源间距 |
| `indent` | 4 空格结构缩进 |
| `spacing` | 行内单空格、尾注释前两空格 |
| `tight-brackets` | 括号内侧紧贴：`foo(a b)`、`{x y}`、`x[i]`；关闭后写 `foo( a b )`、`{ x y }`、`x[ i ]` |
| `precedence-parens` | 按运算符优先级给高优先级子表达式补括号：`a + (b * c)`；关闭后保持 `a + b * c` |
| `align-assignments` | 顶层连续且无空行的赋值语句对齐 `=` 与行尾注释 |
| `wrapping` | 结构重排与折行 |
| `comments` | 独立注释重排缩进 |
| `end-marker` | 整文件格式化时，文件末尾没有 `; END` 则补上；含 opaque form 时不补 |

`--cats` 每项写作 `NAME[:VALUE]`：`VALUE` 接受 `true` / `false` / `1` / `0`（大小写不敏感），省略或空值等于 `true`。当前分类都是布尔型；其他字符串会在分类校验时报错。只启用列出的分类，未列出的分类关闭。

每个分类开启/关闭后的具体差异与前后示例见 [docs/categories.md](https://github.com/yeungchie/skill-formatter/blob/main/docs/categories.md)。

不含 `wrapping` 的分类组合（例如 `--cats eol blank-lines indent spacing tight-brackets align-assignments comments`）进入保守模式：保留原换行位置，只做缩进、空白、注释、空行与行尾归一。`precedence-parens` 需要 `wrapping`；`--cats` 选定它时会自动补齐 `wrapping` 及其依赖。关闭 `indent`、`spacing` 或 `comments` 也会关闭 `wrapping`（`-v` 可查看诊断）。

`end-marker` 只作用于整文件格式化：通过文件/目录参数或 `--stdin-path` 输入的文本会检查并补 `; END`；存在未确认或非法 form 时不补，避免改动本来就不完整的文件。`--lines` 选区与纯 stdin 片段不会补，避免在 `:'<,'>!skfmt` 等过滤场景中把标记插进选区末尾。

`--cats` 会连续读取后面的分类表达式；文件或目录路径请放在它前面，或用 `--cats=...` / `--` 结束分类列表。

`--lines` 需要结构重排，因此与关闭 `wrapping` 的组合会直接报错，不会静默忽略。

`safety.unknown = "conservative"` 在 `--lines` 选区格式化中逐片段生效：片段含未确认语法时按 `opaque` 处理，该顶层 form 原样保留，其余可识别部分继续格式化；默认静默，`-v` 会显示诊断。

顶层语句之间默认保留两个空行；相邻且格式化后都只占一行的语句，如果源中原本紧贴，则保持紧邻，不插入空行。源中已有空行时仍保留两个空行；连续赋值语句成组保持相邻，但赋值语句组与非赋值语句组之间固定保留两个空行。注释组前保留空行，注释与下方语句的间距按源中是否有空行决定。选区片段不套用该规则。

## 配置

从当前目录（或 `--stdin-path` 所在目录）向上查找 `skfmt.toml`，也可用 `--config` 指定：

```toml
[format]
width = 120
indent = 4
# base_indent = 0
file_patterns = ["*.il", "*.ils"]   # 目录输入时递归匹配的文件名

[categories]
eol = true
blank-lines = true
indent = true
spacing = true
tight-brackets = true
precedence-parens = true
align-assignments = true
wrapping = true
comments = true
end-marker = true

[safety]
unknown = "opaque"        # opaque | error | conservative（保守空白布局）

[rules]
inScheme = "flat"         # flat | indent
case = "align"            # align | block
hanging = ["let", "letseq", "letrec", "prog", "case", "ycErrorCase", "if", "when", "unless", "while", "foreach", "for", "setof", "exists", "ycWith", "quote"]
```

`wrapping` 需要 `indent`、`spacing` 与 `comments`；显式关闭其中任一分类会关闭 `wrapping`。`comments` 需要 `indent`。

`categories.*` 也接受 `1` / `0` 或字符串 `"true"` / `"false"` / `"1"` / `"0"`；当前分类不支持其他字符串模式。

`rules.hanging` 控制调用/特殊 form 的首参数是否留在头行；`procedure` / `defmacro` / `defmethod` 的签名也受 `--line-width` 约束，函数名固定在头行，形参超宽时按三档拆行；`lambda`、`defclass` 等的签名仍固定留在头行。

`rules.inScheme` 同时作用于 `inScheme` 与 `inSkill`。

`format.file_patterns` 控制目录输入时递归匹配哪些文件（相对 glob 模式，默认 `["*.il", "*.ils"]`，不接受绝对路径或 `..`）；重复路径会按解析后的绝对路径去重。

`format.base_indent` 缺省时文件从第 0 列开始；stdin 且未使用 `--lines` 时会沿用输入的整体缩进。

配置命令：

```sh
skfmt --en config template > skfmt.toml     # 英文注释
skfmt --zh config template > skfmt.toml     # 中文注释
skfmt config get format.width               # 读取生效值
skfmt config set format.width 100           # 写入当前配置
skfmt config set categories.wrapping false
skfmt config set format.base_indent unset   # 删除该键，恢复默认行为
skfmt config trace                          # 查看生效文件
```

键名使用点号形式：`format.width`、`format.indent`、`format.base_indent`、`format.file_patterns`、`categories.<名称>`、`safety.unknown`、`rules.inScheme`、`rules.case`、`rules.hanging`。

`template` 只打印到 stdout，不写文件；`set` 才会写入文件。`get` / `set` / `trace` 可用 `--config PATH` 指定目标（写在子命令之后），写入前会重新解析校验，非法值不会落盘。模板注释语言随 `--zh` / `--en` 选择。

## 编辑器

### VS Code

在 VS Code 扩展市场搜索 `SKILL Formatter` 安装，或执行：

```sh
code --install-extension YEUNGCHIE.skfmt
```

扩展只注册文档/选区格式化器，不声明语言，也不会新增没有语法高亮或补全的空语言模式。

VS Code 自带的 `Shift+Alt+F` 是 Format Document，格式化整个文件；Format Selection 的标准快捷键是 `Ctrl+K Ctrl+F`（macOS `Cmd+K Cmd+F`），只格式化选中行。扩展遵循这两套标准快捷键，不覆盖、不占用 `Ctrl+Shift+F`；如需其他键位，可自行在 `keybindings.json` 中绑定 `skfmt.formatSelection`。

默认只格式化语言 ID 为 `skill` 的文档。插件自己不声明语言，语言 ID 由你安装的语言扩展提供；需要覆盖其他语言或文件后缀时，用 `skfmt.languages` / `skfmt.extensions` 配置，两者是「或」关系。未命中的文档不会注册格式化器。

在 Format Document With... 中选择 `SKILL Formatter` 即可使用；若你已经安装了提供 `skill` 语言的扩展，也可以在 `settings.json` 中把它设为该语言的默认格式化器：

```json
"[skill]": {
  "editor.defaultFormatter": "YEUNGCHIE.skfmt"
}
```

扩展 ID 由 `publisher.name` 组成，因此配置值写作 `YEUNGCHIE.skfmt`。

其他语言同理，把 `[skill]` 换成目标语言的 id，并把该 id 加入 `skfmt.languages`。`.il`/`.ils` 的语言识别与文件关联由你使用的语言扩展负责，本插件只提供格式化；也可以直接配置后缀，例如：

```json
{
  "skfmt.languages": ["skill"],
  "skfmt.extensions": [".il", ".ils"]
}
```

Format Selection 只格式化选中的完整行，不会扩展到外层 form；选区按首个非空行的缩进作为起始缩进，选区外文本逐字保留。片段不完整或离开上下文后结构不成立时保持原样，并在输出面板输出提示。`skfmt.enableRangeFormatting` 为 `false` 时不注册选区格式化，命令面板中的 Format Selection 也会提示已禁用。

扩展按以下顺序解析 CLI：`skfmt.executablePath` → PATH 上的 `skfmt` → `uvx skfmt` → `uv tool run skfmt`。三者都不可用或 `uvx skfmt` 失败时（例如内网无法访问 PyPI），会弹出错误并拒绝格式化。

扩展设置：

| 设置 | 作用 |
| --- | --- |
| `skfmt.executablePath` | 可选；留空时自动探测本地 `skfmt` / `uvx` |
| `skfmt.configPath` | 指定 `skfmt.toml`；留空则自动查找 |
| `skfmt.extraArgs` | 追加给 `skfmt format` 的参数 |
| `skfmt.timeoutMs` | 单次格式化超时（毫秒） |
| `skfmt.checkForUpdates` | 是否每天检查 PyPI 更新；默认开启 |
| `skfmt.enableRangeFormatting` | 是否启用 Format Selection |
| `skfmt.languages` | 要格式化的语言 ID 列表；默认 `["skill"]` |
| `skfmt.extensions` | 要格式化的文件后缀列表；默认 `[".il", ".ils", ".skill"]` |

扩展优先使用 PATH 上的 `skfmt`；找不到时自动尝试 `uvx skfmt`。需要固定路径时再设置 `skfmt.executablePath`。升级 CLI 后重载窗口即可。

扩展每天最多检查一次 PyPI。若当前使用的是本地 `skfmt` 且版本过旧，会提示升级；若本地未安装、由扩展通过 `uvx skfmt` 运行，检测到新版后会自动刷新一次 uvx 缓存，不逐次调用 `uvx skfmt@latest`，避免每次格式化都联网。无法联网时静默跳过，不弹更新错误。

选区格式化还会校验实际改动范围；若 CLI 试图修改选区外文本，扩展会拒绝本次编辑并在输出面板说明。

### Vim（7.4+）

Vim 插件在仓库的 `editors/vim/` 目录。完整安装、配置与排错见 [editors/vim/README.md](https://github.com/yeungchie/skill-formatter/blob/main/editors/vim/README.md)。

先安装 CLI：

```sh
uv tool install 'skfmt[full]'
skfmt --version
```

Vim 7.4 手动安装（Unix 示例；Windows 把 `~/.vim` 换成 `~/vimfiles`）：

```sh
git clone https://github.com/yeungchie/skill-formatter
mkdir -p ~/.vim
cp -R skill-formatter/editors/vim/* ~/.vim/
vim -Nu NONE -c 'helptags ~/.vim/doc' -c 'q'
```

复制后打开 `.il` 文件，验证：

```vim
:set filetype?              " skill
:echo executable('skfmt')   " 1
:command Skfmt              " 存在
:help skfmt
```

`g:skfmt_executable` 默认留空，插件按本地 `skfmt` → `uvx skfmt` → `uv tool run skfmt` 自动探测；需要固定路径时再设置它。追加参数用 `g:skfmt_args`。修改后执行 `:SkfmtRefresh`。

```vim
:Skfmt                    " 格式化整个缓冲区
:'<,'>SkfmtRange          " 只格式化选区行（片段模式）
:%!skfmt format           " 原生过滤：整文件
:'<,'>!skfmt format       " 原生过滤：选区（片段模式）
```

`ftplugin` 在 `skfmt` 可执行时设置 `formatprg`，可用 `gq`。插件不使用 Vim 8+ 的 `systemlist`、job、timer、JSON 等特性。

## 安全模型

- 原子边界不可变：`a->b`、`1:2`、`x<3>`、`x<7:4>`、`(x + 4)<4:3>` 等不会被拆开或合并；赋值语句例外，`x=1` 会规范为 `x = 1`。
- 注释行不按 `--line-width` 折断；超宽注释整行保留，便于用注释绘制对齐图案。
- 长方法链超出 `--line-width` 时在 `->` / `~>` 前折行；行首为 `->` / `~>` 时上一行末加 `\`，参数内部换行不加。
- 带括号的方法调用统一输出 `->`；不带括号的 `obj~>field` 属性引用保持原样。
- 只调整空白、缩进与 C/S 调用括号位置，并把带括号的 `~>` 调用归一为 `->`、给 `ycTry` 多语句处理器补 `{}`；不把 `if` 改 `when`、不把 `strcat` 改 `lsprintf`。
- 写入前重新解析输出，比较规范化 AST 与注释；不一致立即退出且不写文件。
- 未确认读取器语法（运算符头列表、块注释、竖线符号、未知 `#` 前缀等）：默认 `opaque` 下含它的顶层 form 原样保留；若同一行还有其它内容，整行一起保留，避免拆坏上下文。`conservative` 下整份输入改用保守空白布局。非符号头列表按数据列表排版；`foo (a)` 按 SKILL 语义视为两个 form。

## 许可证

MIT
