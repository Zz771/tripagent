# HelloAgents 智能旅行助手

基于 HelloAgents 框架构建的智能旅行规划助手，集成高德地图 MCP 服务，支持酒店、航班查询与个性化行程生成。

## 技术栈

**后端**：HelloAgents + FastAPI + Python 3.10+

**前端**：Vue 3 + TypeScript + Vite + Ant Design Vue

## 快速开始

### 前提条件

- Python 3.10+
- Node.js 16+
- 高德地图 API Key（Web 服务 API + JS API）
- LLM API Key（DeepSeek / OpenAI 等）

### 后端

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入各项 API Key

# 启动服务（默认端口 8001）
python run.py
```

### 前端

```bash
cd frontend

# 安装依赖
npm install

# 配置环境变量
cp .env.example .env
# 编辑 .env，填入高德地图 Web Key 和 JS Key

# 启动开发服务器（默认端口 5173）
npm run dev
```

打开浏览器访问 `http://localhost:5173`

## 环境变量说明

### backend/.env

| 变量 | 说明 |
|------|------|
| `LLM_MODEL_ID` | 模型名称，如 `deepseek-chat` |
| `LLM_API_KEY` | LLM 服务 API Key |
| `LLM_BASE_URL` | LLM 服务地址 |
| `AMAP_API_KEY` | 高德地图 Web 服务 API Key |
| `ROLLINGGO_API_KEY` | RollingGo MCP API Key（酒店+航班） |
| `QDRANT_URL` / `QDRANT_API_KEY` | Qdrant 向量数据库（可选） |
| `NEO4J_URI` / `NEO4J_PASSWORD` | Neo4j 图数据库（可选） |
| `EMBED_API_KEY` | 文本嵌入 API Key（可选） |

### frontend/.env

| 变量 | 说明 |
|------|------|
| `VITE_AMAP_WEB_KEY` | 高德地图 Web 服务 API Key |
| `VITE_AMAP_WEB_JS_KEY` | 高德地图 JS API Key |

## API 文档

启动后端后访问 `http://localhost:8001/docs`

## 开源协议

CC BY-NC-SA 4.0
