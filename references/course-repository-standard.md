# 课程仓库标准 v1.0

状态：首版契约，已用于示范课程及平台导入测试。规范与 [JSON Schema](../schemas/course.schema.json) 同仓维护；字段结构以 Schema 为准，跨字段/文件语义以本文为准。仓库应固定使用明确的规范 tag/commit，门户仅接受已打包支持的 `schema_version`，不能静默忽略不支持的字段。

## 1. 课程发布形态

一仓库对应一门课程，根目录必须有 UTF-8 编码的 `course.json`。可直接发布的 HTML、CSS、JS、图片、字体与下载附件必须已提交；平台不执行仓库内的构建、安装或生成脚本。课程可以在自己的 CI 生成静态文件后提交到发布分支，但导入提交必须包含全部成品。

课程在浏览器内完成教学交互，不依赖课程专属 Python/Node 服务，也不调用门户会话或管理接口。库、字体和渲染器应本地提供，不依赖在线 CDN。外部参考文献可使用明确的 HTTPS 链接，但不能成为课程运行依赖。

推荐目录，保留既有合法路径，不强制搬动旧课程：

```text
course-repo/
  course.json
  README.md
  web/index.html                  # 课程自己的目录入口
  web/shared/                     # 本课程公共交互和样式
  web/vendor/                     # 本地依赖及许可证
  lessons/<group>/<lesson>/web/   # 单课时入口及资源
  lessons/<group>/<lesson>/code/  # 明确向学习者开放的代码下载
  assets/                        # 封面、制作人头像、共享图片等
  tests/                         # 作者 CI 使用，不发布
  scripts/                       # 作者工具，不发布
```

不要求课程使用 Vue、React 或某种课件 UI；门户技术栈与课程静态实现互不绑定。服务器只发送文件，不执行 `.m`、`.py` 等下载程序。

采用随技能提供的课堂讲授版时，作者从同一份讲稿生成原生 HTML 和可编辑 PowerPoint，保留课时的稳定 ID。桌面讲义与演示文稿采用 16:10，手机页面按内容重排。网页在课时内提供可选择的正文、离线 KaTeX 与 MathML、分步推导、实验、作答与反馈。演示文稿保存可编辑的 Office Math 公式和数值图表。

在 v1 清单中，`lessons[].entry` 指向讲义，PPTX 可通过 `resources[]` 的 `document` 类型关联课时。课程根目录的 `slides.json` 是这一生成器的作者文件，其中 `coverage` 把每讲实际教授的主题、教材位置及各页标题连起来，课程首页据此生成跳页链接。将讲义引用的 KaTeX 脚本、样式、字体和许可证随静态成品纳入发布白名单。构建环境与验收步骤见[分讲课件制作与验收](lesson-presentations.md)。

## 2. URL 与路径

区分两类路径：

1. `course.json` 的 `entry`、图片 `path`、附件 `path` 和 `publish.include` 相对仓库根目录。例如 `lessons/theory/t01/web/index.html`，不能写前导 `/`、`./`、`..`、反斜杠、URL、query 或 fragment。
2. 页面内路径相对文档、样式文件或明确的 JS 模块 URL。允许 `../../`，但解析后的目标必须仍在该发布包内。例如位于 `lessons/theory/t01/web/index.html` 的页面可引用 `../../../../web/shared/deck.js`。

清单路径的每段以 ASCII 字母或数字开头，后续仅使用 ASCII 字母、数字、点、下划线、连字符；不含空格或百分号编码。目录大小写敏感。展示标题可自由使用中文，文件名遵循上述约定以确保跨系统一致。

挂载示例：

```text
仓库文件：lessons/theory/t01/web/index.html
线上文件：/courses/algebra/releases/r123/lessons/theory/t01/web/index.html
页面样式：../../../../web/shared/deck.css
最终请求：/courses/algebra/releases/r123/web/shared/deck.css
```

禁止 `src="/assets/a.png"`、`fetch('/data.json')`、硬编码 `localhost` 或线上域名、`<base>` 标签、跨课程相对跳转。课程内部链接显式指向文件（如 `index.html`），不依赖服务器目录索引。查询参数和 fragment 可用于页面内部交互；禁止 `javascript:` 链接和协议相对 URL。

CSS `url()` 按 CSS 文件位置解析，ES module 的资源可用 `new URL('./file.json', import.meta.url)`；普通脚本中的 `fetch` 按文档地址解析，不能误当作脚本相对路径。动态引用也必须能在任意前缀运行。

v1 禁止 Service Worker，避免其路径作用域和离线缓存绕过统一的版本/会话行为。允许 `data:` 内嵌小型图像和浏览器临时 `blob:` 下载，但它们不作为清单图片路径。

