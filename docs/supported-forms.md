# 支持的语法 form 与格式化差异

本文枚举 `skfmt` **当前实际支持识别与格式化**的语法形式，并给出格式化前后的差异。示例均为当前实现的实际输出，回归用例见 `tests/`；工具不会对未列出的语法做猜测，遇到未确认结构时保留整个顶层 form 的原字节。

示例按默认 `format.indent = 4`、`format.width = 120` 书写；实际缩进与行宽以配置为准，正文中的“缩进 4 格”等价于“缩进一档”。

各格式分类（CATS）开关前后的差异见 [`categories.md`](categories.md)。
各布局方案的执行顺序与冲突裁决见 [`layout-rules.md`](layout-rules.md)。

## 读取器基础

| 形式 | 识别 | 格式化行为 |
| --- | --- | --- |
| 原子 `foo`、`?key`、`\@rest`、`1:2`、`x<3>`、`x<7:4>` | 是 | 原子边界不变，只在原子之间调整空白 |
| 字符串 `"..."` | 是 | 原样保留；可跨行，不折断、不改转义 |
| 行注释 `; ...` | 是 | 正文逐字保留，不按行宽折断；独立注释重排缩进，普通尾注释前两个空格，连续赋值组按列对齐 |
| 前缀 `'`、`` ` ``、`,`、`,@`、`#.` | 是 | 与后续 form 紧贴，不插空格 |
| 括号 `()`、方括号 `[]`、花括号 `{}` | 是 | 分别按调用/索引/列表与 progn 体处理 |
| CRLF / LF | 是 | 默认输出 LF；关闭 `eol` 分类后保留源行尾 |
| 空行 | 是 | 块内连续空行压成一个；顶层按语句/注释分隔规则（通常两行）。关闭 `blank-lines` 分类后保留原数量 |

前缀出现在赋值右侧时同样按前缀处理，例如：

```lisp
x=#.command
```

变为：

```lisp
x = #.command
```

## 调用与表达式

### C 风格调用

输入：

```lisp
foo(a b)
```

输出：

```lisp
foo(a b)
```

参数排布按行宽分三档：

1. 整体单行放得下：保持 `foo(a b c)`。
2. 单行放不下，但参数整体移到下一行放得下：头行、参数行、闭括号行共三行。
3. 参数行仍放不下：每个参数独占一行。

```lisp
foo(
    a b c
)
```

```lisp
foo(
    a
    b
    c
)
```

多行时不会把部分参数挤在一行、其余参数另起一行。嵌套调用从最外层开始逐层拆行，内层单行放得下就保持单行：

```lisp
foo1(
    foo2(a b c)
)
```

不会拆成 `foo1(foo2(` 开头的形状。

`?key value` 选项对视为一个整体，键与值留在同一行；同一调用里所有选项值都保持单行时，值列按最长键对齐：

```lisp
foo(1 2 ?a 333 ?bb 444)
```

```lisp
foo(
    1
    2
    ?a  333
    ?bb 444
)
```

选项对超宽且值是 `let`、`cond` 这类无法单行化的语句时，优先让值紧跟在键后拆行，而不是把键与值分列两行：

```lisp
foo(1 2 ?a let((b) b = 333 bar(b) b))
```

```lisp
foo(
    1
    2
    ?a let((b)
        b = 333
        bar(b)
        b
    )
)
```

有任一选项值拆行后，该调用不再做值列对齐。选项对本身放不下、值也不是多行语句时，键与值分列两行。

括号内侧默认紧贴，写 `foo(a b c)`。关闭 `tight-brackets` 分类后改为 `foo( a b c )`；该选项同时作用于花括号 `{x y}` / `{ x y }` 与方括号 `[1 2]` / `[ 1 2 ]`。

### S 风格调用

在代码位置，符号开头的括号列表会转成 C 风格：

```lisp
(foo a b)
```

```lisp
foo(a b)
```

已知特殊形式同样转换：

```lisp
(if c then a else b)
```

```lisp
if(c then a else b)
```

以下位置不转换：引号内、反引号模板结构、`let` 绑定表、`cond`/`case` 子句本身、formals、`defclass` slots、普通 C 调用参数内。

该转换是单向的：工具接受 S 风格输入，但输出固定为 C 风格，不提供 S 风格输出。

### 未知 head

