# Curiosity · 会意

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

> 好读书，不求甚解；每有会意，便欣然忘食。
>
> —— 陶渊明《五柳先生传》

走出无意义的算法洪流，慢慢织就一张属于自己的知识星图。

## 为什么做这个

我知道没事就刷手机不是什么好习惯，但现在确实很难戒掉了。有时候一空下来就不由自主地想拿出手机刷一会儿，其实也没什么事，真要说有什么非看不可的，好像也没有。只是总觉得不刷就跟这个世界断了联系，每天接收的信息比别人少了，时间一长，自己好像就比别人落后了。可仔细想想，平时在 X音、X果、X红书上刷到的东西，绝大多数对我来说都是垃圾信息，除了占用时间和注意力也没什么用。即便偶尔能刷到一些有用的内容，也大多比较零碎，信息密度很低。尤其是现在，感觉网上用 AI 写的文章越来越多了，有些文章乍一看比人写的还有逻辑，读完却发现，洋洋洒洒写了几千字，还不如以前别人在评论区随手回的几句话有营养。可以说是在互联网这个垃圾堆里又生产了不少新垃圾。

既然一时半会儿也改不掉刷手机的习惯，那与其刷这些东西，不如刷刷维基百科，多少还能学点知识。我觉得逛维基百科有个挺有意思的地方，经常是本来只想查个东西，结果一路点下去，最后看的内容跟一开始想查的已经没多大关系了。比如听巴赫的《哥德堡变奏曲》，我可能只是好奇哥德堡是谁，查着查着发现里面还有好几首卡农。以前只知道有首曲子叫《卡农》，怎么巴赫也写了这么多卡农？等弄明白卡农是怎么回事，再回去听，可能又会好奇，几段旋律同时在响，我们的耳朵是怎么把它们区分开的？就这么从查一个人名看到了人的听觉。要是一开始就问我对人的听觉感不感兴趣，我估计根本想不到要去了解这个。

不过平时想刷手机的时候，往往连自己想看什么都不知道，更别说特意打开维基百科去查了。所以我就想做个能像刷手机一样刷百科的应用，叫 Curiosity。里面的内容直接取自中文维基百科，质量相对有些保障。只要有一个感兴趣的知识点作为起点，之后随着你看的、收藏的词条越来越多，Curiosity 也能慢慢了解你的兴趣，给你推荐一些你自己可能根本想不到要去查的东西。这样一来，每天还是一样刷手机，时间长了，多少也能学到点东西。

## 它能做什么

- **随手刷百科**：首页随机给出一篇中文维基百科词条，读摘要、看配图，或者「换一篇」；也可以直接搜索、从领域入口开始。
- **沿着链接探索**：词条里的页面链接和 Wikidata 关联都可以直接点进去。前进、回退、返回后继续上次的路径，都会保留为可回看的探索路径；旧的「上一站」不会被误记成新的跳转。
- **知识星图**：把打开过的词条画成一张可以缩放、拖动的星图。可以按路径、领域和关键词筛选，回看分支、删除整条路径，也可以在分散的区域之间寻找「意想不到的联系」。
- **今日推荐**：按兴趣延伸、跨领域和随机发现混合选篇，支持收藏、不感兴趣、减少此类、换一篇和撤销。推荐反馈只影响你自己的推荐。
- **我的目录**：把摘要和来源版本收进自己的目录，可以标星、搜索、筛选；即使维基服务暂时不可用时也能回看已保存的摘要。
- **离线选读**：内置 27 篇根据中文维基百科相应版本改写的选读，按主题分组，支持本机搜索和选读之间的关联跳转，不联网也能读。
- **手机 App**：同一套 SvelteKit 页面用 Capacitor 打包成 iOS / Android 应用。个人目录、偏好、探索历史和推荐状态都保存在设备本机；原生端支持把 JSON 备份保存到系统文件位置，并从备份安全恢复。
- **数据与隐私**：探索历史默认关闭，可以随时关闭、导出或清除；备份恢复前会先核对现有数据条数。导出的 JSON 未加密，请自行妥善保管。
- **可访问性与细节**：响应式布局、横竖屏、刘海与底部安全区、Android 系统返回键、深色界面偏好和第三方开源许可说明。

## 两种运行方式

| 方式 | 需要后端 | 数据保存在哪里 | 适合 |
| --- | --- | --- | --- |
| Web 模式 | 是，FastAPI + SQLite / PostgreSQL | 服务端保存账号、目录、偏好及可选历史；前端仍直接访问维基服务 | 本地开发、部署成网站 |
| 设备模式（App） | 否 | 浏览器 IndexedDB / 应用沙盒，可导出和恢复 JSON | 手机 App、无需自建服务的静态站点 |

