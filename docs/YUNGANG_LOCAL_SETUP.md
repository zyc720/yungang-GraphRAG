# 云冈 GraphRAG 本地环境搭建

本文档用于阶段 1：跑通原 `llm-graph-builder + Neo4j` 本地环境。当前阶段只验证原项目基础链路，不新增云冈业务功能，不修改核心 GraphRAG 逻辑。

## 前置条件

- Docker Desktop 或 Docker Engine。
- Python 3.12+，用于前后端分开启动时运行后端。
- Node.js 20+ 和 Yarn，用于前后端分开启动时运行前端。
- Neo4j 5.23+，并安装 APOC。
- 至少一个可用 LLM 配置，用于真正执行图谱抽取。只验证前后端启动和 Neo4j 连接时，可以先不填 LLM key。

Neo4j 版本需要 5.23 或更高，因为后端使用了 Neo4j 较新的 Cypher variable-scope subquery 语法。

## 环境变量文件

仓库提供三类安全示例：

- 根目录 `.env.yungang.example`：Docker Compose 变量示例，主要影响 compose build args 和透传变量。
- `backend/.env.yungang.example`：后端运行需要的 Neo4j、LLM、embedding 配置示例。
- `frontend/.env.yungang.example`：前端运行需要的 Vite 配置示例。

实际运行前复制为真实 `.env` 文件：

```bash
cp .env.yungang.example .env
cp backend/.env.yungang.example backend/.env
cp frontend/.env.yungang.example frontend/.env
```

真实 `.env` 文件已被 `.gitignore` 忽略。不要提交真实 API key、Neo4j 密码或云服务凭据。

## Docker Compose 启动方式

Docker Compose 会启动后端和前端，但不会启动 Neo4j。请先准备 Neo4j Aura 或本地 Neo4j。

1. 准备环境变量：

```bash
cp .env.yungang.example .env
cp backend/.env.yungang.example backend/.env
cp frontend/.env.yungang.example frontend/.env
```

2. 编辑 `backend/.env`，至少填入：

```env
NEO4J_URI="neo4j+s://YOUR-AURA-HOST.databases.neo4j.io"
NEO4J_USERNAME="neo4j"
NEO4J_PASSWORD="YOUR_PASSWORD"
NEO4J_DATABASE="neo4j"
```

如果要执行文档抽取，还需要填入至少一个 LLM 配置，例如 OpenAI 或 Diffbot。不要把真实 key 写入 example 文件。

3. 编辑 `frontend/.env`，确认后端地址：

```env
VITE_BACKEND_API_URL="http://localhost:8000"
```

4. 启动：

```bash
docker compose up --build
```

5. 访问：

- 前端：http://localhost:8080
- 后端健康检查：http://localhost:8000/health
- 后端 API 文档：http://localhost:8000/docs

停止服务：

```bash
docker compose down
```

## 前后端分开启动方式

这种方式适合开发调试，也适合使用 Neo4j Desktop 的场景。

### 后端

```bash
cp backend/.env.yungang.example backend/.env
cd backend
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn score:app --reload --host 0.0.0.0 --port 8000
```

Windows PowerShell 使用：

```powershell
Copy-Item backend/.env.yungang.example backend/.env
cd backend
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn score:app --reload --host 0.0.0.0 --port 8000
```

如果 PowerShell 不允许激活虚拟环境，先为当前用户放开脚本策略：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 前端

另开一个终端：

```bash
cp frontend/.env.yungang.example frontend/.env
cd frontend
yarn
yarn run dev
```

Vite 默认会输出本机访问地址，通常是：

- http://localhost:5173

如果使用 Docker Compose 构建的前端，则访问：

- http://localhost:8080

## Neo4j Aura 连接方式

在 Aura 控制台创建数据库后，复制连接信息到 `backend/.env`：

```env
NEO4J_URI="neo4j+s://YOUR-AURA-HOST.databases.neo4j.io"
NEO4J_USERNAME="neo4j"
NEO4J_PASSWORD="YOUR_PASSWORD"
NEO4J_DATABASE="neo4j"
```

注意事项：

- Aura 通常使用 `neo4j+s://`。
- 密码只写在本地 `backend/.env`，不要写入任何 example 或文档。
- 若前端仍弹出连接框，可以手动填入相同连接信息。

## 本地 Neo4j 连接方式

### 使用 Docker 运行 Neo4j

示例命令如下，密码请自行替换，且不要提交：

```bash
docker run --name yungang-neo4j \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/YOUR_LOCAL_PASSWORD \
  -e NEO4J_PLUGINS='["apoc"]' \
  neo4j:5.23
```

然后在 `backend/.env` 中配置：

```env
NEO4J_URI="neo4j://localhost:7687"
NEO4J_USERNAME="neo4j"
NEO4J_PASSWORD="YOUR_LOCAL_PASSWORD"
NEO4J_DATABASE="neo4j"
```

如果后端运行在 Docker 容器内，而 Neo4j 运行在宿主机上，可尝试：

```env
NEO4J_URI="neo4j://host.docker.internal:7687"
```

### 使用 Neo4j Desktop

Neo4j Desktop 适合与“前后端分开启动方式”配合使用。创建本地 DBMS 时请确认：

