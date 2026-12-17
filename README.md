# 📡 FreebieRadar · 白嫖雷达——发现你能领取的免费权益，追踪每一次福利变化

<!-- badges: add after first GitHub/PyPI release, e.g.
[![CI](https://github.com/arcstanx-dot/freebie-radar/actions/workflows/daily-check.yml/badge.svg)](https://github.com/arcstanx-dot/freebie-radar/actions)
[![PyPI](https://img.shields.io/pypi/v/freebie-radar)](https://pypi.org/project/freebie-radar/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
-->
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)

**Discover free benefits. Track changes. Manage them locally.**

- **自动发现**：扫描官方福利，识别新增 / 过期 / 绑卡 / 地区要求
- **智能清单**：按个人条件匹配，生成领取步骤与官方入口
- **离线金库**：本地加密管理已领权益，追踪有效期 / 续期 / 闲置回收

已实现：40 条核验条目（2026-12-17 复核）、CLI / Agent Skill / MCP / GitHub Action 每日实时核验、本地加密金库。未实现的功能不会写在这里冒充。

**全网官方免费额度，一张清单扫完。** AI API 额度、云服务免费档、数据库、开发工具、免费域名、证书——哪些不用绑卡、需要绑定什么、哪些快截止、哪些要保活，一条命令看清，生成你自己的领取清单，已领的存进本地加密金库。

**Every official free tier worth claiming, in one checklist.** AI API credits, cloud free tiers, databases, dev tools, free domains and certificates — card and binding requirements, deadlines and keepalive rules labelled, claimed credentials kept in a local encrypted vault.

![Real terminal output](assets/terminal.png)

## 快速开始 / Quick start

```bash
pip install freebie-radar                 # 1. 安装（零依赖，Python ≥ 3.10）
freebie-radar expiring --within 30        # 2. 先看快截止的，别错过
freebie-radar plan --has email,github > my-plan.md   # 3. 按你有的绑定生成领取清单
```

| 类别 Category | 条目 | 类别 Category | 条目 |
|---|---|---|---|
| ai-api | 12 | database | 8 |
| cloud | 7 | devtools | 4 |
| ai-agent | 2 | ai-subscription | 2 |
| domain | 2 | ai-compute / server / certificate | 1 each |

共 40 条（2026-12-17 复核：35 verified / 5 conditional / 0 unverified；37 条免绑卡）。每条标注额度、绑卡、**需要绑定什么**（email/phone/实名/bank-card/github/google/student）、地区、资格、截止、保活、核验日期。

## 全形态 / Every form factor

一个核心，四种形态，随你怎么用：

| 形态 Form | 接入方式 | 适合 |
|---|---|---|
| **CLI 独立软件** | `pip install freebie-radar` → `freebie-radar list/plan/expiring/update/vault` | 自己终端里查、生成清单 |
| **Agent Skill** | 把 [skills/freebie-radar/SKILL.md](skills/freebie-radar/SKILL.md) 放进你的 agent 技能目录 | 让 AI agent 按规则全自动盘点、提醒临期/保活 |
| **MCP Server** | `freebie-radar-mcp`（stdio，零依赖），配置见下 | Claude / Codex 等 MCP 宿主直接调工具 |
| **GitHub Action 每日实时** | 仓库自带 `.github/workflows/daily-check.yml`，fork 即跑 | 每天自动核链接/截止，失败开 issue |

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
- ✅ 领取动作由你本人在官方页面完成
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
freebie-radar update --snapshot snapshot.json --write-snapshot snapshot.json  # 联网核链接+截止+diff 报告
```

## 实时更新 / Staying current

`freebie-radar update` 联网核验每条官方链接、列出已过期/30 天内到期条目，并与上一份 snapshot 对比输出新增/删除/变更 diff。仓库带 GitHub Actions 每日定时工作流（`.github/workflows/daily-check.yml`）：跑测试+update，报告存 artifact，链接失败自动开 issue。本地手动跑同样一条命令。

## 离线金库 / Offline vault

领到的 API key 等凭证存本地加密文件，密码你自设、绝不上传、绝不进仓库（`.gitignore` 已排除）：

```bash
pip install "freebie-radar[vault]"   # 可选：cryptography Fernet；不装则用标准库 PBKDF2+HMAC 方案（文件头如实标注）
freebie-radar vault add --name Deepgram --offer-id deepgram --expiry 2027-01-01 --keepalive-by 2026-12-24
freebie-radar vault list             # 盘点已领额度（密钥打码）
freebie-radar vault expiry --within 30   # 到期/保活提醒
```

密码与密钥通过终端提示或环境变量输入，不走命令行参数、不进聊天。金库只存你自己粘贴的 API key/领取记录，**不存网站登录密码、不做自动登录领取**。AI agent 可按 [skills/freebie-radar/SKILL.md](skills/freebie-radar/SKILL.md) 全自动管理清单、临期与保活提醒，领取仍由你在官方页确认。

`plan` 按你已有的账号、是否愿意绑卡，生成一份 markdown 领取清单（含官方链接、资格、保活要求），勾着领就行。

## 数据 / Data

`data/offers.json`：40 条种子福利（2026-12-07/08 调研提炼），类别：ai-api / ai-compute / ai-agent / ai-subscription / cloud / database / devtools / domain / server / certificate。状态分三档：`verified`（官方/实测有据）、`conditional`（资格门槛）、`unverified`（二手来源，领取前务必核对官方页）。数据同时打包进 wheel（`src/freebie_radar/data/offers.json`，与 `data/offers.json` 由测试保证一致），pip 安装后随处可跑。

## 贡献 / Contributing

欢迎 PR 加福利条目：必须附官方链接、标注绑卡/资格/截止/保活，额度写清核验日期。见 [CONTRIBUTING.md](CONTRIBUTING.md)。拒绝任何绕过平台规则的"薅法"条目。

## License

MIT
