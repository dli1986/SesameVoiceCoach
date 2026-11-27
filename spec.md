这是一份为你量身定制的、可直接交给 OpenAI/Claude Code / GitHub Copilot Agent 作为上下文和实现蓝图的全套技术实现与设计方案（Spec & Architecture Design Document）。

> **v2 修订说明（2026-11-18）**：v1 是手机端与 Gemini 对话迭代出的草稿，几处关键假设与本 workspace 的真实现状不符，已核实后改写（详见第零章）。v2 已用手机截图核实 Sesame App 的 "Add custom app" 确实是 **"Connect to any remote MCP server"**，且日本 VM 已就绪（纯净、只跑 Xray + WireGuard）。据此**砍掉了 Vercel 网关这一层**，架构大幅简化。

🚀 方案名称：基于 Sesame App + 远程 MCP 的个人英语听力口语智能闭环系统

## 跨项目全景图（2026-11-27，随进度更新——颜色=真实状态，不是计划）

```mermaid
flowchart TB
    subgraph DOMAIN["域名"]
        DOM["duoli.dev<br/>已购买，Cloudflare Registrar"]
    end

    subgraph LAPTOP["笔记本本机 —— 现状"]
        PKG["PKG-Wiki vault<br/>C:/ObsidianNote/PKG-Wiki<br/>raw/ + wiki/"]
        NOTES["data/notes<br/>（纯 Markdown 文件夹）"]
        NOTION["data/notion<br/>（Notion 导出）"]
        OBS_API["Obsidian Local REST API<br/>127.0.0.1:27123"]
        YTD["youtube-digest 插件<br/>+ copilot_proxy.py<br/>Engineering English 笔记"]
        PCA_LOCAL["PCA（本机运行中）<br/>ingest 以上三个源<br/>LLM: 本地 Ollama qwen3:8b<br/>watch_on_startup = 实时监听"]
        EXPORT["export_obsidian_notes.py<br/>已验证：10/10 条真实素材已导出"]

        YTD --> OBS_API
        OBS_API --> EXPORT
        PKG --> PCA_LOCAL
        NOTES --> PCA_LOCAL
        NOTION --> PCA_LOCAL
    end

    subgraph GITHUB["GitHub（笔记本与 VM 的同步桥）"]
        REPO1["sesame-voice-coach-data<br/>10 条真实素材，自动同步中"]
        REPO2["PKG-Wiki 镜像仓库<br/>PCA 上线才需要，未建"]
        CODE["SesameVoiceCoach 代码仓库<br/>dli1986/SesameVoiceCoach，公开"]
    end

    EXPORT -->|git push| REPO1

    subgraph VM["日本 VM —— 部署中"]
        CADDY["Caddy 自动 HTTPS"]
        MCP["SesameVoiceCoach MCP server<br/>已部署运行中（5 个工具）"]
        PCA_VM["PCA（VM 实例）<br/>规划中，尚未开始"]
        APIKEY["付费 LLM API Key<br/>OpenAI / Anthropic"]

        REPO1 -->|git pull 定时（15 分钟一次）| MCP
        MCP -->|git push 回写状态| REPO1
        CODE -->|git pull| MCP
        REPO2 -.->|git pull 未来| PCA_VM
        PCA_VM -->|推理调用| APIKEY
        CADDY --> MCP
        CADDY --> PCA_VM
    end

    subgraph SITE["个人网站 —— 完全不受影响"]
        VERCEL["duo-li on Vercel"]
        GH["GitHub push 触发部署"]
        R2["Cloudflare R2 媒体存储"]
        GH --> VERCEL
        R2 --> VERCEL
    end

    DOM -->|duoli.dev / www| VERCEL
    DOM -->|mcp.duoli.dev| CADDY

    subgraph SESAME["Sesame App（手机端）—— 已连接"]
        PHONE["Maya · Apps<br/>voice coach 已添加"]
        SKILL["Skill: English Coach<br/>驱动 5 个工具的调用时机"]
        SCHEDULE["Schedule: 定时触发<br/>工作日 8:00 AM，跑 English Coach"]
        SCHEDULE --> SKILL
        SKILL --> PHONE
    end

    PHONE -->|HTTPS 加密钥路径| CADDY

    classDef done fill:#1f8a4c,color:#fff,stroke:#145c33;
    classDef inprogress fill:#c9960c,color:#111,stroke:#8a6600;
    classDef planned fill:#555555,color:#eeeeee,stroke:#333333,stroke-dasharray: 4 3;

    class REPO1 done
    class CODE done
    class EXPORT done
    class DOM done
    class MCP done
    class PHONE done
    class SKILL done
    class SCHEDULE done
    class PCA_VM planned
    class REPO2 planned
```