```lisp
(myMacro (a b))
```

```lisp
myMacro((a b))
```

外层按调用转 C；参数内的括号列表保持原样，避免误读未知宏语法。

### 分组中缀表达式

```lisp
!(a && b)
```

```lisp
!(a && b)
```

括号内出现顶层中缀运算符时按“分组表达式”处理，不误判为 S 调用。

### 中缀运算符

支持：`~>`、`->`、`.`、`**`、`*`、`/`、`%`、`+`、`-`、`<<`、`>>`、`<`、`>`、`<=`、`>=`、`==`、`!=`、`&`、`~&`、`^`、`~^`、`|`、`~|`、`&&`、`||`、`:`，以及赋值 `=`、`:=`、`+=`、`-=`、`*=`、`/=`、`**=`、`|=`、`&=`；一元 `+ - ! ~ ++ --`，后缀 `++ --`。

赋值运算符和其余二元运算符即使紧贴也会拆分，并保证两侧至少一个空格。`~>`/`->` 保持紧贴；紧贴的 `a.b` 作为单个符号原样保留，带空格的 `a . b` 规范为单空格并按普通二元运算符处理；`1:2`、`-1:-2` 等冒号坐标对、`x<3>`/`x<7:4>` 位域与 `1e-9` 科学计数法整体保留。

```lisp
!(a&&b)
a+b*c
x==y
x<3>
x<7:4>
1e-9
obj->field
a->b()
```

```lisp
!(a && b)
a + (b * c)
x == y
x<3>
x<7:4>
1e-9
obj->field
a->b()
```

参数列表中的 `+`/`-` 还要尊重参数边界：运算符前有空白、运算符后没有空白的写法按新参数（一元表达式）处理，不会并入前一个参数。顶层 `a +b` 仍归一为二元 `a + b`；参数列表里 `foo(a +b)` 表示两个参数，保持 `foo(a +b)`。要表达二元减法，写成 `a - b` 或 `a-b`。

```lisp
translate(2 -3)
p->add(?seconds -5)
if(ang <= 0.0 -ang (2.0 * 3.14 - ang))
```

```lisp
translate(2 -3)
p->add(?seconds -5)
if(ang <= 0.0 -ang ((2.0 * 3.14) - ang))
```

赋值运算符即使紧贴也会拆分，并保证两侧至少一个空格：

```lisp
x=1
x =1
x= 1
x+=1
```

```lisp
x = 1
x = 1
x = 1
x += 1
```

`~>` 与 `->` 是例外：它们识别紧贴写法，并统一输出为紧贴形式。带括号的方法调用统一输出 `->`；不带括号的属性引用保持原符号：

```lisp
a~>b
a ~> b
a~>b()
obj~>field
car(g_edge)->x()
```

```lisp
a~>b
a~>b
a->b()
obj~>field
car(g_edge)->x()
```

方法调用带参数时整体保持一个表达式，不拆成属性访问与独立调用：

```lisp
ycGeom::Path(list(0:0 2:0) ?width 2)
    ->toLegalPathPoints(?edge 1.5)
```

```lisp
ycGeom::Path(list(0:0 2:0) ?width 2)->toLegalPathPoints(?edge 1.5)
```

方法链超出 `--line-width` 时，在 `->` `~>` 前折行；换行后的行以 `->` `~>` 开头时，上一行行末写 `\`：

```lisp
object_with_long_name->method_one()->method_two()->method_three()
```

```lisp
object_with_long_name\
    ->method_one()\
    ->method_two()\
    ->method_three()
```

方法调用参数自身需要换行时，参数行与闭括号行不加 `\`；下一个方法调用可以直接接在闭括号后：

```lisp
object_with_long_name\
    ->method_one(
        value1
        ?arg2 value2
    )->method_two(
        value1
        ?arg2 value2
    )
