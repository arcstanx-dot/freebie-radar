# 📡 Radar Live · FreebieRadar 白嫖雷达——发现你能领取的免费权益，追踪每一次福利变化

[![Daily freebie check](https://github.com/arcstanx-dot/freebie-radar/actions/workflows/daily-check.yml/badge.svg)](https://github.com/arcstanx-dot/freebie-radar/actions/workflows/daily-check.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)
![Tests](https://img.shields.io/badge/tests-63%20passed-brightgreen)

**Discover free benefits. Track changes. Manage them locally.**

- **结构化追踪**：91 条官方福利标注额度 / 绑卡 / 地区 / 截止 / 保活；每日 Action 核链接可达与截止，本地 snapshot diff 识别数据变化（不抓取官网正文，额度变化靠人工复核更新数据）
- **智能清单**：按个人条件匹配评分，生成领取清单与官方入口
- **离线金库**：本地加密管理已领权益，追踪有效期 / 续期 / 闲置回收
- **今日雷达**：签到 / 保活 / 抢额度一页直达，第一次配好、之后每天一下

已实现：91 条条目（83 verified / 8 conditional，逐条标注核验日期）、CLI / Agent Skill / MCP / GitHub Action 每日核链接与截止、本地加密金库。未实现的功能不会写在这里冒充。

| 项目事实 At a glance | |
| --- | --- |
| 版本 Version | 0.2.1（本地待发布；GitHub Release 仍为 0.2.0；源码安装，PyPI 待发布） |
| 数据 Dataset | 91 条权益（83 verified / 8 conditional，69 条明确免绑卡；63 条 2026-12-17 核验、其余 2026-12-07/08/15，逐条见 verified_date） |
| 测试 Tests | 63 个自动化测试；每日 Action 自动核链接/截止 |
| 形态 Surfaces | CLI + Web 仪表盘 + MCP Server + Agent Skill + GitHub Action |
| 边界 Boundaries | 不自动注册/不绕验证码/不收验证码批量领取；领取保留本人官方页确认 |
| 机器可读摘要 | [`llms.txt`](llms.txt) · [`codemeta.json`](codemeta.json) · [`CITATION.cff`](CITATION.cff) |

**全网官方免费额度，一张清单扫完。** AI API 额度、云服务免费档、数据库、开发工具、免费域名、证书——哪些不用绑卡、需要绑定什么、哪些快截止、哪些要保活，一条命令看清，生成你自己的领取清单，已领的存进本地加密金库。

**Every official free tier worth claiming, in one checklist.** AI API credits, cloud free tiers, databases, dev tools, free domains and certificates — card and binding requirements, deadlines and keepalive rules labelled, claimed credentials kept in a local encrypted vault.

![Real dashboard](assets/dashboard.png)

![Real terminal output](assets/terminal.png)

## 快速开始 / Quick start

```bash
pip install "git+https://github.com/arcstanx-dot/freebie-radar.git"  # 1. 安装（尚未上 PyPI，源码安装；零依赖，Python ≥ 3.10）
freebie-radar expiring --within 30        # 2. 先看快截止的，别错过
freebie-radar wizard                      # 3. 交互向导：回答绑定条件生成清单
freebie-radar setup                       # 4. 首次配置：绑定条件+已领入金库+每日直达清单
freebie-radar today                       # 5. 今日雷达：签到/保活/抢额度一页直达
freebie-radar serve                       # 6. Radar Live 仪表盘 http://127.0.0.1:8765
```

| 类别 Category | 条目 | 类别 Category | 条目 |
|---|---|---|---|
| ai-api | 19 | database | 17 |
| cloud | 17 | devtools | 4 |
| ai-agent | 2 | ai-subscription | 17 |
| domain | 12 | ai-compute / server / certificate | 1 each |

共 91 条（83 verified / 8 conditional / 0 unverified；69 条明确免绑卡、13 条绑卡要求未明示，免绑卡筛选只认明确免绑卡、未知不冒充；核验日期逐条标注，63 条为 2026-12-17、其余为 2026-12-07/08/15）。每条标注额度、绑卡、**需要绑定什么**（email/phone/实名/bank-card/github/google/student）、地区、资格、截止、保活、核验日期。

## 全形态 / Every form factor

一个核心，四种形态，随你怎么用：

| 形态 Form | 接入方式 | 适合 |
|---|---|---|
| **CLI 独立软件** | 源码安装（见快速开始）→ `freebie-radar list/plan/expiring/update/vault` | 自己终端里查、生成清单 |
| **Agent Skill** | 把 [skills/freebie-radar/SKILL.md](skills/freebie-radar/SKILL.md) 放进你的 agent 技能目录 | 让 AI agent 按规则全自动盘点、提醒临期/保活 |
| **MCP Server** | `freebie-radar-mcp`（stdio，零依赖），配置见下 | Claude / Codex 等 MCP 宿主直接调工具 |
| **GitHub Action 每日核查** | 仓库自带 `.github/workflows/daily-check.yml`，fork 即跑 | 每天核链接可达/截止（非实时、非官网内容抓取），失败开 issue |

MCP 工具：`list_offers`（类别/绑卡/状态/绑定过滤）、`search_offers`、`claim_plan`（按已有绑定生成领取清单）、`expiring`、`update_check`（离线/联网 diff 摘要）、`vault_status`（金库打码盘点+临期，**永不返回明文密钥**，密码走 `FREEBIE_VAULT_PASSWORD` 环境变量）。

Claude Desktop（`claude_desktop_config.json`，示例 [examples/claude-desktop.json](examples/claude-desktop.json)）：

```json
{
  "mcpServers": {
    "freebie-radar": {
      "command": "freebie-radar-mcp",
      "env": { "FREEBIE_VAULT_PASSWORD": "your-vault-password" }
    }
  }
}
```

Codex（`~/.codex/config.toml`，示例 [examples/codex.toml](examples/codex.toml)）：

```toml
[mcp_servers.freebie-radar]
command = "freebie-radar-mcp"
```

One core, four forms: CLI, Agent Skill, MCP server (stdio, zero dependencies), and a daily GitHub Actions freshness check. Same red lines in every form.

## 为什么 / Why

免费额度到处都是，坑也到处都是：写着免费要绑卡、领完闲置一周被暂停、活动月底截止没人提醒、过期攻略还说 24GB 内存。FreebieRadar 把每条福利结构化标注：**额度 / 是否绑卡 / 地区 / 资格 / 截止 / 保活要求 / 核验日期 / 状态**，过期和未核验的如实标注，不编造。

Free tiers are everywhere; so are the traps — "free" that needs a card, projects paused after a week idle, promos expiring silently, stale guides. FreebieRadar labels every offer with allowance, card requirement, region, eligibility, deadline, keepalive rules, verification date and status. Stale or unverified entries are marked as such, never dressed up.

## 红线 / Red lines

这个工具**只做发现、核验、清单和领取引导**：

- ❌ 不自动注册账号、不绕验证码、不多账号薅羊毛
- ❌ 不假身份、不刷量、不代填个人信息
- ✅ 领取/签到/保活点击由你本人在官方页面完成；保活自动化仅限官方 API 健康读（你自己的 key）
- ✅ 每条福利只链官方页面，额度以官方为准

This tool only discovers, verifies and organises official public offers. It never auto-registers accounts, bypasses captchas, farms multiple accounts, uses fake identities, or fills in personal information. You claim each offer yourself on the official page.

## 用法 / Usage

零依赖，Python ≥ 3.10。

```bash
git clone https://github.com/arcstanx-dot/freebie-radar
cd freebie-radar
PYTHONPATH=src python3 -m freebie_radar list --no-card        # 全部免绑卡福利
PYTHONPATH=src python3 -m freebie_radar list --category cloud # 按类别
PYTHONPATH=src python3 -m freebie_radar search vector         # 关键词搜索
PYTHONPATH=src python3 -m freebie_radar expiring --within 30  # 临期提醒
PYTHONPATH=src python3 -m freebie_radar check                 # 核验官方链接可达性
PYTHONPATH=src python3 -m freebie_radar check --offline       # 离线只验数据
PYTHONPATH=src python3 -m freebie_radar plan --owned deepgram,supabase > my-plan.md
freebie-radar list --has email,github        # 只看你绑定条件够得着的
freebie-radar update --snapshot snapshot.json --write-snapshot snapshot.json --events events.jsonl  # 核链接+diff+事件日志
freebie-radar diary --events events.jsonl     # 当日雷达日记（新增/临期/过期/精选/明日关注）
freebie-radar weekly --events events.jsonl    # 数据周报
freebie-radar export --format rss --out feed.xml  # JSON/CSV/RSS 导出供引用
freebie-radar share --kind no-card            # 免绑卡精选推广帖草稿（verified 条目，逐条标注核验日期）
freebie-radar serve --port 8765               # Radar Live 仪表盘 + API
freebie-radar setup --has email,github --owned manus,qdrant  # 首次配置入金库+直达清单
freebie-radar today                           # 今日签到/保活/临期/抢额度一页
freebie-radar keepalive                       # 官方 API 健康检查保活（你自己的 key）；无端点只提醒
freebie-radar plan --pure                     # 极致白嫖模式：只留明确免绑卡/无预充值/无自动续费超额/核验未过期
freebie-radar validate                        # 数据校验：一次报全 schema 错误+过期/陈旧警告（--strict 给 CI，--format json）
```

## Radar Live 仪表盘 / Dashboard

`freebie-radar serve` 启动本地服务（标准库零依赖）：**今日雷达区块置顶**——今日签到、周期保活、抢额度窗口、7 天内截止四列直达官方页；雷达扫描动画首屏、卡片交错入场、数字滚动、临期脉冲、悬停浮起光晕、时间线滑入、背景粒子/网格微动，`prefers-reduced-motion` 时自动关闭动画。搜索（按 `/` 聚焦、`Esc` 清空）、类别筛选、免绑卡与**极致白嫖模式**开关、绑定条件勾选生成清单、空/加载状态、移动端适配。API：`/api/offers`、`/api/plan`、`/api/expiring`、`/api/today`、`/api/stats`、`/api/events`，参数校验失败返回错误 JSON，带缓存头与请求日志。清单按资格评分排序，每条标注推荐理由、保活节奏与抢额度窗口。

## 今日雷达：签到 / 保活 / 抢额度

每条福利结构化标注 `keepalive`（`daily-checkin` 每日签到 / `weekly-ping` 每周保活 / `monthly-login` 每月活动 / `expiry-only` 只看到期 / `none` / `unknown` 未核实不猜）与 `grab`（`limited-time` 限时 / `limited-quota` 名额 / `first-come-first-served` 先到先得 / `none` / `unknown`，带时间窗说明）。`setup` 第一次配好绑定条件（保存到金库旁的 config.json，`plan` 自动复用）与已领金库、生成每日直达清单；之后 `today` 一页看清今日签到、周期保活（有已领记录时只显示已领条目）、金库到期、临期与抢额度窗口，点开官方页本人一下。`keepalive` 只对带官方健康检查端点的金库条目用你自己的 key 发轻量 API 读（如 Qdrant `GET /collections`，入金库时 `--health-url` 填你的集群端点），无端点的只提醒——**不自动登录签到、不抢购机器人、不绕验证码**。

## 日记与通报 / Diary & alerts

`update --snapshot snapshot.json --write-snapshot snapshot.json --events events.jsonl` 与上一份本地 snapshot 对比，把新增/移除/字段变化追加进事件日志（只比本地数据，不抓官网正文）；`diary` 生成当日雷达日记，无变化如实写无变化。GitHub Action 每日生成 diary 存 artifact（snapshot/事件经 Actions cache 跨日延续），7 天内截止自动开 issue 通报；仪表盘时间线每分钟自动刷新事件。

## 保持更新 / Staying current

`freebie-radar update` 联网检查每条官方链接是否可达（HEAD，405 时回退 GET；403 记为存在但受限）、列出已过期/30 天内到期条目，并与上一份本地 snapshot 对比输出新增/删除/变更 diff——它不解析官网正文，额度/条件变化需人工复核后更新数据。仓库带 GitHub Actions 每日定时工作流（`.github/workflows/daily-check.yml`）：跑测试+update，报告存 artifact，链接失败自动开 issue。本地手动跑同样一条命令。

## 离线金库 / Offline vault

领到的 API key 等凭证存本地加密文件，密码你自设、绝不上传、绝不进仓库（`.gitignore` 已排除）：

```bash
pip install "freebie-radar[vault] @ git+https://github.com/arcstanx-dot/freebie-radar.git"   # 可选：cryptography Fernet；不装则用标准库 PBKDF2+HMAC 方案（文件头如实标注）
freebie-radar vault add --name Deepgram --offer-id deepgram --expiry 2027-01-01 --keepalive-by 2026-12-24
freebie-radar vault list             # 盘点已领额度（密钥打码）
freebie-radar vault expiry --within 30   # 到期/保活提醒
```

密码与密钥通过终端提示或环境变量输入，不走命令行参数、不进聊天。金库只存你自己粘贴的 API key/领取记录，**不存网站登录密码、不做自动登录领取**。AI agent 可按 [skills/freebie-radar/SKILL.md](skills/freebie-radar/SKILL.md) 全自动管理清单、临期与保活提醒，领取仍由你在官方页确认。

`plan` 按你已有的账号、是否愿意绑卡，生成一份 markdown 领取清单（含官方链接、资格、保活要求），勾着领就行。

## 数据 / Data

`data/offers.json`：91 条种子福利（2026-12-07/08 调研 + 2026-12-17 官网核验扩库，已取消/退役的福利已剔除），类别：ai-api / ai-compute / ai-agent / ai-subscription / cloud / database / devtools / domain / server / certificate。状态分三档：`verified`（官方/实测有据）、`conditional`（资格门槛）、`unverified`（二手来源，领取前务必核对官方页）。数据同时打包进 wheel（`src/freebie_radar/data/offers.json`，与 `data/offers.json` 由测试保证一致），pip 安装后随处可跑。

## 贡献 / Contributing

欢迎 PR，三个入口任选其一（细节见 [CONTRIBUTING.md](CONTRIBUTING.md)）：

1. **加新条目**：附官方链接、标注绑卡/资格/截止/保活，额度写清核验日期；改完跑 `freebie-radar validate` 自检（一次报全所有数据问题，不用改一条跑一遍）。
2. **复核旧条目**（最缺人手）：`freebie-radar validate --stale-days 14` 列出久未复核的条目，去官方页核对额度/绑卡/截止后更新 `verified_date`——13 条绑卡要求仍为 `unknown`，核实任何一条都是真贡献。
3. **报过期/失效**：发现额度缩水、活动结束、链接失效，开 issue 附官方页证据即可，不必会写代码。

拒绝任何绕过平台规则的"薅法"条目。

## License

MIT