- 绿色 = 已完成，黄色 = 进行中，灰色虚线 = 规划中但尚未开始——改状态时记得同步改这里的 `class` 分类，不要让图和现实脱节。
- 域名买定、VM 部署进展、PCA 上线决策，这三件事任何一个有新进展，都回来更新这张图，保持它是"当前唯一的跨项目全景真相"。

## 零、v1 → v2 核实结论（先读这一章，决定了后面所有设计）

| 项目 | v1 假设 | 核实后的真实情况 |
|---|---|---|
| Sesame App 自定义工具 | 猜测存在 | ✅ 已截图确认两次：`Maya → Apps → Add custom app` = "**Connect to any remote MCP server**"。表单**只有 `Name` 和 `Remote MCP server URL` 两个字段，没有任何手动填 API Key/Token 的入口**，并附带免责声明（第三方 MCP 服务器未经 Sesame 审核）。 |
| Vercel 网关 | 需要 Vercel 做 HTTPS + OAuth | ❌ 不需要 Vercel。鉴权要不要上 OAuth 是**服务端自己的选择**，不是表单逼的——表单没有 token 字段只说明这个客户端没法帮你填凭证，但服务端完全可以选择**不要求任何鉴权**，直接靠 URL 里的随机密钥段做访问控制（见本章最后一行"鉴权标准"）。为单用户个人项目专门实现一整套 MCP 官方 OAuth 2.1 发现流程（Dynamic Client Registration + PKCE + Authorization Server）是明显的过度工程，且没有实测证据证明 Sesame 真的会在收到 401 后自动完成这套流程——先不做，真遇到连接失败再按需升级。 |
| 日本 VM 现状 | 假设已就绪可直接部署 | ✅ 已在跑，SSH/root 可用；但**目前只有 Xray + WireGuard 两个 VPN 服务**，是裸机状态，新服务要单独隔离（见第七章），不能和 VPN 服务混用同一防火墙策略。 |
| Obsidian / YouTubeDigest → VM 的数据通道 | 假设"已同步" | ❌ **完全不存在**。`youtube-digest` 插件的笔记是通过 Obsidian **Local REST API**（`127.0.0.1:27123`，纯 loopback）写入本机 Obsidian vault 的，vault 本身从未同步到任何 Git 仓库。日本 VM 没有任何现成路径读到这些数据，需要新建单向同步桥（见第五章）。 |
| 本机能否直接给 VM 建隧道 | 未提及 | ❌ 之前已经验证过这条路走不通：这台笔记本是公司电脑，Tailscale / Cloudflare Tunnel 官网被公司网络策略墙掉，且没有权限装未授权软件。这正是为什么需要一台独立公网 VM、且只能"本机主动 push、VM 主动 pull"（单向异步），而不能反向连接。 |
| 口语错题复习逻辑 | 隐含要新建一套 | ⚠️ `PersonalCognitiveAgent (PCA)` 已经有一套跑得很成熟的 SM-2 间隔复习引擎，但它也是本机 `localhost:8000`，VM 同样连不到。短期先在 VM 上建一套独立、轻量的复习表，但数据结构尽量贴近 PCA 的字段，方便以后 PCA 上线后合并（用户目前对是否合并还没有定论）。 |
| 命名 | 未提及 | ℹ️ workspace 里 `SpeakerForge/sesame/` 的 "Sesame" 指的是 Sesame AI 开源的 CSM-1B 语音模型（声音克隆用），和这里的 "Sesame App（Maya）" 是同一家公司但完全不同的东西，写文档/跟 agent 对话时注意别搞混。 |
| 素材的数据结构 | 打算自己设计字段 | ✅ `youtube-digest` 的 "Engineering English" 模式（`prompts/engineering-english.md`）已经产出了结构化的 `terms[]` / `expressions[]`（含 `provenance`、质量分级 A/B/C、`natural_alternatives`、`timestamp_seconds`），直接复用这个 schema，不用重新发明。 |
| 历史尝试 | 未提及 | ℹ️ 已确认不重要：用户说明 Sesame 的 **Skill** 功能就是单纯的 prompt 注入（后台根据你给的一段文字生成一个会在对话中被注入的系统提示，仅此而已，没有数据/工具绑定），和这次要做的 MCP 工具集成是完全不同量级的东西，之前那次 "English Coach skill" 的创建/删除不需要再深挖。 |