浏览器本地缓存键应以 `course:<slug>:lesson:<lesson_id>:` 开头，不用带发布版本的 `location.pathname` 作为身份。localStorage 仅存非敏感的本地练习状态，同浏览器不同账号可能共享，不能标为平台个人学习记录。正式多用户进度需以后由门户的受鉴权接口实现。

## 3. 顶层元数据

| 字段 | 必填 | 含义 |
| --- | --- | --- |
| `schema_version` | 是 | 当前为 `1.0`，不是课程内容版本；内容版本使用 Git commit |
| `slug` | 是 | 平台内唯一稳定标识，2–80 位小写字母/数字/连字符；须匹配管理员登记值 |
| `title` | 是 | 课程名称，1–120 字符 |
| `summary` | 是 | 列表摘要，1–300 字符 |
| `description` | 是 | 详情介绍，纯文本，1–10000 字符 |
| `language` | 是 | 如 `zh-CN`；格式为语言段及可选子标签 |
| `tags` | 是 | 1–20 个去重标签，每个 1–40 字符；用于初期检索与筛选 |
| `level` | 否 | `introductory` / `intermediate` / `advanced` |
| `entry` | 是 | 课程入口 `.html` 文件，根目录相对路径 |
| `images` | 是 | 至少一张 `cover`；封面、展示图等由该数组定义 |
| `creators` | 是 | 至少一个制作/教学参与者，且至少一人具有 `author` 角色 |
| `groups` | 是 | 至少一个教学分组，例如理论、上机；普通课程可只有一个“课程内容”分组 |
| `chapters` | 是 | 章节目录，可为空；不等同于课时或授课次数 |
| `lessons` | 是 | 课时列表；可含计划条目，但一个可发布版本至少有一项 `published` |
| `resources` | 是 | 向学习者展示的下载资源，可为空 |
| `publish` | 是 | 静态发布的精确范围 |

所有文本是纯文本，门户转义后呈现，不把正文当作 HTML/Markdown 执行。要求非空的文字字段还须通过去除首尾空白后非空的语义检查。所有实体 ID 使用小写字母、数字和单连字符，长度 2–80；ID 不表示排序。未知字段拒绝，新增字段需发布新契约并升级导入器，不能依赖静默丢字段。

不允许填写 `lesson_count`、`chapter_count`、`course_count` 等统计字段。不把仓库 URL、分支、登录用户、权限、Git 凭据、密钥或服务器路径放入清单。

## 4. 图片与制作人

`images[]` 项含：`id`、`role`、`path`、`alt`；可选正整数 `width`、`height`。`role` 为 `cover` 或 `gallery`。每门课程恰好一张封面，推荐 16:9、至少 1280×720；推荐尺寸不作为导入阻断。图片格式为 PNG/JPEG/WebP/GIF，需验证实际文件类型；清单封面和头像不接收可执行 SVG/HTML。课程内部可以使用自身受信任的 SVG 图形。

`creators[]` 项含：

- `id`：署名者稳定 ID，可跨课程复用；新作者应确认分配，不按姓名猜测同一人。
- `name`：展示姓名。
- `roles`：非空数组，从 `author`（课程制作）、`instructor`（授课）、`editor`（编辑）、`reviewer`（审校）选择；可兼任。
- 可选 `organization`、`team`、`bio`、`avatar`（含 `path`、`alt`）。

数组顺序决定署名顺序。制作人记录是内容署名，不自动创建用户或获得课程管理权限。跨课程相同 ID 若名称/机构不同，导入时提示管理员核对，但保留各版本署名快照，不让某课程覆盖其他课程作者资料。v1 作者筛选按稳定 ID 汇总，姓名作为搜索文本。

## 5. 分组、章节与课时

`groups[]`：`id`、`title`、可选 `summary`。用于独立授课顺序，例如 theory 与 lab；顺序按数组位置。

`chapters[]`：`id`、`title`、可选 `summary`、`parent_id`。支持两层目录（顶层章节、下一层小节），父 ID 必须存在，不能自引用或成环；同级顺序按数组顺序。更深目录留待明确需求后扩展，不用任意 JSON 树替代可查询关系。

`lessons[]` 项含：

| 字段 | 说明 |
| --- | --- |
| `id`、`title`、`summary` | 稳定身份及可检索信息 |
| `group_id` | 恰好属于一个教学分组；按 lessons 数组中的相对顺序排列 |
| `kind` | `theory` / `lab` / `project` / `reading` |
| `chapter_ids` | 关联零至多个章节，关系允许多对多 |
| `creator_ids` | 一个或多个本课程制作人 ID |
| `status` | `published` / `planned` |
| `entry` | published 必填的 HTML 入口；planned 禁止提供入口 |
| `keywords` | 去重关键词数组，可为空 |
| `duration_minutes` | 可选正整数，作者估算教学时长，不从幻灯片页数推断 |
| `cover_image_id` | 可选，引用本课程 images 中的图片 |

