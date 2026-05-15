# 💹 FinChat — Personal Finance AI Assistant

A personal financial chatbot with live market data, multi-document portfolio analysis, and AI-powered Q&A. Built with Python/Flask, Claude Sonnet (Gemini Pro fallback), and Finnhub/Alpha Vantage for live pricing.

![Python](https://img.shields.io/badge/Python-3.11+-blue)
![Flask](https://img.shields.io/badge/Flask-3.0-green)
![Claude](https://img.shields.io/badge/AI-Claude%20Sonnet-orange)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

---

## Features

- **Multi-document ingestion** — Upload your Robinhood CSV exports, bank/CD/HYSA summaries, earnings reports, or any text/PDF. All documents are fed into the AI context automatically.
- **Live stock quotes** — Real-time prices via Finnhub, with Alpha Vantage as automatic fallback.
- **Company & market news** — Latest headlines for any ticker or the broader market.
- **AI with tool use** — Claude Sonnet autonomously decides when to fetch live data vs. answer from your documents. Gemini Pro activates if Claude is unavailable.
- **Responsive web UI** — Works on desktop and mobile browsers. Deployable as a public URL — no app store needed.
- **Conversation memory** — Full chat history sent with each request for multi-turn context.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, Flask 3 |
| AI (primary) | Anthropic Claude Sonnet (`claude-sonnet-4-20250514`) |
| AI (fallback) | Google Gemini Pro |
| Market data (primary) | Finnhub REST API |
| Market data (fallback) | Alpha Vantage REST API |
| PDF extraction | pdfplumber |
| Deployment | Railway / Render (Gunicorn) |

---

## Project Structure

```
finance-bot/
├── app.py               # Flask backend, AI logic, tool execution
├── templates/
│   └── index.html       # Single-page web UI
├── uploads/             # Uploaded portfolio documents (gitignored)
├── requirements.txt
├── Procfile             # For Railway/Render
├── railway.toml         # Railway config
├── .env.example         # Environment variable template
└── .gitignore
```

---

## Setup — Local

### 1. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/finance-bot.git
cd finance-bot
python -m venv .venv
# Windows:
.\.venv\Scripts\Activate.ps1
# Mac/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your API keys
```

Required:
- `ANTHROPIC_API_KEY` — [console.anthropic.com](https://console.anthropic.com)
- `FINNHUB_API_KEY` — [finnhub.io](https://finnhub.io) (free tier available)

Optional (fallbacks):
- `GEMINI_API_KEY` — [aistudio.google.com](https://aistudio.google.com)
- `ALPHA_VANTAGE_KEY` — [alphavantage.co](https://www.alphavantage.co)

### 3. Run

```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000)

---

## Setup — Deploy to Railway (free public URL)

1. Push your repo to GitHub (without `.env` — it's gitignored)
2. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub repo**
3. Select your repo
4. In Railway dashboard → **Variables**, add all keys from `.env.example`
5. Railway auto-detects the `Procfile` and deploys. Your public URL appears in the dashboard.

> **Render alternative**: Same process at [render.com](https://render.com) → New Web Service → connect repo → add environment variables.

---

## Usage

### Upload documents
Drag and drop or click the upload zone in the sidebar. Supported formats:
- `.txt` — bank summaries, CD/HYSA notes, manual portfolio notes
- `.csv` — Robinhood export (Account > Statements > Portfolio CSV)
- `.pdf` — brokerage statements, earnings reports, 10-Ks
- `.md` — markdown notes

### Ask questions
Example prompts:
- *"What is my AAPL position worth at today's price?"*
- *"Latest news on NVDA"*
- *"How much total interest will my CDs earn this year?"*
- *"Compare my portfolio return against the S&P 500 today"*
- *"What's happening in the broader market?"*

### Quick Quote
Use the sidebar widget to instantly look up any ticker without starting a chat.

---

## Architecture

```
User message
     │
     ▼
Flask /api/chat
     │
     ├── Load all uploaded documents → inject into system prompt
     │
     ▼
Claude Sonnet (with tools)
     │
     ├── get_stock_quote(ticker)      → Finnhub → Alpha Vantage fallback
     ├── get_company_news(ticker)     → Finnhub
     └── get_market_news()            → Finnhub
     │
     ▼ (if Claude unavailable)
Gemini Pro (no tools, context-only)
     │
     ▼
Response → browser
```

---

## Limitations & Disclaimers

- **Not financial advice.** This tool provides information only. Always consult a qualified financial advisor before making investment decisions.
- Robinhood does not have an official public API. Portfolio data must be exported manually (CSV) or typed as a text summary.
- Finnhub free tier has rate limits (60 calls/minute). For heavier use, consider a paid plan.
- Documents are stored on the server's local filesystem. On Railway/Render free tiers, the filesystem resets on redeploy — re-upload your documents after each deploy. For persistence, integrate cloud storage (S3, Azure Blob).

---

## Roadmap

- [ ] Persistent document storage (S3 / Azure Blob)
- [ ] Portfolio performance charts (Recharts / Chart.js)
- [ ] Scheduled daily price refresh via cron
- [ ] Multi-user support with authentication
- [ ] Export chat history as PDF

---

## License

MIT