另外说明一个 Sesame 自带但不在本次范围内的功能：`Apps` 列表里已经有一个官方 **"Sesame Link"**（"Talk to your coding agents. Claude Code and Codex, on your own machine"）——说明 Sesame 官方已经解决了"连接到你自己机器上跑的 agent"这个问题（很可能是靠一个安装在本机、主动出站连接 Sesame 云端的轻量代理）。这对本项目是一个有意思的低成本验证思路：**在正式搭 VM pipeline 之前，可以先用 Sesame Link 直接让 Maya 指挥本机的 Claude Code 去读 Obsidian/PCA 笔记，低成本验证"语音练习闭环"这个 UX 是否真的好用**，验证完再决定值不值得投入 VM + 同步桥这套更重的基础设施。但 Sesane Link 明确只面向"coding agents"，且依赖笔记本在线，不适合作为长期稳定方案。

一、 项目背景与核心需求（Requirements & Objective）
目标：打造一个零成本、全自动、深度融合个人真实数字资产（GitHub、R2、Obsidian、YouTubeDigest）的英语听力与口语陪练闭环。
痛点解决：
摆脱死板的题库，利用真实的输入（如个人技术栈视频总结、Native 英语博主语料）作为口语 Topic。
实现"聊完自动沉淀错题/复习笔记"，并通过 GitHub 自动同步到本地 Obsidian 知识库。
完美避开公司网络对内网穿透/隧道的限制，利用现有资源（有 Public IP 的日本 VM）直接终结 HTTPS，供 Sesame 的 "remote MCP server" 接入点使用。

二、 整体技术架构（Architecture & Topology, v2 简化版）
```
[手机端 Sesame App (Maya) → Apps → Add custom app → 填 Name + Server URL]
        │ HTTPS 直连（服务端不要求鉴权，URL 里的随机密钥段是唯一的访问控制，见第零章）
        ▼
[日本节点 VM，Public IP]
    ├─ Caddy（反向代理，自动签发/续期 Let's Encrypt 证书，监听 443）
    ├─ FastMCP Server（独立 systemd service + 独立低权限用户，只监听 127.0.0.1，由 Caddy 转发进来）
    ├─ 防火墙（ufw/nftables）：只开 443（新服务）+ 原有 Xray/WireGuard 端口，FastMCP 自身端口不对外暴露
    └─ 本地数据：
         ├─ practice_topics/（从 GitHub 仓库 git pull 下来的只读镜像，定时 systemd timer 拉取）
         └─ speaking_review.db（VM 本地维护的独立轻量 SM-2 复习表，Tool 2/3/4 读写）
        ▲ 出站 git push（笔记本侧，定时或手动触发）
        │
[GitHub 私有仓库：sesame-voice-coach-data]（新建，和 Duo-digital-garden 公开站点仓库分开，避免把鉴权/转发逻辑和公开内容站混在一起）
        ▲
        │ 出站 git push
[笔记本本机：新建一个小导出脚本]
    - 调用 Obsidian Local REST API（127.0.0.1:27123）读取 "Engineering English" vault 文件夹
    - 按 engineering-english.md 已有的 terms/expressions schema 整理
    - commit + push 到 sesame-voice-coach-data 仓库
```

