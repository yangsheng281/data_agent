# NovaSQL — 智能数据对话平台

<p align="center">
  <img src="web/public/favicon.svg" width="100" alt="NovaSQL Logo">
</p>

<p align="center">
  <strong>用自然语言与你的数据仓库对话</strong><br>
  基于 LangGraph 状态机驱动的 Text2SQL 全栈平台，内置多级 RAG、自动纠错与权限治理
</p>

<p align="center">
  <a href="https://www.python.org/downloads/release/python-3120/"><img src="https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></a>
  <a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-0.136+-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"></a>
  <a href="https://langchain-ai.github.io/langgraph/"><img src="https://img.shields.io/badge/LangGraph-1.2+-EB9316?style=flat-square" alt="LangGraph"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-22c55e?style=flat-square" alt="License"></a>
</p>

---

## 目录

- [项目简介](#-项目简介)
- [核心特性](#-核心特性)
- [技术架构](#-技术架构)
- [LangGraph 工作流](#-langgraph-工作流)
- [快速开始](#-快速开始)
- [配置说明](#-配置说明)
- [功能详解](#-功能详解)
- [API 文档](#-api-文档)
- [目录结构](#-目录结构)
- [许可证](#-许可证)

---

## 📖 项目简介

**NovaSQL** 是一款面向数据分析师和业务人员的 **Text2SQL 智能对话平台**。用户只需输入自然语言，系统即可自动完成意图识别、知识检索、SQL 生成、语法校验与执行，最终以自然语言摘要返回结果。

传统 Text2SQL 工具通常是单轮的提示词调用，在面对复杂业务逻辑、多表关联、枚举值匹配等场景时容易产生幻觉。NovaSQL 的核心差异在于引入了 **LangGraph 有状态工作流引擎**，将整个 Text2SQL 过程建模为一个可迭代纠错的 Agent，显著提升了复杂业务场景下的 SQL 生成准确率。

**适用场景：**
- 业务人员无需编写 SQL 即可查询数据仓库
- 数据分析师快速探索和验证业务指标
- BI 系统的智能自然语言查询入口
- 企业内部数据平台的对话式交互层

---

## ✨ 核心特性

| 特性 | 说明 |
|------|------|
| 🧠 **LangGraph Agent 工作流** | 18 个专用节点，涵盖意图识别 → 多路召回 → SQL 生成 → 校验纠错 → 执行 → 摘要的完整链路 |
| 🔍 **多级 RAG 增强** | 向量语义检索（Qdrant）+ 全文索引（Elasticsearch），精准召回表结构、指标定义及枚举值 |
| 🔄 **自动迭代纠错** | SQL 执行失败时，Agent 自动携带 Hive 错误信息重写 SQL，支持多轮重试（默认最多 5 次） |
| 📊 **元数据可视化治理** | YAML 编辑器实时预览，一键同步至 MySQL / Qdrant / ES 三端存储 |
| 🛠️ **技能知识库（Skills）** | Markdown 格式录入业务规则与 SQL 模板，Agent 动态选取并注入上下文 |
| ⚡ **SSE 流式响应** | 服务端事件推送，前端打字机式输出 + 实时进度步骤展示 |
| 🔐 **精细化权限管控** | JWT 认证 + 表级 / 字段级双层权限白名单 / 黑名单，越权访问明确告知缺失资源 |
| 🌐 **中文优化** | 集成 jieba 分词，IK 中文分析器（ES），针对中文业务场景优化 |

---

## 🏗️ 技术架构

### 整体架构图

```mermaid
graph LR
    subgraph Frontend["表现层 (React + Vite)"]
        UI["React 19 · Ant Design 6.x"]
        SSE_Client["SSE 流式接收"]
        Pages["Chat · Metadata · Skills · Permissions"]
    end

    subgraph Backend["服务层 (FastAPI)"]
        Router["API Routers\n(auth / sessions / text2sql\n metadata / skills / permissions)"]
        Auth["JWT 鉴权 · 限流"]
        Service["业务服务层"]
    end

    subgraph Agent["推理引擎 (LangGraph)"]
        Graph["工作流状态机\n(18 节点)"]
        LLM["DashScope qwen-max\n(可替换为 OpenAI)"]
        Prompt["提示词工程\n(.prompt 模板文件)"]
    end

    subgraph Storage["持久化层"]
        MySQL[("MySQL 8\n元数据 · 用户 · 会话历史")]
        Qdrant[("Qdrant\n向量索引")]
        ES[("Elasticsearch 8\n枚举值全文检索")]
        Redis[("Redis\nLangGraph Checkpoint")]
        Hive[("Hive 2.3\n数据仓库 SQL 执行")]
    end

    UI -- "REST / SSE" --> Router
    Router --> Auth --> Service
    Service --> Graph
    Graph --> LLM & Prompt
    Graph -- "召回" --> Qdrant & ES
    Graph -- "对话记忆" --> Redis
    Graph -- "SQL 执行" --> Hive
    Service -- "元数据 · 会话" --> MySQL
```

### 各层职责

| 层级 | 技术 | 职责 |
|------|------|------|
| **前端** | React 19 + Vite + Ant Design | 对话交互、元数据编辑、技能管理、权限配置 |
| **API 层** | FastAPI (async) | HTTP 路由、JWT 鉴权、请求校验、SSE 推送 |
| **服务层** | Python 纯业务逻辑 | 会话管理、元数据同步编排、权限校验 |
| **Agent 层** | LangGraph | Text2SQL 状态机、多轮纠错、RAG 检索编排 |
| **LLM** | DashScope qwen-max | 意图分类、关键字提取、SQL 生成与纠错、结果摘要 |
| **MySQL** | 结构化存储 | 表/字段/指标元数据、用户账号、会话历史 |
| **Qdrant** | 向量数据库 | 列语义搜索、指标语义搜索、技能知识库搜索 |
| **Elasticsearch** | 全文索引 | 枚举值中文模糊匹配（IK 分词） |
| **Redis** | KV 存储 | LangGraph 状态 Checkpoint，支持多轮对话上下文 |
| **Hive** | 数据仓库 | 实际 SQL 校验与执行 |

---

## 🤖 LangGraph 工作流

Text2SQL 全流程由 18 个专用节点组成，分为两条路径：

```
用户输入
   │
   ▼
prepare_query          # 查询预处理（多轮改写）
   │
   ▼
route_intent           # 意图分类：闲聊 or 取数
   │
   ├─── [chat]  ──────────────────────────────► answer_result ──► END
   │
   └─── [sql] ──►  extract_keywords            # 关键词 + 实体提取
                       │
                       ▼
                   select_skills               # 选择相关技能模板
                       │
                       ├─► recall_skill        # 技能知识库向量召回
                       ├─► recall_metric       # 指标向量召回
                       ├─► recall_column       # 字段向量召回
                       └─► recall_value        # 枚举值全文召回
                               │
                               ▼
                       merge_retrieved_info    # 合并全部召回结果
                               │
                               ▼
                       filter_table            # 表粒度过滤
                               │
                               ▼
                       filter_metric           # 指标粒度过滤
                               │
                               ▼
                       add_extra_context       # 注入日期/DB版本等上下文
                               │
                               ▼
                       check_permission        # 表级/字段级权限校验
                               │
                    ┌──────────┴──────────┐
               [无权限]                [有权限]
                  │                       │
                  ▼                       ▼
                 END               generate_sql      # LLM 生成 SQL
                                        │
                                        ▼
                                   validate_sql      # Hive 语法校验
                                        │
                              ┌─────────┴──────────┐
                          [失败]                 [通过]
                             │                     │
                             ▼                     ▼
                        correct_sql           execute_sql     # Hive 执行
                        (最多 5 次)                │
                             │                     ▼
                    [仍失败/超次数]           answer_result    # 生成自然语言摘要
                             │                     │
                             ▼                     ▼
                            END                   END
```

### 关键节点说明

| 节点 | 说明 |
|------|------|
| `prepare_query` | 基于对话历史对用户问题进行指代消解和改写，确保多轮语境连贯 |
| `route_intent` | 调用 LLM 判断是"闲聊"（直接回复）还是"取数"（走 SQL 链路） |
| `recall_column` | 利用问题关键词在 Qdrant 向量索引中语义检索最相关字段 |
| `recall_value` | 在 Elasticsearch 中全文搜索枚举值，解决 `WHERE channel = '天猫'` 等精确匹配 |
| `check_permission` | 按用户权限白名单过滤可用表和字段，越权时明确告知缺失资源名称 |
| `generate_sql` | 携带完整上下文（表结构 + 指标定义 + 业务知识 + 日期）调用 LLM 生成 SQL |
| `validate_sql` | 通过 Hive `EXPLAIN` 接口校验 SQL 语法（不实际执行） |
| `correct_sql` | 携带 Hive 报错信息调用 LLM 精准修复，最多重试 5 次；超次数时返回友好错误提示 |
| `execute_sql` | 在 Hive 上实际执行 SQL，返回原始结果集 |
| `answer_result` | 将结果集流式生成自然语言摘要，打字机效果推送至前端 |

---

## 🚀 快速开始

### 前置要求

| 工具 | 版本要求 | 说明 |
|------|----------|------|
| Python | 3.12+ | 推荐使用 [uv](https://docs.astral.sh/uv/) 管理依赖 |
| Node.js | 20+ | 前端构建工具 |
| Docker | 20+ | 启动全量基础设施 |
| DashScope API Key | — | 阿里云大模型 API，用于 LLM 和 Embedding |

### 第一步：克隆项目

```bash
git clone https://github.com/kylin-syh/data-agent.git
cd data-agent
```

### 第二步：启动基础设施

```bash
cd docker
docker compose up -d
```

等待所有容器健康检查通过（约 1~2 分钟）：

```bash
docker compose ps
# 预期看到 7 个服务均为 healthy 状态：
#   hive-server    ✓
#   hive-metastore ✓
#   mysql          ✓
#   elasticsearch  ✓
#   kibana         ✓
#   qdrant         ✓
#   redis          ✓
```

| 服务 | 默认端口 | 说明 |
|------|----------|------|
| MySQL | 3306 | 元数据与用户数据 |
| Hive | 10000 / 10002 | 数据仓库（ThriftServer / WebUI） |
| Qdrant | 6333 / 6334 | 向量数据库（HTTP / gRPC） |
| Elasticsearch | 9200 | 全文检索 |
| Kibana | 5601 | ES 可视化管理界面 |
| Redis | 6379 | 状态存储 |

### 第三步：配置后端

```bash
# 安装 Python 依赖（使用 uv，推荐）
uv sync

# 设置必需的环境变量
export AI_DASHSCOPE_API_KEY="sk-xxxxxxxxxxxxxx"   # 必填：DashScope API Key
export DATA_AGENT_JWT_SECRET="your-secret-key"    # 建议修改：JWT 签名密钥
```

### 第四步：启动后端服务

```bash
uv run python -m app.server
```

### 第五步：启动前端

```bash
cd web
npm install
npm run dev
```

打开浏览器访问 `http://localhost:5173`，注册账号后即可开始使用。

---

## ⚙️ 配置说明

主配置文件位于 `conf/app_config.yaml`：

```yaml
# ─── 日志 ─────────────────────────────────────────────────────────────
log:
  level: INFO
  file_path: logs/app.log         # 日志文件路径
  rotation: "1 day"               # 每天轮转
  retention: "7 days"             # 保留 7 天

# ─── 数据库（MySQL）─────────────────────────────────────────────────
mysql:
  host: localhost
  port: 3306
  user: kylin
  password: "123456"
  database: nova_db

# ─── 数据仓库（Hive）───────────────────────────────────────────────
hive:
  host: localhost
  port: 10000
  database: dw

# ─── 向量数据库（Qdrant）──────────────────────────────────────────
qdrant:
  host: localhost
  port: 6333
  embedding_size: 1024

# ─── Embedding 模型（DashScope）──────────────────────────────────
embedding:
  model: text-embedding-v4
  dimension: 1024
  chunk_size: 10                  # 批量向量化的分块大小

# ─── 全文检索（Elasticsearch）────────────────────────────────────
elasticsearch:
  host: localhost
  port: 9200
  index: data_agent

# ─── 缓存 / Checkpoint（Redis）───────────────────────────────────
redis:
  host: localhost
  port: 6379
  db: 0

# ─── 大语言模型 ───────────────────────────────────────────────────
llm:
  model: qwen-max                 # 可替换为 gpt-4o 等 OpenAI 兼容模型
```

### 环境变量

| 变量名 | 是否必填 | 说明 |
|--------|----------|------|
| `AI_DASHSCOPE_API_KEY` | **必填** | DashScope LLM 和 Embedding API 密钥 |
| `DATA_AGENT_JWT_SECRET` | 建议修改 | JWT 签名密钥，默认值仅供开发使用 |
| `VITE_API_BASE_URL` | 可选 | 前端 API 基地址，默认为空（代理模式） |

### 切换 LLM 供应商

NovaSQL 基于 LangChain 构建，可轻松替换 LLM。编辑 `app/agent/llm.py`：

```python
# 使用 OpenAI
from langchain_openai import ChatOpenAI
llm = ChatOpenAI(model="gpt-4o", temperature=0)

# 使用 DashScope（默认）
from langchain_community.chat_models.tongyi import ChatTongyi
llm = ChatTongyi(model="qwen-max", temperature=0)
```

---

## 📚 功能详解

### 1. 智能对话（Text2SQL）

用户在对话框输入自然语言，系统实时推送以下内容：

- **进度步骤**：`意图识别 → 关键词提取 → 多路召回 → 生成SQL → 校验SQL → 执行SQL → 生成摘要`
- **SQL 展示**：生成的 SQL 以代码高亮展示，支持复制
- **结果表格**：原始查询结果以分页表格展示
- **自然语言摘要**：流式输出结论性描述
- **澄清反问**：问题缺少查询对象/表名时，先反问并列出当前账号真正可查询的表，
  不生成猜测性 SQL（`intent_type=clarify`，前端标注「需要补充信息」）
- **反问只列真实表**：反问文案会把当前账号可查询的表清单喂给模型，并在返回前做一次
  校验——一旦出现元数据里没有的表（如“订单表/客户表”），直接替换成真实清单，
  避免用户以为系统里有这些表
- **关联键校验（样本提数）**：用户点名的字段在目标表不存在时（例如拿 `swift_number`
  去关联没有该字段的 `a69`），不会自行换成 `cus_num` 之类的字段硬关联，而是反问并给出
  可行方案（如“先经流水样本表 `swift_number` 两跳、再用 `cell` 关联 `a69`”）；
  用户回 `1/2` 即按该方案执行（`need_clarification=true`，前端同样标注「需要补充信息」）
- **上下文贯通**：样本提数（含反问）虽走独立 REST 接口，也会把该轮对话写回会话记忆，
  因此接着追问“swift_number 关联”时能自动补全成上一轮的完整需求，不会“失忆”
- **0 行诊断**：样本关联后 0 行时会区分两种情况——字段两边不存在（反问换关联键）与
  字段存在但样本值在目标表里查不到（列出两侧示例值，提示样本可能不是取自该表）
- **上一轮结果复用**：追问“把上面的结果再关联 a69”时，会把上一轮 SQL 包成
  `WITH prev AS (...)` 直接复用，只处理上一轮命中的记录，不会重新对原始表全量 JOIN
- **关联字段不唯一先反问**：两张表有多个同名可用键（如 cell / cus_num / user_date）而用户没指定时，
  先列出候选字段让用户选择，不自行挑一个或多个字段拼 JOIN
- **样本/普通提问自动分流**：页面上挂着样本时，只有提到样本（“样本/上传/CSV/附件”
  或样本字段名）的问题才走样本关联；像“流水表输出 10 条”“看下 a69 的十条数据”这种
  与样本无关的提问会回退普通 Text2SQL，不会被强行改写成 JOIN（已确认的字段映射 hints
  本身不再触发样本路径）
- **结果导出**：结果卡片支持「导出 CSV」，服务端先落盘到 `EXPORT_DIR`
  （local 模式默认 `E:\data-agent\exports`，UTF-8 BOM，Excel 直接可读），
  同时以附件返回浏览器下载，界面提示实际保存路径
- **默认不落盘**：输入框左侧的「写入文件」开关默认关闭（仅展示结果）；只有打开开关填写路径、
  或在需求里明确写“导出到 E:\xxx”时才会写盘，避免没要求的提数自动生成 CSV

**自动纠错机制：**

当 SQL 执行失败时，Agent 会自动进入纠错循环：

```
第 1 次失败 → 携带 Hive 错误信息重写 SQL → 再次校验
第 2 次失败 → 继续修正 → ...
...
第 5 次失败 → 返回友好提示并保留对话记录：
  "抱歉，系统尝试多次修正 SQL 后仍未能生成有效查询，请稍后重试或换一种提问方式。
   最后一次错误信息：[具体错误]"
```

### 2. 元数据管理

元数据是 Text2SQL 的"知识地图"，定义了数据仓库的表结构、字段语义和业务指标。

**配置格式（YAML）：**

```yaml
tables:
  - name: order_detail          # 物理表名（必须与 Hive 一致）
    role: fact                  # 角色：fact（事实表）/ dimension（维度表）
    description: 订单明细表，记录每笔交易的商品、渠道、金额等信息
    columns:
      - name: order_id
        type: string
        role: id
        description: 订单唯一标识符
      - name: channel
        type: string
        role: dimension
        description: 销售渠道
        alias: [渠道, 来源渠道]
        examples: [天猫, 京东, 抖音, 拼多多]
      - name: gmv
        type: decimal
        role: measure
        description: 订单商品成交总金额（GMV）
        alias: [成交额, 交易额]

metrics:
  - name: 月度GMV
    description: 自然月内的商品成交总金额
    relevant_columns: [order_detail.gmv, order_detail.order_date]
    alias: [当月GMV, 月GMV]
    sql_examples:
      - |
        SELECT
          DATE_FORMAT(order_date, '%Y-%m') AS month,
          SUM(gmv) AS monthly_gmv
        FROM order_detail
        WHERE order_date >= DATE_FORMAT(CURRENT_DATE, '%Y-%m-01')
        GROUP BY DATE_FORMAT(order_date, '%Y-%m')
```

**同步流程：**

1. 在 Web 端编写 / 修改 YAML 配置
2. 点击"预览"验证 YAML 格式
3. 点击"同步"——系统自动：
   - 写入 MySQL（建立关系映射）
   - 计算 Embedding 写入 Qdrant（语义检索）
   - 提取枚举值写入 ES（精确匹配）
4. 通过 SSE 实时查看同步进度

### 3. 技能知识库（Skills）

技能是业务规则、计算口径和 SQL 模板的文档化沉淀。当 Agent 识别到相关查询时，会自动召回对应技能并注入 SQL 生成上下文。

**技能文档示例（Markdown）：**

```markdown
# 复购率计算口径

## 定义
复购率 = 购买 2 次及以上的用户数 / 总购买用户数 × 100%

## 注意事项
- 统计周期默认为自然月，需按 order_date 过滤
- 用户以 user_id 去重，不以设备或 cookie 识别

## SQL 模板
SELECT
  COUNT(DISTINCT CASE WHEN order_count >= 2 THEN user_id END) * 100.0
  / COUNT(DISTINCT user_id) AS repurchase_rate
FROM (
  SELECT user_id, COUNT(1) AS order_count
  FROM order_detail
  WHERE DATE_FORMAT(order_date, '%Y-%m') = '${month}'
  GROUP BY user_id
) t
```

### 4. 权限管控

系统支持表级和字段级的双层权限控制：

| 权限类型 | 配置方式 | 越权响应示例 |
|----------|----------|--------------|
| **表白名单** | 为用户分配可访问的表 | `抱歉，您无权访问以下数据表：· user_profile · order_detail` |
| **字段黑名单** | 屏蔽特定字段（如手机号、身份证） | `抱歉，以下字段已被管理员设置为不可访问：· user_profile.phone · user_profile.id_card` |

管理员拥有所有表和字段的无限制访问权限。

---

## 📡 API 文档

启动后端后访问 `http://localhost:8000/docs` 查看完整 Swagger 文档。

### 主要接口概览

| 模块 | 方法 | 路径 | 说明 |
|------|------|------|------|
| **认证** | POST | `/api/auth/register` | 注册账号 |
| | POST | `/api/auth/login` | 登录获取 JWT Token |
| **会话** | GET | `/api/sessions` | 获取会话列表 |
| | POST | `/api/sessions` | 创建新会话 |
| | DELETE | `/api/sessions/{id}` | 删除会话 |
| **对话** | POST | `/api/sessions/{id}/messages` | 同步发送消息（带缓存） |
| | **POST** | **`/api/sessions/{id}/messages/stream`** | **流式 SSE 发送消息（推荐）** |
| | GET | `/api/sessions/{id}/messages` | 获取历史消息 |
| **元数据** | POST | `/api/metadata/preview` | 预览 YAML 解析结果 |
| | POST | `/api/metadata/configs` | 保存元数据配置 |
| | POST | `/api/metadata/configs/{id}/sync` | 触发同步到向量库/ES |
| **技能** | GET | `/api/skills` | 列出所有技能 |
| | POST | `/api/skills/upload` | 上传技能文档 |
| **权限** | GET | `/api/permissions/users` | 列出用户权限 |
| | PUT | `/api/permissions/users/{id}` | 更新用户权限 |
| **样本提数** | POST | `/api/import/sample/match` | 上传样本 CSV，返回表头与候选字段映射 |
| | POST | `/api/import/sample/query` | 按样本值过滤单表并可选导出 CSV |
| | POST | `/api/import/sample/extract` | 样本建表 + 自然语言需求关联提数（含关联键反问） |

### SSE 流式事件格式

`/api/sessions/{id}/messages/stream` 返回 `text/event-stream`，事件类型如下：

```
# 进度步骤
event: progress
data: {"type":"progress","step":"生成SQL","status":"running"}

# 流式文本块（打字机效果）
event: assistant_delta
data: {"type":"assistant_delta","data":"根据您的查询，上月天猫渠道"}

# SQL 执行结果
event: result
data: {"type":"result","data":[{"channel":"天猫","gmv":12345678}]}

# 最终完整结果
event: final
data: {"type":"final","data":{"turn_number":3,"query":"...","sql":"SELECT...","sql_result":[...],"answer":"..."}}

# 错误
event: error
data: {"type":"error","data":{"message":"请求超时，请稍后重试"}}
```

---

## 📂 目录结构

```
nova-sql/
├── app/                            # 后端 Python 包
│   ├── agent/                      # LangGraph Agent 引擎
│   │   ├── nodes/                  # 18 个工作流节点
│   │   │   ├── prepare_query.py
│   │   │   ├── route_intent.py
│   │   │   ├── extract_keywords.py
│   │   │   ├── select_skills.py
│   │   │   ├── recall_column.py
│   │   │   ├── recall_metric.py
│   │   │   ├── recall_skill.py
│   │   │   ├── recall_value.py
│   │   │   ├── merge_retrieved_info.py
│   │   │   ├── check_permission.py
│   │   │   ├── filter_table.py
│   │   │   ├── filter_metric.py
│   │   │   ├── add_extra_context.py
│   │   │   ├── generate_sql.py
│   │   │   ├── validate_sql.py
│   │   │   ├── correct_sql.py
│   │   │   ├── execute_sql.py
│   │   │   └── answer_result.py
│   │   ├── graph.py                # LangGraph 图定义与边逻辑
│   │   ├── state.py                # AgentState TypedDict 定义
│   │   ├── context.py              # 运行时上下文（依赖注入）
│   │   └── llm.py                  # LLM 客户端初始化
│   ├── api/
│   │   └── routers/                # FastAPI 路由模块
│   │       ├── auth.py
│   │       ├── sessions.py
│   │       ├── text2sql.py         # SSE 流式接口
│   │       ├── metadata.py
│   │       ├── skills.py
│   │       ├── permissions.py
│   │       └── health.py
│   ├── services/                   # 业务逻辑层
│   │   ├── conversation_session_service.py  # 会话管理 + 图调度
│   │   ├── metadata_sync_service.py
│   │   └── ...
│   ├── repositories/               # 数据访问层
│   │   ├── mysql/                  # MySQL 仓储
│   │   ├── qdrant/                 # 向量库仓储
│   │   ├── es/                     # ES 仓储
│   │   └── hive/                   # Hive 仓储
│   ├── entities/                   # 领域模型（纯 Python dataclass）
│   ├── schemas/                    # Pydantic 请求/响应 Schema
│   ├── clients/                    # 外部连接客户端管理
│   ├── core/                       # 日志、异常、JWT、限流
│   └── server.py                   # FastAPI 应用入口
├── web/                            # 前端 React 项目
│   ├── src/
│   │   ├── App.tsx                 # 主应用（对话页面）
│   │   ├── api.ts                  # API 封装（含 SSE 解析）
│   │   └── SkillsPage.tsx          # 技能管理页面
│   └── package.json
├── prompts/                        # LLM 提示词模板（.prompt 文件）
│   ├── generate_sql.prompt         # 核心：SQL 生成提示词
│   ├── correct_sql.prompt          # SQL 纠错提示词
│   ├── classify_query_intent.prompt
│   ├── answer_sql_result.prompt
│   ├── filter_table_info.prompt
│   ├── filter_metric_info.prompt
│   ├── select_skills.prompt
│   ├── rewrite_follow_up_query.prompt
│   └── extend_keywords_for_*.prompt (×3)
├── conf/
│   └── app_config.yaml             # 统一配置文件
├── docker/
│   ├── docker-compose.yaml         # 全量基础设施编排
│   └── init/                       # 容器初始化脚本
├── tests/                          # 测试文件
├── docs/
│   └── screenshots/                # 系统截图（用于 README）
├── pyproject.toml                  # Python 项目元数据（uv）
└── README.md
```

---

## 📄 许可证

## ☁️ ACIP 沙箱（remote）适配说明

本仓库已按 acip-skills 插件要求做了 remote 沙箱适配：

- **配置占位符**：`conf/app_config.yaml` 不写明文地址/密钥，连接字段全部为 `${oc.env:...}` 占位符，由沙箱按需注入（ob / redis / es / qdrant）；`.acip/config.yaml` 声明 `languages` 与 `middlewares`。
- **数据仓库**：沙箱内没有 Hive，数仓查询改由同一 ob（MySQL 协议）实例承载（`app/repositories/warehouse/`、`app/clients/warehouse_client_manager.py`），对外接口与原 `DWHiveRepository` 一致。
- **依赖真源**：`environment.yml` 是运行依赖唯一真源（pip 依赖全部锁版本）；语言运行时来自平台矩阵（python 3.13 / nodejs 22）。
- **构建**：`MODULE.bazel` / `BUILD.bazel` / `toolchains/` 由 init 预检生成，`bazel build //:data_agent_py_lib` 校验源码可编译。
- **模型 API（非平台中间件，需自行提供）**：设置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL_NAME` 与 `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL`，对应 `conf/app_config.yaml` 的 `llm` / `embedding` 段。
- **模型名在哪改**：local 模式实际生效的是 `.acip/config.yaml` 的 `run.env.LLM_MODEL_NAME`
  （`scripts/start_local.ps1` 读取后注入进程环境，当前为 `qwen4-max`）；
  `conf/app_config.yaml` 里的 `qwen-max` 只是环境变量缺失时的兜底默认值。
- **沙箱网络边界（实测）**：run 沙箱没有公网出口、DNS 不可达，只能访问平台按需注入的中间件地址（ob / redis / es / qdrant）；内网模型网关（如 `https://t.100credit.cn/v1`）在沙箱内不可达，需要平台网关评审/白名单放行后才能调用。
- **大模型 provider**：`LLM_PROVIDER=mock`（`.acip/config.yaml` 的 `run.env` 已启用）使用 `app/agent/mock_llm.py` 的**离线兜底模型**：不发起任何网络请求，按本项目 prompt 模板返回结构化结果，用于让完整 Text2SQL 链路在沙箱里跑通；网关放行后改成 `LLM_PROVIDER=openai` 并补 `LLM_API_KEY`（key 只经 `sandbox_run` 注入，不落盘、不进 git）。
- **向量化 provider**：内网模型网关没有 embedding 模型，沙箱内用 `EMBEDDING_PROVIDER=local`（本地确定性哈希向量，无外部依赖，`app/clients/local_embeddings.py`），只保证向量写入/召回机制可用，不保证语义质量；拿到内网向量服务后切回 `openai`，并把 `EMBEDDING_DIMENSIONS` 调成模型维度（平台 qdrant scope 集合维度固定，需与集合一致）。
- **es 权限兜底**：平台 es key 没有建索引权限时，`ValueESRepository` 会自动降级（取值全文召回返回空结果并告警），不阻断元数据同步主流程。
- **元数据库建表**：沙箱内用项目 env 解释器执行 `python scripts/bootstrap_db.py`，对 `docker/mysql/init.sql` 做幂等建表。
- **端到端冒烟**：`python scripts/smoke_text2sql.py`（在 ob 上建演示表 → 写元数据配置并同步 → 调 `POST /api/text2sql/query` → 打印 ob 计数与 qdrant 向量点数）。
- **前端托管**：`web/dist`（`npm ci && npm run build` 的产物）随仓库提交，后端在 `/` 上以 `SPAStaticFiles` 静态托管（见 `app/api/app.py`），前端 API 走相对路径天然同源，因此沙箱里不需要第二个端口或 nginx。`web/dist` 存在时才挂载，缺失时后端的 API/`/docs` 行为不变。

---

## 📄 许可证

本项目基于 [MIT License](LICENSE) 协议开源。

---
