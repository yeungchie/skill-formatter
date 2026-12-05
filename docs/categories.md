# 格式分类（CATS）

`skfmt` 的格式化行为按分类（CATS）组织，默认全部开启。命令行用 `--cats NAME[:VALUE]` 指定，配置文件用 `[categories]` 下的同名键；值可以是布尔值、`1`/`0` 或字符串。

- `--cats` 只开启列出的分类；如果列表包含 `wrapping`，会自动补齐 `indent`、`spacing`、`comments`；如果包含 `comments`，会自动补齐 `indent`；如果包含 `precedence-parens`，会自动补齐 `wrapping` 及其依赖。
- 配置文件关闭某个分类时不会自动补依赖：关闭 `indent` 会同时关闭 `comments` 与 `wrapping`，关闭 `spacing` 或 `comments` 会关闭 `wrapping`；诊断可用 `-v` 查看。
- `VALUE` 省略或为空等于 `true`；`true`/`false`/`1`/`0` 大小写不敏感。当前所有分类都是布尔型，其他字符串会报错。

命令行与配置等价：

```sh
skfmt format --cats eol:false file.il
skfmt format --cats eol:0 file.il
```

```toml
[categories]
eol = false
```

以下示例只切换当前分类。注意 `--cats` 采用白名单语义：只启用列出的分类，未列出的分类关闭；配置文件则只改指定键，其余键保持默认值。

| 分类 | 默认 | 取值 | 作用 |
| --- | --- | --- | --- |
| `eol` | 开启 | `true`/`false`/`1`/`0` | 统一 LF、去行尾空白、补结尾换行 |
| `blank-lines` | 开启 | `true`/`false`/`1`/`0` | 空行归一、顶层语句空行、注释组前空行 |
| `indent` | 开启 | `true`/`false`/`1`/`0` | 按结构缩进 |
| `spacing` | 开启 | `true`/`false`/`1`/`0` | 行内空白与尾注释空白 |
| `tight-brackets` | 开启 | `true`/`false`/`1`/`0` | 括号内侧紧贴 |
| `precedence-parens` | 开启 | `true`/`false`/`1`/`0` | 按优先级给高优先级子表达式补括号 |
| `align-assignments` | 开启 | `true`/`false`/`1`/`0` | 顶层连续赋值对齐 `=` 与 `;` |
| `wrapping` | 开启 | `true`/`false`/`1`/`0` | 结构重排与按行宽折行 |
| `comments` | 开启 | `true`/`false`/`1`/`0` | 独立注释重排缩进 |
| `end-marker` | 开启 | `true`/`false`/`1`/`0` | 整文件末尾补 `; END` |

## eol

输入 `foo(1)   \r\n`（CRLF 行尾，行末有空格）。

开启：

```text
foo(1)
```

输出字节为 `"foo(1)\n"`：改为 LF、去掉行尾空格、保留结尾换行。

关闭：

```text
foo(1)
```

输出字节为 `"foo(1)\r\n"`：保留 CRLF；输入没有结尾换行时也不会补。

## blank-lines

输入 `foo(1)` 与 `bar(2)` 之间有 3 个空行。

开启：

```lisp
foo(1)


bar(2)
```

关闭：

```lisp
foo(1)



bar(2)
```

保留源中的空行数量。

顶层语句之间默认保留两个空行；块内连续空行压缩为一个。

相邻的顶层语句如果格式化后都只占一行，且源中原本紧贴，则保持紧邻，不插入空行：

```lisp
foo(1)
bar(2)
```

只要其中任一语句需要多行，或源中已有空行，就仍保留两个空行：

```lisp
procedure(a()
1
)
bar(2)
```

```lisp
procedure(a()
    1
)


bar(2)
```

赋值语句组与非赋值语句组之间固定保留两个空行，即使源中原本紧贴：

```lisp
a=1
bb=22
foo(1 2 3)
bar(1 2 3)
```

```lisp
a  = 1
bb = 22


foo(1 2 3)
bar(1 2 3)
```