三、 技术指标与配置清单（Technical Specs & Config，v2）
基础设施与资源
- 接入层：日本 VM 直接用 Caddy 终结 TLS，不再经过 Vercel。
- 计算后端：日本 VM（已就绪，Python 3.10+ 待确认是否已装，需要新装 FastMCP + Caddy），新服务与现有 Xray/WireGuard 隔离部署（独立 systemd unit、独立用户、最小防火墙开放面）。
- 存储与同步：新建 **私有** GitHub 仓库 `sesame-voice-coach-data`，专门存放练习素材镜像与口语反馈 Markdown；不复用 `Duo-digital-garden` 仓库。
标准协议指标
- MCP 协议版本：JSON-RPC 2.0 over Streamable HTTP（用 Python `fastmcp`/`mcp` SDK 自带的 `mcp.run(transport="http", ...)` 即可，对 Sesame 客户端透明，已在本机用 `fastmcp==3.2.4` + `mcp==1.27.0` 验证可用）。
- 鉴权标准：**v1 不做 OAuth，服务端不要求任何鉴权**——唯一的访问控制是 `MCP_PATH` 里的随机密钥段（例如 `/mcp/<64位随机字符串>`），已在代码里落实（`server/config.py` 的 `MCP_PATH`）。只有在真实部署后发现 Sesame 的客户端会主动对未鉴权连接发起 OAuth 探测、或者密钥段泄露风险评估后觉得不够用，才按需引入 `fastmcp.server.auth` 里现成的 `StaticTokenVerifier`/`OAuthProvider` 抽象（已确认这两个类在已装的 `fastmcp==3.2.4` 里存在，无需手写 OAuth 样板代码）。

四、 数据同步桥（新增章节 —— v1 完全遗漏了这一块，必须先建好这条链路，Tool 1/3/4 才有真实数据可读）
1. 笔记本侧导出脚本（新建，建议放在 `youtube-digest/scripts/` 或独立小仓库）：
   - 定时（或手动）调用 Obsidian Local REST API 列出 "Engineering English" 文件夹下的笔记；
   - 复用 `prompts/engineering-english.md` 已有的 JSON 字段（`terms[]` / `expressions[]`，含 `provenance`/质量分级/`timestamp_seconds`），而不是发明新格式；
   - 写入 `sesame-voice-coach-data` 仓库下的 `topics/*.json`，`git add && commit && push`。
2. VM 侧定时拉取：systemd timer（例如每 10-30 分钟一次）执行 `git pull`，刷新 `practice_topics/` 只读镜像。
3. 反向方向（Tool 4 标记已讨论/已掌握）：VM 修改 `topics/*.json` 里的状态字段并 `git push` 回 `sesame-voice-coach-data`；笔记本侧暂不需要自动拉回写入 Obsidian（避免双向同步冲突），后续如果需要在 Obsidian 里也看到"已讨论"标记，再单独设计笔记本侧的拉取+写回逻辑。
4. **开着的时间窗口限制**：这条链路只在笔记本开机联网时生效（导出侧依赖本机 Obsidian 进程），VM 读到的始终是"上次笔记本在线时"的快照，这是方案的固有延迟，需要你接受这一点或者后续另找常驻硬件承担导出职责。