`lessons` 数组顺序在各分组、各章节过滤后保持，数据库保存显式 position。一个课时可以跨多个章节，但只计一次。一个章节可以尚无已发布课时。改标题或搬目录保留 ID；下线课时应从新版本删除或变更为计划内容，旧版本记录保留以供审计，访问策略由平台决定。

## 6. 下载资源与发布白名单

`resources[]` 项包含 `id`、`title`、`kind`（`code` / `dataset` / `document`）、`path`、`lesson_ids`。关联的课时必须存在；空数组表示课程级资源。门户展示资源并生成受鉴权下载链接。页面还可链接白名单内的其他文件，只有 resources 中的资源计入门户展示资源数。

`publish.include` 是仓库相对的文件/目录路径数组，目录必须以 `/` 结尾。v1 不使用 glob，不设 exclude，避免跨语言匹配差异。仅允许 `web/`、`assets/`、`lessons/` 下的内容；可以精确到单个文件。

例如现有课程可开放 `web/`、`assets/`、`lessons/theory/T01-introduction-error-analysis/web/`、`lessons/lab/01-matlab-basics/web/`、`lessons/lab/01-matlab-basics/matlab/`，但不能直接开放 `lessons/` 或整讲根目录。

`lessons/` 下的目录白名单必须至少到 `<group>/<lesson>/<content>/` 层级；文件白名单也必须位于该层级或更深处。所有路径仍接受全局禁止规则：任何隐藏段、`_template`、`refer`、`teacher`、`private`、`scripts`、`tests`、`logs`、`node_modules`、`__pycache__`、凭据文件和 `.git` 内容不得发布。保留第三方资源必要的 LICENSE 文件。目录白名单需要作者保证其中全部文件可向所有获权学习者公开，平台不会识别“答案是否应该对学生隐藏”。

所有入口、封面、头像、资源和本地页面依赖必须落在白名单实际文件集合内，且存在于同一个 Git commit。拒绝符号链接、Git 子模块、未展开 LFS 指针和空路径。目录不会生成可浏览列表；`.m` 等下载文件使用安全 MIME 或附件响应，禁止当作服务器脚本执行。

发布前上限：清单 1 MiB、20000 个文件、单文件 50 MiB、总展开大小 500 MiB；可由管理员部署配置调整。上限在下载/checkout 和复制阶段都执行；不得在先耗尽磁盘后才检查。大量视频使用另一种明确设计的媒体方案，不能通过放宽无限大小导入。

## 7. 数量口径与数据导入

| 名称 | 计算方式 |
| --- | --- |
| 门户课程数 | 当前用户可见且已上架、存在当前发布版本的课程总数 |
| 章节数 | 顶层章节数量；另外返回 `section_count` 表示所有层级节点总数 |
| 分组数 | groups 长度 |
| 已发布课时数 | status=published 的课时去重数 |
| 计划课时数 | status=planned 的课时数 |
| 理论/上机等课时数 | 已发布课时按 kind 分组 |
| 资源数 | resources 条目数，不是发布包所有文件数量 |
| 已知教学时长 | 已发布且填写 duration_minutes 的课时分钟数之和；同时返回缺失时长课时数 |

数值计算方法当前对应：1 门课程、2 个教学分组、9 个顶层章节、9 个已发布课时，其中 6 个 theory、3 个 lab。L03 同时涉及第 3、5 章，但只增加一个课时。

平台按清单建立可查询数据库关系，并保留原始 JSON、Git 提交和导入版本。门户编辑上架或授权不会回写课程仓库；课程同步不会覆盖平台授权。内容修改必须通过新提交、新发布版本生效。

## 8. 校验与版本演进

JSON Schema 验证结构和基础字段；导入器另行验证：实体 ID 唯一、slug 一致、外键引用存在、章节无环且不超过两层、至少一个 author、恰好一张封面、至少一个已发布课时、入口不重复、允许路径与真实文件、白名单、文件类型/大小和依赖完整性。

HTML 校验覆盖 href/src/srcset/poster、CSS url/@import、模块 import 与可静态识别的资源引用；动态拼接依赖必须通过浏览器检查和课程测试确认，不能宣称静态扫描可以证明所有运行行为正确。

最低浏览器验收：在 `/courses/test-course/releases/test-release/` 类似的深层前缀访问课程目录与所有已发布课时，检查关键交互、图片、字体、下载、控制台错误和桌面/移动布局；不需要真实门户账号或生产凭据。

规范 tag 建议采用 `course-contract-v1.0.0`，当前尚未创建 tag。契约不兼容修改提升 `schema_version`；平台显式支持新版本后课程再迁移。文档勘误不改变清单结构时可只更新规范 patch tag。新旧 Schema 并存期间，不重写已发布版本的历史快照。
