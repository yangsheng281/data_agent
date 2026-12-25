# 本机开发约定（NovaSQL / data-agent）

## 磁盘使用硬约束

- **C 盘空间严重不足，严禁把软件、依赖、数据写到 C 盘。**
- 安装软件/工具链：装到 `D:\`（`D:\nodejs`、`D:\Git`、`D:\docker_data` 已在用）。
- 中间文件、缓存、日志、导出数据：放 `E:\`（项目根 `E:\data-agent`）。
- 依赖与包缓存一律重定向到 E 盘，例如：
  - `PIP_CACHE_DIR=E:\data-agent\.local\pip-cache`
  - `npm_config_cache=E:\data-agent\.local\npm-cache`
- Docker 数据盘放在 `D:\docker_data\docker-desktop`，数据库数据目录在 `E:\data-agent\.local\mysql\data`、`E:\data-agent\.local\redis\data`。
- 系统临时目录（`C:\Users\...\Temp`）只允许放进程运行期临时文件，不得在那里存持久化数据。

## 密钥与配置

- 密钥只通过环境变量注入（`LLM_API_KEY`、`QDRANT_API_KEY` 等），**不写进 git、不写进配置文件、不写日志**。
- 非敏感默认值放 `.acip/config.yaml` 的 `run.env`；本机覆盖值放 `.local/local.env`（git 忽略）。

## 本机 local 模式

- 启动：`cd E:\data-agent; .\scripts\start_local.ps1`（需 Docker Desktop 已启动）。
- 依赖：`.venv`（Python 3.13），依赖清单见 `.acip/local-requirements.txt`。
- 组件：MySQL `127.0.0.1:3306`（容器 `novasql-mysql`）、Redis `127.0.0.1:6379`（`novasql-redis`）、
  向量库云端 qdrant、Embedding 本机 Ollama `bge-m3`、LLM 阿里云 MAAS。
- 前端产物 `web/dist` 由后端同端口（8000）托管，改前端后需 `cd web; npm run build` 并重启服务。

## 回答语言

- 与用户沟通一律使用中文。