五、 核心 Tool 接口定义（MCP Tool Specifications，v2 —— 对齐 `youtube-digest` 已有 schema，并参考 `TODOlistAndIntegratingWithPCA.md` 里 Input/Document/Knowledge/Expression Layer 的分层思路做了泛化，方便以后接入除 YouTubeDigest 以外的素材源）：

Tool 1: `get_practice_topic`
- 功能：从 `practice_topics/` 镜像里挑一个未讨论过的素材（优先级：英语练习相关的最新/最久未练习的）。
- 输入参数：`category`（可选：`tech-ai` / `native-english`，对应 YouTubeDigest 现有分类，未来可扩展其他 `source_type`）
- 返回数据：`title`, `summary_overview`, `key_quotes`（即 engineering-english.md 的 `expressions[]`/`terms[]` 精选），`topic_id`（替代 v1 的 `file_path`，不直接暴露文件系统路径）

Tool 2: `save_speaking_feedback`
- 功能：通话结束（Wrap up）时调用，把练习中的卡壳点、地道替换、语境写入结构化记录。
- 输入参数：`topic_id`（string，可选，关联 Tool 1 的素材）、`raw_expression`（用户原话）、`native_alternative`（地道表达）、`explanation`（中英文解释）
- 行为：追加写入 `speaking_review.db`（而不是直接散落成一堆按天命名的 Markdown——用一个轻量 SQLite 表存结构化字段，方便 Tool 3 做复习调度；同时仍然 `git commit && push` 一份可读的 Markdown 快照到 `sesame-voice-coach-data`，兼顾"可读归档"和"可查询数据"两个诉求）。

Tool 3: `get_due_expressions`
- 功能：基于 SM-2 风格的简化公式（字段设计参考 PCA 的 `review_interval_days` / `confidence_score` / `review_count`，但独立实现，不依赖 PCA 本机 API）拉取今天到期的复习卡片。
- 输入参数：无
- 返回数据：`due_list`（历史卡片列表，引导 Maya 在对话里自然地考查）

Tool 4: `mark_topic_mastered`
- 功能：标记某个素材为"已讨论"，避免 Tool 1 重复抽取；写回 `topics/*.json` 的状态字段并 push。
- 输入参数：`topic_id`（string，对应 Tool 1 返回的 id）

扩展性说明：以上 4 个工具的 handler 内部建议抽象成 `PracticeTopicSource` / `ReviewStore` 两个接口，而不是直接写死读 `practice_topics/` 目录——这样未来想接入播客、RSS、网页摘录等新素材源时，只需要新增一个 `InputSource` 实现（呼应 `TODOlistAndIntegratingWithPCA.md` 里已经想好的分层架构），不需要改 MCP 协议层。

六、 关于 PCA 复习队列整合（延续 v1 遗留问题，当前结论）
用户目前倾向："现在先独立做，长期有空再考虑把 PCA 做成在线服务、和个人网站整合"。因此 v2 的 `speaking_review.db` 设计上尽量贴近 PCA 的 `KnowledgeNode` 字段命名习惯（`confidence_score`/`review_interval_days`/`review_count`/`last_reviewed_at`），但不强行打通，避免现在就承担跨系统同步的复杂度。

七、 VM 部署安全隔离（新增章节，v1 完全没考虑）
日本 VM 当前仅跑 Xray + WireGuard 两个 VPN 服务，是一台对外安全性要求较高的机器，新增服务务必遵守：
- 新服务独立 systemd unit + 独立非特权系统用户（不要和 VPN 服务共用用户/工作目录）。
- FastMCP 进程只监听 `127.0.0.1`，仅通过 Caddy 反代对外暴露，不单独开放端口。
- 防火墙只放行 Caddy 的 443（及原有 VPN 端口），其余一律拒绝。
- `MCP_PATH` 的随机密钥段使用高熵随机值，定期轮换；Git 仓库的部署密钥（deploy key）只给 `sesame-voice-coach-data` 这一个仓库的拉取/推送权限，不要用能访问所有仓库的个人 token。
- 建议装 fail2ban 或等效工具防止对公网 443 的暴力探测影响到同机的 VPN 服务稳定性。

