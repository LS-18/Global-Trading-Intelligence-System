# Trading Intelligence

A real-time, AI-powered trading intelligence platform built from five decoupled microservices.

```
┌─────────────┐    Redis Streams     ┌──────────────┐
│  ingestion  │ ──── ticks/bars ───► │  processing  │
│  (WS+REST)  │                      │  (indicators)│
└─────────────┘                      └──────┬───────┘
                                            │ signals:{sym}
                                            ▼
                                     ┌──────────────┐   HTTP   ┌─────────┐
                                     │     api      │ ◄──────► │  agent  │
                                     │  (FastAPI)   │          │  (LLM)  │
                                     └──────┬───────┘          └─────────┘
                                            │ REST + WebSocket
                                            ▼
                                     ┌──────────────┐
                                     │   frontend   │
                                     │ (React+Vite) │
                                     └──────────────┘
```

## Services

| Service      | Port | Description |
|-------------|------|-------------|
| `redis`     | 6379 | Stream broker and signal store |
| `ingestion` | —    | WebSocket + REST market data collector |
| `processing`| —    | Technical indicators + signal engine |
| `api`       | 8000 | FastAPI REST/WebSocket gateway |
| `agent`     | 8001 | LLM-powered trading assistant |
| `frontend`  | 80   | React dashboard (Vite + nginx) |

## Quickstart

### 1. Prerequisites

- [Docker Desktop](https://docs.docker.com/get-docker/) (includes Docker Compose v2)
- An LLM API key (OpenAI, Groq, or a local Ollama instance)

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set at minimum:

```
LLM_API_KEY=sk-your-key-here
```

For Ollama (local, free):
```
LLM_PROVIDER=ollama
LLM_MODEL=llama3
LLM_BASE_URL=http://host.docker.internal:11434/v1
LLM_API_KEY=ollama
```

### 3. Start the stack

```bash
docker compose up --build
```

Services start in dependency order: Redis → ingestion → processing → api + agent → frontend.

### 4. Open the dashboard

```
http://localhost
```

The API docs (Swagger UI) are at:
```
http://localhost:8000/docs
```

## Development (without Docker)

Each service runs independently. You need Redis running locally first:

```bash
docker run -p 6379:6379 redis:7.2-alpine
```

**Ingestion:**
```bash
cd ingestion
pip install -r requirements.txt
python src/main.py
```

**Processing:**
```bash
cd processing
pip install -r requirements.txt
python src/main.py
```

**API:**
```bash
cd api
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8000
```

**Agent:**
```bash
cd agent
pip install -r requirements.txt
uvicorn src.main:app --reload --port 8001
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

## Architecture Notes

### Data flow

1. **ingestion** connects to Binance WebSocket for real-time trades and polls REST for 1-min candles
2. Both are published to Redis streams (`ticks`, `bars`)
3. **processing** consumes `bars` via a Redis consumer group, runs EMA/RSI/Bollinger Bands/VWAP, and writes signal snapshots to `signals:{SYMBOL}` hashes and a `signal_events` stream
4. **api** reads hashes/streams on demand and pushes live updates to the browser via WebSocket
5. **agent** enriches every user question with the latest signal context before calling the LLM

### Adding a new symbol

Add it to `SYMBOLS` in `.env` (comma-separated). No code changes required.

### Swapping the LLM provider

Change `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` in `.env`. Any OpenAI-compatible endpoint works via `LLM_BASE_URL`.

### Indicators implemented

| Indicator | Location |
|-----------|----------|
| EMA (short + long) | `processing/src/indicators.py` |
| RSI (Wilder smoothing) | `processing/src/indicators.py` |
| Bollinger Bands | `processing/src/indicators.py` |
| VWAP | `processing/src/indicators.py` |
| ATR-based position sizing | `processing/src/risk.py` |
| Kelly criterion | `processing/src/risk.py` |

## Project Structure

```
trading-intelligence/
├── ingestion/          # Market data collector
│   ├── src/
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── publisher.py
│   │   └── feeds/
│   │       ├── websocket_feed.py
│   │       └── rest_feed.py
│   ├── requirements.txt
│   └── Dockerfile
├── processing/         # Signal engine
│   ├── src/
│   │   ├── main.py
│   │   ├── engine.py
│   │   ├── indicators.py
│   │   ├── risk.py
│   │   └── store.py
│   ├── requirements.txt
│   └── Dockerfile
├── api/                # FastAPI gateway
│   ├── src/
│   │   ├── main.py
│   │   ├── redis_client.py
│   │   └── routers/
│   │       ├── health.py
│   │       ├── signals.py
│   │       ├── market.py
│   │       └── agent.py
│   ├── requirements.txt
│   └── Dockerfile
├── agent/              # LLM trading assistant
│   ├── src/
│   │   ├── main.py
│   │   ├── llm.py
│   │   ├── redis_client.py
│   │   └── routers/
│   │       └── query.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/           # React dashboard
│   ├── src/
│   │   ├── main.tsx
│   │   ├── components/
│   │   │   ├── Dashboard.tsx
│   │   │   ├── SignalCard.tsx
│   │   │   └── AgentChat.tsx
│   │   ├── hooks/
│   │   │   └── useSignalsWS.ts
│   │   ├── store/
│   │   │   └── signals.ts
│   │   └── types/
│   │       └── index.ts
│   ├── package.json
│   ├── vite.config.ts
│   ├── nginx.conf
│   └── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```