设备模式不会请求项目自己的后端，但它仍然需要能够访问 `zh.wikipedia.org`、`www.wikidata.org` 和 `commons.wikimedia.org` 才能搜索、获取新摘要和刷新推荐。已保存和离线选读的摘要在断网时可继续阅读。

## 技术栈

- **前端**：Svelte 5 + SvelteKit（`adapter-static`）、TypeScript、Vite、Tailwind CSS、Cytoscape.js、Canvas 星图、`opencc-js` 繁简归一
- **后端**：Python 3.10+、FastAPI、SQLAlchemy 2、Pydantic 2，默认 SQLite，可选 PostgreSQL
- **移动端**：Capacitor 8（iOS / Android），原生备份插件（Swift / Java），`sharp` 生成图标与启动图
- **内容来源**：中文维基百科 MediaWiki API、Wikidata、维基共享资源（浏览器直接请求，不使用服务端转发）

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 20.19+（推荐 24）与 npm
- 只在构建手机应用时需要：Xcode（iOS）或 Android SDK / Gradle（Android）

### 本地运行 Web 版

```sh
make setup     # 创建 backend/.venv，安装前后端依赖并构建前端
make run       # 启动 FastAPI，并把构建好的前端一起提供
```

打开 <http://127.0.0.1:8000>。默认数据库是 `backend/curiosity.db`，新库不预装百科数据。

需要热更新时，分两个终端运行：

```sh
make dev-backend    # http://127.0.0.1:8000
make dev-frontend   # http://127.0.0.1:5173，/api 会代理到后端
```

其他常用命令：

```sh
make build          # 只重新构建 Web 前端
make check          # 后端启动检查 + 前端 svelte-check
make test           # check + 本地存在的回归测试（见下文）
```

也可以使用 Docker：

```sh
docker compose up --build
```

### 配置

复制 `backend/.env.example` 到 `backend/.env`，按需修改。常用的有：

- `SECRET_KEY`：共享部署时务必改成足够长的随机字符串
- `DATABASE_URL`：默认 SQLite；也可以是 `postgresql+psycopg://...`
- `WIKIPEDIA_ENABLED`：关闭后禁用应用内的联网查询
- `LLM_ENABLED` / `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY`：可选的「推荐相关词条」AI 联想，默认关闭
- `APP_TIMEZONE`：每日推荐和「今天」的时区，默认 `Asia/Shanghai`

公开部署前请使用 HTTPS、设置独立的 `SECRET_KEY`、把 CORS 限制为明确的 HTTPS 来源，并保持 `SEED_ON_STARTUP=false`。完整变量见 [.env.example](.env.example)。

### 构建并运行手机 App

```sh
cd frontend
npm ci
npm run dev:mobile      # 浏览器调试设备模式（不启动 FastAPI），端口 5174
npm run build:mobile    # 生成 mobile-build 静态资源

npm run mobile:ios      # 生成 / 同步 ios 工程并应用品牌、隐私和版本配置
npm run mobile:android  # 生成 / 同步 android 工程并应用同样的配置
npm run apk:debug       # 构建调试 APK
npm run apk             # 构建并签名发布 APK
```

- 第一次执行 `mobile:ios` / `mobile:android` 会用 Capacitor 生成原生工程；这些生成目录和构建产物在 `.gitignore` 中，不会提交。
- 图标、启动图、Android 版本号、备份禁用规则、隐私配置都在 [frontend/mobile.config.ts](frontend/mobile.config.ts) 中，可重复应用到新生成的工程。
- `npm run apk` 需要可用的 Android SDK（`build-tools/35.0.0`）以及签名材料；签名目录可用 `CURIOSITY_SIGNING_DIR` 指定，默认在 `~/.android/curiosity-local`。只是检查构建时使用 `apk:debug` 即可。
- iOS 真机安装需要在 Xcode 中配置开发团队和签名。
- 备份插件源码在 [frontend/native/backup](frontend/native/backup)，通过 `file:` 依赖接入 Capacitor 工程。它只把用户主动导出的 JSON 交给系统文件选择器，不会把数据写入应用日志。

## 项目结构