- 版本为 Neo4j 5.23+。
- APOC 已安装并启用。
- Bolt 端口通常为 `7687`。

`backend/.env` 示例：

```env
NEO4J_URI="neo4j://localhost:7687"
NEO4J_USERNAME="neo4j"
NEO4J_PASSWORD="YOUR_LOCAL_PASSWORD"
NEO4J_DATABASE="neo4j"
```

## 关键环境变量

后端最小连接变量：

- `NEO4J_URI`：Neo4j Bolt URI，例如 `neo4j+s://...` 或 `neo4j://localhost:7687`。
- `NEO4J_USERNAME`：Neo4j 用户名。
- `NEO4J_PASSWORD`：Neo4j 密码。
- `NEO4J_DATABASE`：数据库名，本地和 Aura 默认通常是 `neo4j`。

后端 LLM/embedding 变量：

- `OPENAI_API_KEY`：使用 OpenAI 模型或 OpenAI embedding 时需要。
- `LLM_MODEL_CONFIG_OPENAI_GPT_5_4_MINI`：OpenAI 模型配置示例。
- `LLM_MODEL_CONFIG_DIFFBOT`：Diffbot 配置示例。
- `EMBEDDING_PROVIDER`：低配本地验证可先用 `sentence-transformer`。
- `EMBEDDING_MODEL`：低配本地验证可先用 `all-MiniLM-L6-v2`。
- `TRACK_USER_USAGE`：本地低配建议设为 `false`，避免还要配置 token tracker 数据库。

前端关键变量：

- `VITE_BACKEND_API_URL`：后端 API 地址。
- `VITE_REACT_APP_SOURCES`：启用的数据来源。低配本地可先用 `local,wiki,web`。
- `VITE_LLM_MODELS`：开发环境显示的模型列表。
- `VITE_LLM_MODELS_PROD`：Docker 构建或生产模式显示的模型列表。
- `VITE_SKIP_AUTH`：本地建议为 `true`。

## Windows PowerShell 注意事项

- 复制文件使用 `Copy-Item`：

```powershell
Copy-Item backend/.env.yungang.example backend/.env
Copy-Item frontend/.env.yungang.example frontend/.env
Copy-Item .env.yungang.example .env
```

- 激活 Python 虚拟环境使用：

```powershell
.\venv\Scripts\Activate.ps1
```

- PowerShell 中设置临时环境变量使用：

```powershell
$env:VITE_BACKEND_API_URL = "http://localhost:8000"
```

- 如果 Docker 命令中的引号导致 Neo4j 插件参数解析失败，可以改用 Docker Desktop 图形界面配置，或在 PowerShell 中使用反引号换行。

## 常见错误排查

### `backend/.env` 或 `frontend/.env` 不存在

现象：Docker Compose 启动时报 env file 找不到，或前端后端配置为空。

处理：

```bash
cp backend/.env.yungang.example backend/.env
cp frontend/.env.yungang.example frontend/.env
```

### 后端 `/health` 无法访问

检查：

- 后端进程是否启动。
- 端口 `8000` 是否被占用。
- Docker 容器日志是否有依赖安装或启动错误。

命令：

```bash
curl http://localhost:8000/health
docker compose logs backend
```

### 前端页面打不开

检查：

- Docker Compose 模式访问 `http://localhost:8080`。
- 分开启动模式访问 Vite 输出的地址，通常是 `http://localhost:5173`。
- `VITE_BACKEND_API_URL` 是否指向 `http://localhost:8000`。

### 前端能打开但 API 请求失败

检查：

- 后端 `/health` 是否正常。
- `frontend/.env` 中 `VITE_BACKEND_API_URL` 是否正确。
- 修改 `frontend/.env` 后是否重启了前端。

### Neo4j 连接失败

检查：

- Neo4j 版本是否为 5.23+。
- APOC 是否安装。
- Aura URI 是否使用 `neo4j+s://`。
- 本地 Neo4j 是否监听 `7687`。
- 后端在 Docker 容器中访问宿主机 Neo4j 时，URI 是否改为 `neo4j://host.docker.internal:7687`。

### 图谱抽取失败

环境跑通不等于 LLM 抽取可用。若上传文档后抽取失败，继续检查：

- 是否配置了至少一个可用 LLM。
- 前端模型列表是否包含该模型。
- 后端对应 `LLM_MODEL_CONFIG_*` 是否配置了真实 key。
- embedding 配置是否可用。

### Docker build 下载模型很慢

后端 Dockerfile 会下载 `sentence-transformers/all-MiniLM-L6-v2` 作为本地模型。首次构建较慢是正常现象；若网络失败，可以先采用前后端分开启动方式排查基础配置。

## 跑通判断

后端跑通：

- `curl http://localhost:8000/health` 返回 HTTP 200。
- 浏览器能打开 `http://localhost:8000/docs`。

前端跑通：

- Docker Compose 模式能打开 `http://localhost:8080`。
- 分开启动模式能打开 Vite 输出的本地地址。
- 浏览器开发者工具中没有持续的后端连接失败。

Neo4j 跑通：

- Neo4j Browser 或 Aura 控制台可登录。
- 能执行：

```cypher
RETURN 1 AS ok;
```

- 前端或后端使用相同 URI、用户名、密码可以连接数据库。