**以上清单已于 2026-11-26 全部落地验证**：`sesame-mcp` 专用系统账号 + 仓库级 deploy key；FastMCP 只监听 `127.0.0.1:8765`，由 Caddy（TLS-ALPN-01，证书签发成功）反代到 `mcp.duoli.dev`；ufw + Azure NSG 双层只放行 443 + 原有 VPN 端口；`caddy-mcp` fail2ban jail（基于 Caddy JSON access log 的 `client_ip`/`status` 字段，60 秒内 10 次 404 封 1 小时，已用 `fail2ban-regex` 验证正则命中真实日志）。Sesame App 手机端已成功添加该 MCP server（"voice coach"），且日志里能看到真实客户端完整走完 MCP `initialize` 握手并返回 200/202。

八、 正式开工前仍需确认的事项（Open Questions）

**已核实（2026-11-18，通过远程连接 VM 的另一个 Copilot 实例跑命令确认，非推测）：**

| 项目 | 实际情况 |
|---|---|
| OS | Ubuntu 24.04.4 LTS，hostname `vpn-vm`，kernel 6.17 azure（Azure VM） |
| 规格 | 2 vCPU / 3.8Gi 内存（可用 ~2.4Gi）/ 29G 磁盘（24G 可用） |
| Python | 系统自带 3.12.3，但 `python3-venv`/`python3-pip` **未安装**，需要新装 |
| Docker / Caddy / Nginx | **均未安装**，需要新装 Caddy（不需要 Docker，FastMCP 直接跑 systemd service 即可） |
| Git | 2.43.0，已装 |
| 系统用户 | 只有 `root` + `azureuser`（uid 1000，sudo 组，**免密 sudo**），~~没有任何专用低权限服务账号~~ **已建：`sesame-mcp`**（无登录 shell，home 在 `/opt/sesame-mcp`） |
| 现有服务 | `xray.service`（⚠️ 以 root 运行，非本次任务范围但记录在案）+ `wg-quick@wg0.service`，均正常 |
| fail2ban | ~~只配置了 `sshd` 一个 jail~~ **已加 `caddy-mcp` jail**（2026-11-26，基于 Caddy access log，验证生效） |
| ufw（已启用，默认拒绝入站） | 原有 `22/tcp`/`51820/udp`/`51727/tcp+udp` 之外，**已加 `443/tcp`**（Caddy 用），与原有三条规则无冲突 |

**仍未解决（截至 2026-11-26）：**

1. ~~Caddy 自动 HTTPS 需要一个真实域名~~ **已完成（2026-11-26）**：域名/DNS/VM 公网 IP 三件事全部落地：
   - VM 公网 IP 确认为 `20.46.124.151`，在 Azure 门户里确认 `Assignment: Static`（本来就是静态，无需额外操作）。
   - Cloudflare DNS 已加四条记录，全部 Proxy status = **DNS only**（绝不要开 Proxied，否则会止住 Caddy 自己签证书 + 与 Vercel 自带 CDN 叠加冲突）：`mcp.duoli.dev`（A 记录 → `20.46.124.151`，SesameVoiceCoach MCP server 用）、`pca.duoli.dev`（A 记录 → 同一 IP，给以后的 PCA 用）、`duoli.dev` 和 `www.duoli.dev`（CNAME → Vercel 给的 `b1bfbcae655ffd52.vercel-dns-017.com`，根域名用 Cloudflare 的 CNAME flattening）。
   - Vercel 那边 `duoli.dev`/`www.duoli.dev` 已验证通过（蓝色对勾，根域名 308 重定向到 `www`），个人网站迁移完成，与 VM 邨邧完全隔离。
   - `mcp.duoli.dev` 这个名字从现在起在本文档其他地方不再用 `<密钥段>` 类的占位符，指代这个真实域名。