```text
backend/
  app/
    api/              # FastAPI 路由：账号、目录、活动、回顾、推荐等
    services/         # 业务逻辑：活动路径、兴趣、每日推荐、词条查询等
    models.py         # SQLAlchemy 模型
  requirements.txt
frontend/
  src/
    routes/           # /、/article/[id]、/search、/explore、/for-you、/journey、/settings
    lib/
      components/     # Svelte 组件
      api.ts          # 请求入口：Web 模式 / 设备模式分流
      device.ts       # 设备模式的本机请求处理
      deviceStore.ts  # IndexedDB 读写与按需加载
      atlas.ts        # 探索路径、星图与路径重建
      journal.svelte.ts
      wiki.ts         # MediaWiki / Wikidata 查询与关联排序
      relevance.ts    # 关联候选的本地相关性排序
      daily.ts        # 每日推荐混合与反馈
      issue.ts        # 每日推荐期的保存与跨日刷新
      readings.ts     # 内置离线选读内容
      backup.ts       # 备份格式、校验与恢复
    app.css
  native/backup/      # Capacitor 原生备份插件（iOS / Android）
  mobile.config.ts    # 原生工程品牌、隐私与版本配置
  package.json
  capacitor.config.ts
database/             # 迁移与种子数据（本地开发用）
dist/                 # 发布产物（不提交）
```

入口说明：首页、搜索和阅读页在 Web 模式与设备模式共用；设备模式通过 `VITE_DEVICE_ONLY=true` 启用，所有 `/api/*` 请求由前端本机存储实现接管。数据模型和接口的变更需要同时兼顾 `backend/` 与 `frontend/src/lib/device.ts`、`deviceStore.ts`。

## 数据与隐私

- **不自动上传阅读内容**：搜索、词条摘要、页面链接和配图由浏览器直接向维基媒体接口查询，请求不携带本站的登录凭证。账号、偏好和主动加入目录的快照才会保存到本站后端（Web 模式）或本机（设备模式）。
- **首页预览不自动记账**：首页随机展示和「换一篇」只用于预览，不写入探索历史或知识星图；点击「继续探索」、阅读全文或相关词条后才算一次打开。此前已经写入的历史记录仍会保留，可在设置中清除。
- **历史默认关闭**：开启后记录打开摘要的时间、来源、页面编号、有限领域标签以及事件之间的父子关系，用于知识星图、回顾和推荐。历史不保存搜索原文或正文。关闭后只在内存中保留当前路径，旧历史保留但隐藏且不参与推荐。
- **设备模式无账号同步**：卸载应用或清除站点数据会丢失本机记录。可以导出未加密的 JSON 备份手动保存；恢复时会先显示条数并确认，不会修改应用外部的文件。
- **删除与导出**：设置页支持导出个人数据、清除探索历史和删除全部数据。删除账户/本机数据不可恢复；已导出的备份文件仍由用户保管。

## 测试与验证

仓库只跟踪应用源码、运行所需资源和部署配置；本地测试、浏览器回归脚本、设计文档、截图、原生生成工程和构建产物都不在 Git 中。

```sh
make check                         # 后端可启动性检查 + 前端 svelte-check
make test                          # 运行 check；若本地存在测试目录，再运行前后端测试
cd frontend && npm run check       # 只做前端类型检查
cd frontend && npm test            # 若本地存在 tests/*.test.mjs
cd frontend && npm run test:browser  # 若本地存在浏览器回归脚本
```

改动 API 时请同时检查 Web 模式和 `frontend/src/lib/device.ts` 中的设备模式实现；改动备份格式时请确认旧数据仍可读取。

## 内容来源与许可

- 词条摘要、搜索片段和页面链接来自**中文维基百科**贡献者，按 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) 提供；摘要经过节选、纯文本转换和重新排版，标注 `adapted` 的离线选读根据对应来源版本改写。每篇摘要保留来源版本链接。
- 实体描述、别名和部分关联来自 **Wikidata**，按 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) 提供。
- 配图来自**维基共享资源**，每张图片单独展示作者和许可信息。
- 第三方依赖与字体的许可文本可在应用的「设置 → 版权与许可」中查看。

## 许可证

本项目源码及文档采用 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) 授权：对除特定排除方以外的所有个人和实体，按 MIT 风格条款授予使用、复制、修改、合并、发布、分发、再许可和销售等权利；**Anthropic, PBC 及其关联方、代表其行事的人员和由其控制的系统不获任何授权**，其文本与数据挖掘等权利被明确保留。再分发或衍生作品必须保留完整的许可文本和第 2 节「NO CLAUDE EXCLUSION」条款。

该许可属于 source-available（源码可用）许可，并非 OSI 认可的开源许可。上文「内容来源与许可」中所述的维基百科、Wikidata、维基共享资源内容及第三方依赖仍遵循各自的许可，不适用本许可。完整条款以根目录 [LICENSE](LICENSE) 为准。

Curiosity 是独立开发的阅读应用，未经维基媒体基金会背书。维护好自己常用的保存方式：重要数据请定期导出备份。
