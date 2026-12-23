# cpp-coding-rules

[English](README.md) | **简体中文**

一个用于规范 AI 编程助手编写 C++ 代码的 [Agent Skill](https://agentskills.io/specification)：**改代码前立死规矩，声称“完成”前跑通机械审计**，杜绝“能编译但风格漂移、隐患暗藏”的代码。

## 解决 AI Coding Agent 的什么问题

没有硬约束时，AI 写 C++ / Qt 代码最常反复踩中以下四类坑：

| Agent 常见失误 | 实际踩坑表现 | `cpp-coding-rules` 如何解决 |
|---|---|---|
| **风格与结构漂移** | 代码能过编译，但随手混入前置声明、`.cpp` 里套 `namespace {}`、文件级 `static` 函数、单行 `if (bad) return;`、只调用一次的包装函数 | 编辑前锁定唯一的文件、类与命名布局（§1–§2） |
| **静默吞错与条件堆砌** | 用 `catch (...) { return 0; }` 吞掉 `std::stoi`/`stoul` 解析失败、下游打补丁掩盖上游 Bug、把 4 个以上 `&&`/`||` 塞进同一表达式 | 强制非抛出显式解析（`std::from_chars` / `QString::toUInt(&ok)`），单表达式 ≤3 个判断（§4） |
| **膨胀、所有权错乱与测试污染** | 函数越写越长超过 100–150 行；Qt 父子托管组件误用 `unique_ptr` 导致 double-free；`isTest` 分支渗入 `src/` | 限制函数体 ≤100/150 行（§1），区分通用 C++ 与 Qt 所有权（§5），测试缝隙统一收口到 `ForTests`（§6） |
| **靠“肉眼看一眼”误报完成** | 只扫局部或漏掉目录就宣称 *"Done — 风格已检查"* | 必须通过 `rg -P` / `audit.sh` + `audit_functions.py` 机械检查才允许报完成（§8–§9） |

---

## 通用 C++ 与 Qt 专项规则对比

大多数规则适用于**所有 C++ 项目**，少数条款专门针对 Qt 的父子对象树与事件模型：

| 维度 | 通用 C++（全部适用） | Qt 项目（额外约束） |
|---|---|---|
| **所有权（§5）** | 堆对象用 `std::unique_ptr` / `std::shared_ptr`；非持有回指指针用原始指针并标 `// borrowed`；异步观察用 `std::weak_ptr` | 父对象托管的 `QObject`/`QWidget` 子对象**必须保持原始指针**（配合 `qobject_cast` / `QPointer`），严禁套智能指针（防止二次释放） |
| **解析与异常（§4）** | 使用非抛出的 `std::from_chars` / `strtol`；`catch (...)` 仅允许用于 `main`/ABI/线程入口/`noexcept` 边界 | 用 `QString::toInt(&ok)` / `toUInt(&ok)`；允许在 Qt 顶层事件边界做兜底 `catch (...)` 并记录日志 |
| **类结构与文本（§1, §7）** | 所有 `class` 写在 `.h`，禁前置声明，`.cpp` 禁 `namespace {}`，测试缝隙用 `ForTests` | 同样适用于 `QObject`/`QWidget`/`QDialog` 子类；面向用户的 UI 文案用 `tr()`，内部日志保持英文 |

---

## Agent 执行流程

```mermaid
flowchart TD
    A["任务涉及 .h / .hpp / .cpp"] --> B{"哪种工作模式？"}
    B -- "常规功能 / 修 Bug" --> C["局部精确范围：仅约束改动涉及的行与函数"]
    B -- "显式调用 /skill:cpp-coding-rules 审计" --> D["目标全量范围：修复目标内全部违规"]
    C --> E["按 §1-§7 规则编写或重构代码"]
    D --> E
    E --> F["运行 §8 rg 检查或 audit.sh + audit_functions.py"]
    F --> G{"0 命中且函数 <=100 行？"}
    G -- "否 (FAIL)" --> H["修复标出的违规项"]
    H --> F
    G -- "是 (PASS)" --> I["附带脚本输出报告完成"]
```

---

## 改前 / 改后对比示例

### 1. 通用 C++：文件布局、辅助函数与参数传递（§1, §2, §5）
禁止前置声明、禁止 `.cpp` 中套 `namespace { }` 或 `namespace X { }`、禁止文件级 `static` 自由函数、禁止单行 `if (...) return;`。

```cpp
// ❌ 改前 (TaskRunner.h)
class RetryPolicy;                              // 前置声明隐藏依赖
class TaskRunner {
public:
    void schedule(const int& limit);            // 标量传 const 引用
    void estimate(const int& limit);

private:
    std::unique_ptr<RetryPolicy> mRetryPolicy;
};

// ❌ 改前 (TaskRunner.cpp)
namespace {                                     // .cpp 中的匿名命名空间
static int clamp(int v) { return v < 0 ? 0 : v; } // 文件级 static 函数 + 单字母变量 'v'
}
namespace acme::jobs {                          // .cpp 中包裹 namespace 块
void TaskRunner::schedule(const int& limit) { if (limit < 0) return; enqueueBatch(clamp(limit)); }
void TaskRunner::estimate(const int& limit) { estimateBatch(clamp(limit)); }
}

// ✅ 改后 (TaskRunner.h)
#include <memory>
#include "RetryPolicy.h"                        // 直接 include，不用前置声明

class TaskRunner final {
public:
    void schedule(int maxItems);                // 标量按值传递
    void estimate(int maxItems);

private:
    static int clampLimit(int maxItems);        // 复用辅助函数收归类私有成员
    std::unique_ptr<RetryPolicy> mRetryPolicy;  // 代码持有的堆对象 -> unique_ptr
};

// ✅ 改后 (TaskRunner.cpp)
using namespace acme::jobs;                     // .cpp 顶部用 using namespace，不包块

void TaskRunner::schedule(int maxItems)
{
    if (maxItems < 0)                           // 判断与 return 分行书写
        return;
    enqueueBatch(clampLimit(maxItems));
}

void TaskRunner::estimate(int maxItems)
{
    estimateBatch(clampLimit(maxItems));
}
```

### 2. 通用 C++：Fail-Fast 解析与条件拆分（§4）
单个条件表达式最多 3 个判断（`≤2` 个 `&&`/`||`）；禁止把解析失败静默吞成魔法默认值 `0`。

```cpp
// ❌ 改前：单表达式 5 个判断 + 宽泛 catch 把非法输入伪装成 ID 0
uint32_t parseRecordId(Mode mode, int offset, int limit, std::string_view text)
{
    if (!((mode == Mode::A || mode == Mode::B) && offset >= 0 && offset <= kMax && limit >= 0))
        return 0;
    try {
        return std::stoul(std::string(text));
    } catch (...) {
        return 0;                               // 损坏输入变成合法 ID 0 继续往下流转
    }
}

// ✅ 改后：独立早退守卫（每句 <=3 个判断）+ 非抛出显式解析
std::optional<uint32_t> parseRecordId(Mode mode, int offset, int limit, std::string_view text)
{
    if (mode != Mode::A && mode != Mode::B)
        return std::nullopt;
    if (offset < 0 || offset > kMax || limit < 0)
        return std::nullopt;

    uint32_t parsedId = 0;
    const auto* end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, parsedId);
    if (result.ec != std::errc{} || result.ptr != end)
        return std::nullopt;                    // 调用方必须显式处理失败
    return parsedId;
}
```

*（在 Qt 代码中，将 `std::from_chars` 替换为 `QString::toUInt(&ok)` 并检查 `!ok`。）*

### 3. 所有权与测试隔离：通用 C++ vs Qt（§5, §6）
通用 C++ 堆对象使用智能指针；**Qt 父子托管对象必须用原始指针**以避免二次释放。

```cpp
// ❌ 改前
class Panel : public QWidget {
    std::unique_ptr<QLabel> mLabel;             // Qt 隐患：QWidget 析构子控件时会 double-free
    Controller* mOwner = nullptr;               // 看不出是持有还是借用
    void sync(bool isTest = false);             // 测试分支污染生产接口
};

// ✅ 改后
class Panel final : public QWidget {
public:
    void sync();

private:
    std::unique_ptr<DataStore> mStore;          // 通用 C++：自有堆对象 -> 智能指针
    Controller* mOwner = nullptr;               // 通用 C++：非持有回指 -> 标 // borrowed
    QLabel* mLabel = nullptr;                   // Qt 专属：父控件托管子对象保持原始指针

public:  // Test-only access (ForTests)
    void setClockForTests(Clock* clock);
};
```

### 4. “完成”门禁：主观臆断 vs 脚本实测（§8, §9）

```text
❌ 改前："已完成 — 代码已人工检查，符合规范。"

✅ 改后：
$ skills/cpp-coding-rules/scripts/audit.sh src
FILES_SCANNED: 42
CHECK1_HITS: 0
CHECK2_HITS: 0
RESULT: PASS (canonical §8 checks clean; EXTRA and NOT VERIFIED still need judgment)

$ python3 skills/cpp-coding-rules/scripts/audit_functions.py src
   184 body  210 span  src/Parser.cpp:88  void Parser::parseFile()  [comment above: NO]
RESULT: FAIL
```

---

## 核心规范速览

| 章节 | 约束要点 |
|---|---|
| **§1 结构** | 函数体 ≤100 行（硬上限 150 行需附原因注释）；禁单调用点包装函数；`class` 写 `.h`；禁前置声明；`.cpp` 用 `using namespace`；每行一条语句。 |
| **§2 命名** | 禁单字母变量（`v`/`r`/`t`）及模糊缩写（`tmp`/`val`/`cb`）；回调按职责命名（`...Handler`/`...Observer`）。 |
| **§3 常量与数据表** | 复用或非自明字面量提取为 `static constexpr k...`；单 TU 只读 POD 表放 `.cpp`；禁泛化杂物头文件（`Utils.h`/`Common.h`/`Defs.h`）。 |
| **§4 条件与错误** | 单表达式 ≤3 个判断；枚举 `switch` 不写 `default:`；禁无边界 `catch (...)` 与 `std::sto*` 吞错包装。 |
| **§5 所有权** | C++ 自有堆对象用 `unique_ptr`/`shared_ptr`；回指指针标 `// borrowed`；**Qt**：父托管 `QObject`/`QWidget` 用原始指针。 |
| **§6 测试隔离** | `src/` 零 `isTest`/`#ifdef UNIT_TEST`；必要测试缝隙放类末尾 `public: // Test-only access (ForTests)` 下。 |
| **§7 注释与死代码** | 注释 ≤2 行且只写“为什么”；清理废弃路径与无用 `#include`；**Qt**：面向用户 UI 用 `tr()`。 |

---

## 仓库内容

- `skills/cpp-coding-rules/SKILL.md` — 完整规范（§0–§9）及标准 §8 `rg -P` 检查命令。
- `skills/cpp-coding-rules/references/audit-protocol.md` — 模块级全量审计与报告规范。
- `skills/cpp-coding-rules/scripts/audit.sh` — 自动化 §8 + 扩展检查脚本（优先 `rg`，自动降级到 GNU `grep -P` / Python 3；命中返回 `1`）。
- `skills/cpp-coding-rules/scripts/audit_functions.py` — 扫描超过 100 / 150 行的函数体。
- `tests/` — 两个审计脚本的单元测试。

## 安装

```bash
git clone https://github.com/newCman1/cpp-coding-rules.git
cp -r "$PWD/cpp-coding-rules/skills/cpp-coding-rules" ~/.pi/agent/skills/cpp-coding-rules
```

- **Pi package：** `pi install git:github.com/newCman1/cpp-coding-rules`
- **Claude Code：** 放到 `~/.claude/skills/cpp-coding-rules`
- **项目级：** 放到 `.agents/skills/cpp-coding-rules`

*（目录名需保持为 `cpp-coding-rules`，与 `SKILL.md` 中的 `name` 一致。）*

## 使用

编辑 C++ 文件时会自动加载，也可显式触发全量审计：

```text
/skill:cpp-coding-rules review src/core/Parser.cpp
```

独立运行审计脚本：

```bash
cd skills/cpp-coding-rules
scripts/audit.sh <dir|file>...               # 优先 rg，无 rg 时自动降级 GNU grep -P / Python 3
python3 scripts/audit_functions.py <dir>...  # 需 Python 3
```

> **接入存量项目提示：** 如果现有仓库已约定使用前置声明、`.cpp` 内匿名命名空间或 `.clang-format` 规则，建议在项目根目录 `AGENTS.md` 中写明覆盖条款，Agent 会按 §0 优先遵循项目约定。

## 测试

```bash
python3 -m unittest discover -s tests -v
```

## 开源协议

MIT — 详见 [LICENSE](LICENSE)。