注释组前的空行也归本分类。输入：

```lisp
foo(1)
; doc
bar(2)
```

开启（顶层）：

```lisp
foo(1)


; doc
bar(2)
```

关闭：

```lisp
foo(1)
; doc
bar(2)
```

顶层注释组前固定两个空行；组后紧贴下方语句时保持零空行。若源中注释与下方语句之间已有空行，则顶层保留两个空行。注释语句不参与上面的“相邻单行语句保持紧邻”判定。

输入：

```lisp
foo(1)
; doc

bar(2)
```

开启（顶层）：

```lisp
foo(1)


; doc


bar(2)
```

块内注释组前保留一个空行；组后紧贴下方语句时零空行，源中已有空行则保留一个。注释组之间原本没有空行时保持紧邻。

## indent

输入：

```lisp
procedure(foo()
bar(1)
)
```

开启：

```lisp
procedure(foo()
    bar(1)
)
```

关闭：

```lisp
procedure(foo()
bar(1)
)
```

关闭 `indent` 会同时关闭 `comments` 与 `wrapping`；诊断可用 `-v` 查看。

## spacing

输入：

```lisp
x=1 ;note
```

开启：

```lisp
x = 1  ; note
```

运算符两侧补空格；尾注释 `;` 前固定两个空格，`;` 后有内容时固定一个空格。

关闭：

```lisp
x=1 ;note
```

关闭 `spacing` 会同时关闭 `wrapping`；诊断可用 `-v` 查看。

## tight-brackets

输入：

```lisp
foo(a b {x y} v[i])
```

开启：

```lisp
foo(a b {x y} v[i])
```

关闭：

```lisp
foo( a b { x y } v[ i ] )
```

作用于圆括号、花括号与方括号。

## precedence-parens

输入：

```lisp
x = aaa + bbb * ccc + ddd
```

开启：

```lisp
x = aaa + (bbb * ccc) + ddd
```

只给优先级更高的子表达式补括号，同级左结合链保持原样；右结合同级用括号澄清：

```lisp
a - b - c
a ** (b ** c)
```

箭头链 `->`/`~>` 保持紧贴；`.` 不加优先级括号。

关闭：

```lisp
x = aaa + bbb * ccc + ddd
```

括号只表达已解析出的结合关系，不改变求值顺序。

## align-assignments

输入：

```lisp
a = 1     ; one
ab = 22   ; two
```

开启：

```lisp
a  = 1   ; one
ab = 22  ; two
```

顶层连续赋值的 `=` 对齐；有尾注释时 `;` 也按列对齐，`;` 前至少两个空格。

关闭：

```lisp
a = 1  ; one
ab = 22  ; two
```

非顶层赋值不做对齐，只规范运算符与尾注释空格。

## wrapping

输入 `foo(11111111 22222222)`，使用 `--line-width 20`。

开启：

```lisp
foo(
    11111111
    22222222
)
```

按行宽折行；多参数超宽时每个参数独占一行。

关闭：

```lisp
foo(11111111 22222222)
```

关闭后进入保守模式，保留原换行位置，只做空白、缩进、空行、注释与行尾归一。

## comments

输入：

```lisp
procedure(f()
; doc
1
)
```

开启：

```lisp
procedure(f()
    ; doc
    1
)
```

独立注释按当前块缩进。注释行不按行宽拆行，超宽时整行保留，避免破坏注释中的对齐图案。

关闭：

```lisp
procedure(f()
; doc
    1
)
```

注释保持原缩进；关闭 `comments` 会同时关闭 `wrapping`；诊断可用 `-v` 查看。

## end-marker

整文件格式化时，文件末尾不是 `; END` 则补上。输入：

```lisp
foo(1)
```

开启：

```lisp
foo(1)


; END
```

关闭：

```lisp
foo(1)
```

只作用于文件/目录参数或 `--stdin-path` 的整文件输入；`--lines` 选区与纯 stdin 片段不补。