2. "Engineering English" Obsidian vault 文件夹具体在哪个 vault 下（`C:\ObsidianNote\PKG-Wiki` 还是另一个独立 vault），导出脚本需要知道确切路径（目前导出脚本按这个假设的 vault 子目录结构写的，还没对着真实 vault 跑过 `--dry-run` 验证）。
3. `sesame-voice-coach-data` 这个新 GitHub 仓库什么时候建、用哪个账号（和 dli1986 其他仓库一致吗）——创建远程仓库是共享系统操作，需要你确认后我才会实际创建。
4. 新的 systemd 服务账号起什么名字（本文档后续默认用 `sesame-mcp`，可改）。
5. 真实部署到 VM 后，实测 Sesame 客户端能否正常连接无鉴权 + 密钥路径的 MCP server——如果连接失败且日志显示客户端主动发起了 OAuth 探测，再按需加 `fastmcp.server.auth` 的 `StaticTokenVerifier`/`OAuthProvider`（无需现在就实现）。

九、 给 Copilot Agent / Open Code 的执行 Prompt 模板（v2）
You are an expert full-stack developer. I want to build a remote MCP (Model Context Protocol) server backend in Python (using FastMCP), deployed directly on a Linux VM with a public IP behind Caddy (automatic HTTPS), to connect with the Sesame mobile app's "Add custom app → remote MCP server" feature.

Here is the tech stack and system architecture:
- Backend: Python FastMCP running on a Linux VM with a public IP, reverse-proxied by Caddy for automatic TLS. No separate gateway/proxy project (Vercel is NOT used in this design).
- Auth: No OAuth in v1. Sesame's "Add custom app" form only has Name + URL fields (confirmed via screenshot, no static token field) — rather than building a full MCP OAuth Authorization flow, the server requires no auth at all and relies solely on an unguessable random path segment (`MCP_PATH`) as the access control. Only add `fastmcp.server.auth`'s `StaticTokenVerifier`/`OAuthProvider` later if real-world testing shows it's actually needed.
- Data Source: Reads a read-only local git mirror (`practice_topics/`) of a private GitHub repo (`sesame-voice-coach-data`), kept in sync via a systemd timer running `git pull`. This repo is populated by a separate local export script running on the user's Windows machine that reads Obsidian notes via Obsidian's Local REST API and formats them using the existing `terms[]`/`expressions[]` schema from `youtube-digest/prompts/engineering-english.md`.
- Data Sink: Writes structured speaking-practice feedback into a local SQLite review store (SM-2-style fields) AND commits a human-readable Markdown snapshot, pushing both back to the `sesame-voice-coach-data` repo.

Please help me scaffold this project with:
1. A systemd-managed FastMCP server exposing 4 tools: `get_practice_topic`, `save_speaking_feedback`, `get_due_expressions`, `mark_topic_mastered`, behind an abstracted `PracticeTopicSource`/`ReviewStore` interface so new input sources can be added later without touching the MCP layer.
2. A Caddyfile for automatic HTTPS reverse-proxying to the FastMCP server's loopback port, isolated from the VM's existing Xray/WireGuard services (separate user, firewall rules limited to 443 + existing VPN ports).
3. A systemd timer unit for periodic `git pull` of `sesame-voice-coach-data`.
4. The local Windows-side export script (reads Obsidian Local REST API, writes/pushes to the git repo).
5. Clear setup instructions for the "Add custom app" form in Sesame (just Name + Remote MCP server URL — no manual token field): generate a long random secret, embed it as a path segment in the URL, and paste that full URL into Sesame's "Remote MCP server URL" field. No consent/authorize step needed since there's no OAuth layer in v1.