```

`/`、`*`、`+`、`-` 等紧贴在后一个操作数前的写法也会识别，例如 `remainder(n 3600)/60` → `remainder(n 3600) / 60`。

```lisp
x = a + b * c
```

```lisp
x = a + (b * c)
```

`precedence-parens` 分类开启时，高优先级子表达式补括号，便于人眼确认结合关系；同级左结合链保持原样，右结合同级用括号澄清：

```lisp
a + b * c
a ** b ** c
```

```lisp
a + (b * c)
a ** (b ** c)
```

关闭该分类后输出 `a + b * c`、`a ** b ** c`。

超宽时在最低优先级运算符前断行，运算符置于续行行首。续行缩进跟随表达式起始行：从行首开始的表达式（`setof` / `exists` 体、参数块、赋值括号块）与首个操作数同列；贴在头行内容之后的表达式（`when` / `if` 的条件）沿用该行缩进加 4 格。同一优先级的连续运算按每个运算符逐行展开，首行只保留链头操作数，不在行尾贪心填充后续项。`when`、`unless`、`if` 等 hanging 表单的首个参数即使内部需要换行，也从 `(` 后开始，不整体下移。

操作数与后续运算符之间可以夹行尾注释；格式化后注释跟随左侧操作数，运算符仍在续行行首，不会把 `&&` / `||` 拆成两个 `&` / `|`。

赋值右侧的超宽二元表达式使用括号块；括号独占首尾行，内部链头与各运算符同列缩进 4 格：

```lisp
x = (
    aaa
    + (bbb * ccc)
    + ddd
)
```

### 索引

```lisp
_TypeCache[name]
```

```lisp
_TypeCache[name]
```

索引默认紧贴；关闭 `tight-brackets` 后写 `_TypeCache[ name ]`。

连续索引保持紧贴，不拆成两个表达式：

```lisp
v["server"]["host"]
```

```lisp
v["server"]["host"]
```

### 位域

SKILL 位域支持单个比特、范围和表达式后的位域。基址与 `<...>` 之间允许空白，格式化时去掉；`<` 与 `>` 内部不能有空白，否则按比较运算或非法语法处理：

```lisp
x<3>
x <3>
x <3:0>
x<7:4>
x<7:4> = 0b1010
(x + 4)<4:3>
(x + 4) <4:3>
arr[i]<7:4>
arr[i] <7:4>
x < 3
```

```lisp
x<3>
x<3>
x<3:0>
x<7:4>
x<7:4> = 0b1010
(x + 4)<4:3>
(x + 4)<4:3>
arr[i]<7:4>
arr[i]<7:4>
x < 3
```

位域内部只允许整数常量或变量名；表达式要先算到变量或用括号包起来。位域赋值的左侧必须是符号：`x<7:4> = 0b1010` 合法，`arr[i]<7:4> = ...` 在语言层报 `setqbitfield` 错误，格式化器只按读取形式处理 `arr[i]<7:4>`。`x < 3` 是普通比较；`x < 3>`、`x< 3 : 0 >` 等 `<...>` 内部带空白的写法是非法语法，默认原样保留。

### 一元与后缀运算符

除一元加号只支持附着写法（`+i`）外，其余一元/后缀运算符的附着与空白分隔写法都识别为同一表达式；引号前缀后的符号保持原样：

```lisp
(!state)
!obj->isReady()
~mask
+i
'!foo
x++
x ++
```

```lisp
(!state)
!obj->isReady()
~mask
+i
'!foo
x++
x++
```

### 花括号体

```lisp
{nil ,@l_body}
```

```lisp
{
    nil
    ,@l_body
}
```

单行时默认写 `{x y}`；关闭 `tight-brackets` 后写 `{ x y }`。作为调用参数参与三档排布，自身仍放不下时 `{` 与 `}` 各占边界，体缩进 4 格。

### `list` 调用

`list` 能单行则单行；需要换行时**每个元素独占一行**，不使用第二档，也不做同行填充：

```lisp
list("first long element ..." "second long element ..." "third long element ...")
```

```lisp
list(
    "first long element ..."
    "second long element ..."
    "third long element ..."
)
```

## 特殊形式

### `procedure` / `defmacro` / `defmethod`

```lisp
procedure(foo(a "t")
; doc
a = 1)
```

```lisp
procedure(foo(a "t")
    ; doc
    a = 1
)
```

签名行同样受 `--line-width` 约束，但函数名固定在头行，形参列表按三档处理：

1. 整行放得下：保持单行。
2. 放不下，但形参整体移到下一行放得下：头行保留 `procedure(函数名(`，形参一行，callspec 闭括号一行。
3. 仍放不下：每个形参项独占一行。

以下三例分别对应三档，不是同一文件连续格式化的结果。

```lisp
procedure(foo(alpha beta gamma delta)
    1
)
```

```lisp
procedure(foo(
    alpha beta gamma delta
)
    1
)
```

```lisp
procedure(foo(
    alpha
    beta
    gamma
    delta
)
    1
)
```

多行时不会把部分形参挤在一行、其余另起。`\@optional` / `\@key` 单独成行作为段标记，`\@rest` 与它的参数同行；callspec 末尾的 argstring 不当作形参，形参行放不下时单独成行。`; -> type` 尾注释在多行签名中跟在 callspec 闭括号行。docstring 不折断，放不下时移到 body 前单独一行。`defmacro` / `defmethod` 使用同一规则，头行分别为 `defmacro(函数名 (` 和 `defmethod(函数名 (`。体逐 form 一行并缩进 4 格。

### `defclass`

```lisp
defclass(Point () (x(\@initarg x \@initform 0.0) y()))
```

```lisp
defclass(Point () (
    x(
        \@initarg x
        \@initform 0.0
    )
    y()
))
```

槽列表与槽选项均块状缩进；结尾 `))` 对齐 `defclass`。

### `lambda`

```lisp
self->f = lambda((a b "gg")  ; -> t
a = 1)
```

```lisp
self->f = lambda((a b "gg")  ; -> t
    a = 1
)
```

作为外层表达式的一部分被整体单行化时，`lambda` 可保持单行，可含多个简单体表达式；单独作为语句渲染时签名留在首行、体逐条拆行：

```lisp
_AssertError(lambda(() tab->row(2) t) "table: row beyond end errors")
```

```lisp
_AssertError(lambda(() tab->row(2) t) "table: row beyond end errors")
```

### `inScheme` / `inSkill`

```lisp
inScheme(
defmethod(x (self(A))  ; -> t
1
))
```

```lisp
inScheme(
defmethod(x (self(A))  ; -> t
    1
)
)
```

作为顶层语句时，体内语句逐条拆行。位于非顶层位置（例如调用参数或 `let` 体）且体内只有一条语句并能单行放下时，与普通调用一样保持单行：

```lisp
foo(inScheme(short_command))
foo(inSkill(short_command))
```

```lisp
foo(inScheme(short_command))
foo(inSkill(short_command))
```

体默认与 `inScheme` / `inSkill` 同列（0 相对缩进）；配置 `rules.inScheme = "indent"` 可改为缩进 4 格，`inSkill` 同样适用。

### `let` / `letseq` / `letrec` / `prog`

```lisp
let((len i)
len = 1)
```

```lisp
let((len i)
    len = 1
)
```

`let` / `prog` 需要多行排版时，绑定表优先保留源码中已有的行分组：源码为多行且每组在当前缩进下不超宽时保留原有分组；源码为单行且放得下则保持单行。只有源码单行超宽，或某一组仍超宽时，才按块状缩进紧凑装行：以绑定项/变量为装行单位，每行尽量多放，放不下才换行，不逐个 token 独占一行。闭合括号与 `let` 同列；体逐 form 一行并缩进 4 格。

```lisp
prog((alpha beta
      gamma delta)
    body)
```

```lisp
prog((
        alpha beta
        gamma delta
    )
    body
)
```

假设 `--line-width 40`，单行超宽的绑定表会紧凑装行：

```lisp
let((alpha beta gamma delta epsilon zeta eta theta)
    body)
```

```lisp
let((
        alpha beta gamma delta epsilon
        zeta eta theta
    )
    body
)
```

### `if`（含 `then` / `else`）

```lisp
if(ca == cb
then
i++
j++
else
a = 1)
```

```lisp
if(ca == cb
then
    i++
    j++
else
    a = 1
)
```

`then` / `else` 与 `if` 同列，分支体缩进 4 格。无 `then`/`else` 且能放下时允许单行。

### `when` / `unless` / `while`

```lisp
while(i <= n
i++)
```

```lisp
while(i <= n
    i++
)
```

条件留在首行，体缩进 4 格。

### `foreach` / `setof` / `exists` / `for`

```lisp
foreach(item items
a = 1)
```

```lisp
foreach(item items
    a = 1
)
```

`foreach`、`setof`、`exists` 的首行尽量保留 `[map*] 变量 列表表达式`；只有这一段超宽时才把列表表达式移到下一行：

```lisp
foreach(mapcar x list(1 2 3)
    long_long_command
)
```

```lisp
foreach(mapcar x
    list(1 2 3)
    long_long_command
)
```

不带映射函数（`map`、`mapc`、`mapcar`、`mapcan`、`maplist`、`mapcon`）时规则相同。多变量时 `foreach`、`setof`、`exists` 的各个列表表达式同样尽量留在首行。

体是超宽二元表达式时，运算符与体首列对齐：

```lisp
setof(mapcar x list(1 2 3)
    aaaaaaaaaaaaaaaa
    && bbbbbbbbbbbbbbbb
    && cccccccccccccccc
)
```

`for` 的首行保留变量、起始值与结束值，放不下时逐项下移；体缩进 4 格。

### `ycWith`

`ycWith` 与 `foreach` / `setof` / `exists` 使用同一套头行布局：首行尽量保留绑定名与对象表达式，体表达式另起一行并缩进 4 格；这一段超宽时把对象表达式下移。绑定名按数据解析，对象与体按代码解析，因此体内的 S 风格调用会转为 C 风格。`ycWith` 同时加入 `rules.hanging` 默认值。

```lisp
ycWith(p makeInstance('WithOk) foo(1 2 3) bar(4))
```

```lisp
ycWith(p makeInstance('WithOk)
    foo(1 2 3)
    bar(4)
)
```

假设 `--line-width 28`，头部超宽时对象表达式与体逐行下移：

```lisp
ycWith(p makeInstance('WithOk) foo(1 2 3) bar(4))
```

```lisp
ycWith(p
    makeInstance('WithOk)
    foo(1 2 3)
    bar(4)
)
```

省略体时能单行放下就保持单行：`ycWith(p makeInstance('WithOk))`。

### `cond`

```lisp
cond((a (foo b)) (t nil))
```

```lisp
cond(
    (a foo(b))
    (t nil)
)
```

子句逐行；子句本身保持括号列表，测试与体中的调用可转 C。`cond` 不做列对齐。

### `case`

```lisp
case(x
("a" 1)
("bb" 2)
(t 3))
```

```lisp
case(x
    ("a"  1)
    ("bb" 2)
    (t    3)
)
```

所有子句都是“键 + 单个值”且能单行时，按最长键对齐值列；否则块状。配置 `rules.case = "block"` 可关闭对齐。

### `ycErrorCase`

与 `case` 相同的多分支布局：首个错误表达式留在头行，各分支逐行排列，不做列对齐。

```lisp
ycErrorCase(err
(ycException::IOError
getMessage(err)
)
((ycException::ValueError ycException::TypeError) "value-or-type")
(t "other")
)
```

```lisp
ycErrorCase(err
    (ycException::IOError getMessage(err))
    ((ycException::ValueError ycException::TypeError) "value-or-type")
    (t "other")
)
```

分支首项按数据解析（类名或类名列表），分支体按代码解析，因此体内的 S 表达式会转成 C 风格。首个表达式放不下时下移到下一行，与 `case` 一致。

### `errset`

按普通调用处理，不做特殊排版，参数按行宽三档排布：

```lisp
errset({nil ,@l_body} nil)
```

```lisp
errset(
    {nil ,@l_body} nil
)
```

```lisp
errset(
    {nil ,@l_body}
    nil
)
```

参数行仍放不下时，花括号体再展开：

```lisp
errset(
    {
        nil
        ,@l_body
    }
    nil
)
```

### `ycTry`

带 `?except` / `?finally` 分段时整块排版：体逐条拆行，每个分段以关键字开头，处理器紧跟在关键字后；处理器放不下时在处理器内部拆行，不把关键字与处理器分列两行。

```lisp
ycTry(foo(1 2 3) ?except bar(4 5 6))
```

```lisp
ycTry(
    foo(1 2 3)
    ?except bar(4 5 6)
)
```

处理器是 `let`、`ycErrorCase` 等多行语句时，同样从关键字后开始：

```lisp
ycTry(foo(1) ?except let((a) a = 1))
```

```lisp
ycTry(
    foo(1)
    ?except let((a)
        a = 1
    )
)
```

多个处理器表达式固定写成花括号体并逐行展开，即使单行放得下也一样；没有写花括号的连续处理器会自动补 `{}`（`progn` 语法糖）：

```lisp
ycTry(foo(1) ?except a b)
```

```lisp
ycTry(
    foo(1)
    ?except {
        a
        b
    }
)
```

`?finally` 与 `?except` 规则相同。只有体、没有分段的 `ycTry(...)` 仍按普通调用三档排布。

### `progn` / `unwindProtect` / `setq`

按普通控制形式处理：能单行则单行；需要拆行时体逐条缩进 4 格（首项不悬挂）。

## 注释与空白

### 独立注释与尾注释

```lisp
procedure(foo(a "t")
; doc
a = 1  ; trailing
)
```

```lisp
procedure(foo(a "t")
    ; doc
    a = 1  ; trailing
)
```

注释正文不变；独立注释重排到当前块缩进，普通尾注释前固定两个空格，连续赋值组按列对齐。注释行不参与 `--line-width` 折行，超宽时整行保留，便于用注释绘制对齐图案。

### 顶层语句之间

顶层语句（定义、调用、控制形式等）之间默认保留两个空行。相邻语句如果格式化后都只占一行，且源中原本紧贴，则保持紧邻：

```lisp
foo(1)
bar(2)
```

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

顶层连续赋值语句视为一组：组内不插入空行；源中已有空行时保留两个空行。

```lisp
a = 1
b = 2


c = 3
```

```lisp
a = 1
b = 2


c = 3
```

赋值语句与非赋值语句属于不同类别：即使源中原本紧贴，两类之间也固定保留两个空行。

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

顶层注释组前固定两个空行；组后紧贴下方语句时保持零空行，源中已有空行则保留两个空行。块内注释组前保留一个空行；组后紧贴下方语句时零空行，源中已有空行则保留一个空行。注释组之间原本没有空行时保持紧邻。该规则属于 `blank-lines` 分类。

```lisp
procedure(f()
foo(1)
; doc
; more
bar(2)
)
```

```lisp
procedure(f()
    foo(1)

    ; doc
    ; more
    bar(2)
)
```

### 同一行多个语句

```lisp
a=1 foo(1 2 3) bar(4)
```

```lisp
a = 1


foo(1 2 3)
bar(4)
```

同一原始行上的多个语句拆成独立行。同类语句如果格式化后都只占一行，则保持紧邻；任一语句需要多行，或赋值与非赋值语句混排时，按分组规则插入两个空行，第一次格式化就生效。来自其他原始行的顶层语句按顶层空行规则处理：相邻单行语句可保持紧邻，赋值与非赋值语句之间固定两个空行，需要多行或源中已有空行时同样保留两个空行。块内同一行的多个语句同样拆成独立行。

### 空行

```lisp
a = 1



b = 2
```

```lisp
a = 1

b = 2
```

块内连续空行压成一个；顶层语句之间的空行见上节。

非顶层块内的定义之间不强制两个空行：源中原本紧邻则保持紧邻，源中原本有空行则压缩为一个。

```lisp
procedure(outer()
procedure(inner1()
1
)
procedure(inner2()
2
)
)
```

```lisp
procedure(outer()
    procedure(inner1()
        1
    )
    procedure(inner2()
        2
    )
)
```

### 连续赋值

```lisp
a = 1
ab = 2  ; ab is a variable
abc = 33  ; abc is a variable
```

```lisp
a   = 1
ab  = 2   ; ab is a variable
abc = 33  ; abc is a variable
```

连续、之间没有空行的**顶层**赋值语句成组对齐 `=` 与行尾注释；空行、非赋值语句或独立注释会结束分组。对齐后若超出 `--line-width`，该组保持不对齐。关闭 `align-assignments` 分类后不对齐。非顶层（如 `procedure`、`let` 内）的连续赋值只规范运算符两侧空格，不做对齐。选区格式化时，完整覆盖顶层语句的选区仍按顶层处理并对齐；选区落在某个顶层 form 内部时按非顶层处理。

### 文件尾标记

```lisp
foo(1)
```

```lisp
foo(1)


; END
```

`end-marker` 分类默认开启。整文件格式化时，如果最后一个非空行不是 `; END`，就在文件末尾补上该标记；空文件保持为空。已有 `; END` 时不会重复添加。存在未确认或非法 form（opaque）时不补标记，避免改动本来就不完整的文件。`--lines` 选区格式化与纯 stdin 片段不补标记。

## 不转换与安全保留

### 原样保留（opaque）

默认 `opaque` 下，包含以下结构的**整个顶层 form** 按原字节保留；若同一行还有其它 form，则整行一起保留，默认静默（`-v` 显示诊断）。`--strict` 下直接报错；`--best-effort` / `safety.unknown = "conservative"` 下整份输入改用保守空白布局。`--lines` 选区格式化时，含未确认语法的片段按 `opaque` 处理（该顶层 form 原样保留），选区其余部分继续格式化；`conservative` / `--best-effort` 同样降级为 `opaque`。

| 形式 | 示例 | 原因 |
| --- | --- | --- |
| 运算符头列表/调用 | `(+ a b)`、`+(a b)` | SKILL 中运算符不是可调用函数头 |
| 块注释 | `/* ... */` | 读取器语法未确认 |
| 竖线符号 | `\|quoted symbol\|` | 读取器语法未确认 |
| 未知 `#` 前缀 | `#<...` | 读取器语法未确认 |
| 未闭合字符串/括号 | — | 直接报错，不产生格式化输出（stdin 模式回写原文） |

### 不转换但继续排版

以下结构不会被当成 C 风格调用转换，但空白、缩进与行宽仍照常处理，语义不变：

| 形式 | 示例 | 行为 |
| --- | --- | --- |
| 非符号头列表 | `(1 2)`、`((lambda ...) a)` | 保留列表形式并按数据列表排版；非符号原子头会产生诊断（默认静默） |
| 注释阻碍转换 | `(foo ; c` 换行 `a)` | 保持列表形式，不转 `foo(a)`，注释随列表一起排版 |

非符号原子头与注释阻碍转换会产生诊断；这些结构都不进入 opaque。诊断默认静默（`-v` 可见），`--strict` 下视为错误，`--best-effort` / `conservative` 在出现诊断时改用保守空白布局。

空格式调用（`foo (a)`）按 SKILL 语义是两个 form：符号 `foo` 与零参调用 `(a)`。格式化后会拆成两行，`(a)` 按 S→C 转成 `a()`。

## 保守模式

不含 `wrapping` 的分类组合（例如 `--cats eol blank-lines indent spacing tight-brackets align-assignments comments`）关闭结构重排，保留原始换行位置，只做：

- 缩进（按括号深度，4 空格）
- 行内空白归一（不含 `spacing` 时保留原间距）
- 括号内侧空格：默认紧贴；不含 `tight-brackets` 时按源间距保留，不强制加空格
- 注释缩进（不含 `comments` 时保留原列）
- 空行归一（不含 `blank-lines` 时保留原数量）
- 行尾与结尾换行（不含 `eol` 时保留）

该模式适合不想产生大面积 diff 的场景；结构重排仍以默认模式为准。

## 选区格式化

`--lines A:B` 只把选中行当作独立片段格式化，不会扩展到外层 form：

- 选区按完整行处理，`A:` / `:B` 为开放区间；多个选区重叠时合并。
- 片段以首个非空行的缩进作为起始缩进，避免局部格式化顶到列首；`--base-indent N` 可覆盖。
- 片段不套用顶层空行规则，避免局部格式化凭空增行。
- 选区外文本逐字保留。
- 片段不完整（括号未闭合、处于多行调用或 `cond` 子句中间）或替换后整体结构不成立时，选中行保持原样（默认静默，`-v` 显示诊断）；不会退化为整文件重排。
- 片段含未确认语法时，该顶层 form 原样保留，片段内其余可识别部分继续格式化（`conservative` / `--best-effort` 同样降级；`--strict` 仍报错）。

## 行宽

默认行宽上限为 120，可通过 `--line-width N` 覆盖，或在 `skfmt.toml` 中设置 `format.width`。行宽是对整行的全局限制（含缩进），只影响结构重排与换行决策，不折断字符串、原子与注释行；索引的 `base[` / `]` 保持紧贴，索引表达式内部仍可折行。

调用参数按三档排布：单行 → 参数整体移到下一行 → 每个参数独占一行。多行时不混排；嵌套调用从最外层开始拆行。`list` 换行时固定每个元素独占一行。

`procedure`、`defmacro`、`defmethod` 的签名行同样按三档排布：函数名固定在头行，形参列表整体判断行宽；只有形参整体下移后仍超宽才逐项拆行。argstring、docstring 与签名行尾注释属于签名尾巴，不按普通形参拆散。
