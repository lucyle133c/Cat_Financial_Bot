import os
import json
import re
import time
import requests
from pathlib import Path
from flask import Flask, request, jsonify, render_template, session
from werkzeug.utils import secure_filename
import anthropic

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-change-in-prod")

# ── Config ────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY  = os.environ.get("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY     = os.environ.get("GEMINI_API_KEY", "")
FINNHUB_API_KEY    = os.environ.get("FINNHUB_API_KEY", "")
ALPHA_VANTAGE_KEY  = os.environ.get("ALPHA_VANTAGE_KEY", "")

UPLOAD_FOLDER      = Path("uploads")
ALLOWED_EXTENSIONS = {"txt", "csv", "pdf", "md"}
MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # 10 MB

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
UPLOAD_FOLDER.mkdir(exist_ok=True)

anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None

# ── Document helpers ──────────────────────────────────────────────────────────

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def read_document(filepath: Path) -> str:
    """Read text from txt/csv/md; basic PDF text extraction."""
    suffix = filepath.suffix.lower()
    if suffix == ".pdf":
        try:
            import pdfplumber
            with pdfplumber.open(filepath) as pdf:
                return "\n".join(p.extract_text() or "" for p in pdf.pages)
        except ImportError:
            return f"[PDF: {filepath.name} — install pdfplumber to extract text]"
    else:
        return filepath.read_text(encoding="utf-8", errors="replace")


def build_document_context() -> str:
    """Load all uploaded files and return as a single context block."""
    docs = []
    for f in sorted(UPLOAD_FOLDER.iterdir()):
        if f.is_file() and allowed_file(f.name):
            content = read_document(f).strip()
            if content:
                docs.append(f"=== {f.name} ===\n{content}")
    if not docs:
        return ""
    return "\n\n".join(docs)


def list_uploaded_files():
    return [
        f.name for f in sorted(UPLOAD_FOLDER.iterdir())
        if f.is_file() and allowed_file(f.name)
    ]

# ── Financial data tools ──────────────────────────────────────────────────────

def get_stock_quote_finnhub(ticker: str) -> dict | None:
    if not FINNHUB_API_KEY:
        return None
    try:
        url = f"https://finnhub.io/api/v1/quote?symbol={ticker.upper()}&token={FINNHUB_API_KEY}"
        r = requests.get(url, timeout=5)
        data = r.json()
        if data.get("c") and data["c"] != 0:
            return {
                "ticker": ticker.upper(),
                "price": data["c"],
                "change": data["d"],
                "change_pct": data["dp"],
                "high": data["h"],
                "low": data["l"],
                "open": data["o"],
                "prev_close": data["pc"],
                "source": "Finnhub",
            }
    except Exception:
        pass
    return None


def get_stock_quote_alphavantage(ticker: str) -> dict | None:
    if not ALPHA_VANTAGE_KEY:
        return None
    try:
        url = (
            f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE"
            f"&symbol={ticker.upper()}&apikey={ALPHA_VANTAGE_KEY}"
        )
        r = requests.get(url, timeout=5)
        q = r.json().get("Global Quote", {})
        if q.get("05. price"):
            return {
                "ticker": ticker.upper(),
                "price": float(q["05. price"]),
                "change": float(q["09. change"]),
                "change_pct": float(q["10. change percent"].replace("%", "")),
                "high": float(q["03. high"]),
                "low": float(q["04. low"]),
                "open": float(q["02. open"]),
                "prev_close": float(q["08. previous close"]),
                "source": "Alpha Vantage",
            }
    except Exception:
        pass
    return None


def get_stock_quote(ticker: str) -> dict:
    result = get_stock_quote_finnhub(ticker)
    if result:
        return result
    result = get_stock_quote_alphavantage(ticker)
    if result:
        return result
    return {"error": f"Could not retrieve quote for {ticker}. Check the ticker or API keys."}


def get_company_news_finnhub(ticker: str) -> dict | None:
    if not FINNHUB_API_KEY:
        return None
    try:
        from datetime import date, timedelta
        today = date.today().isoformat()
        week_ago = (date.today() - timedelta(days=7)).isoformat()
        url = (
            f"https://finnhub.io/api/v1/company-news?symbol={ticker.upper()}"
            f"&from={week_ago}&to={today}&token={FINNHUB_API_KEY}"
        )
        r = requests.get(url, timeout=5)
        articles = r.json()
        if isinstance(articles, list) and articles:
            return {
                "ticker": ticker.upper(),
                "articles": [
                    {"headline": a.get("headline", ""), "summary": a.get("summary", ""), "url": a.get("url", "")}
                    for a in articles[:5]
                ],
                "source": "Finnhub",
            }
    except Exception:
        pass
    return None


def get_market_news_finnhub() -> dict | None:
    if not FINNHUB_API_KEY:
        return None
    try:
        url = f"https://finnhub.io/api/v1/news?category=general&token={FINNHUB_API_KEY}"
        r = requests.get(url, timeout=5)
        articles = r.json()
        if isinstance(articles, list) and articles:
            return {
                "articles": [
                    {"headline": a.get("headline", ""), "summary": a.get("summary", "")}
                    for a in articles[:5]
                ],
                "source": "Finnhub",
            }
    except Exception:
        pass
    return None


# Tool definitions for Claude
TOOLS = [
    {
        "name": "get_stock_quote",
        "description": (
            "Get the current stock price, change, and key stats for a ticker symbol. "
            "Use this whenever the user asks about a stock price, portfolio value, or market performance."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock ticker symbol e.g. AAPL, TSLA, VOO"}
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_company_news",
        "description": "Get the latest news headlines for a specific company/ticker from the past 7 days.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string", "description": "Stock ticker symbol"}
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "get_market_news",
        "description": "Get general financial market news headlines. Use when the user asks about market trends or general financial news.",
        "input_schema": {"type": "object", "properties": {}},
    },
]


def execute_tool(name: str, tool_input: dict) -> str:
    if name == "get_stock_quote":
        result = get_stock_quote(tool_input["ticker"])
    elif name == "get_company_news":
        result = get_company_news_finnhub(tool_input["ticker"]) or {"error": "No news found"}
    elif name == "get_market_news":
        result = get_market_news_finnhub() or {"error": "No market news available"}
    else:
        result = {"error": f"Unknown tool: {name}"}
    return json.dumps(result)

# ── AI helpers ────────────────────────────────────────────────────────────────

def build_system_prompt(doc_context: str) -> str:
    base = (
        "You are a knowledgeable personal financial assistant. "
        "You help the user understand their portfolio, track live stock prices, "
        "and stay informed about market news. "
        "Be concise, clear, and actionable. "
        "When discussing portfolio performance, always fetch live prices for any tickers mentioned. "
        "Format numbers clearly (e.g. $1,234.56, +2.3%). "
        "Never give legally binding investment advice — always note you're providing information, not advice."
    )
    if doc_context:
        base += f"\n\n## User's Financial Documents\n{doc_context}"
    return base


def call_claude(messages: list, system: str) -> str:
    """Call Claude Sonnet with tool loop. Returns final text response."""
    working_messages = list(messages)

    for _ in range(5):  # max tool-call rounds
        response = anthropic_client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=system,
            tools=TOOLS,
            messages=working_messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text"):
                    return block.text
            return ""

        if response.stop_reason == "tool_use":
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    result_str = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_str,
                    })

            working_messages.append({"role": "assistant", "content": response.content})
            working_messages.append({"role": "user", "content": tool_results})
        else:
            break

    return "I wasn't able to complete that request. Please try again."


def call_gemini(messages: list, system: str) -> str:
    """Gemini Pro fallback — simple, no tool use."""
    if not GEMINI_API_KEY:
        return "Both Claude and Gemini are unavailable. Please check your API keys."
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-pro:generateContent?key={GEMINI_API_KEY}"
        # Build a single prompt from system + history
        full_prompt = system + "\n\n"
        for m in messages:
            role = "User" if m["role"] == "user" else "Assistant"
            content = m["content"] if isinstance(m["content"], str) else str(m["content"])
            full_prompt += f"{role}: {content}\n"

        payload = {"contents": [{"parts": [{"text": full_prompt}]}]}
        r = requests.post(url, json=payload, timeout=15)
        data = r.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as e:
        return f"Gemini fallback also failed: {e}"


def get_ai_response(messages: list, doc_context: str) -> tuple[str, str]:
    """Returns (response_text, model_used)."""
    system = build_system_prompt(doc_context)
    if anthropic_client:
        try:
            return call_claude(messages, system), "Claude Sonnet"
        except Exception as e:
            print(f"Claude failed: {e}, falling back to Gemini")
    return call_gemini(messages, system), "Gemini Pro (fallback)"

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    user_message = data.get("message", "").strip()
    history = data.get("history", [])  # [{role, content}]

    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    doc_context = build_document_context()
    messages = history + [{"role": "user", "content": user_message}]

    response_text, model_used = get_ai_response(messages, doc_context)
    return jsonify({"response": response_text, "model": model_used})


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": f"File type not allowed. Supported: {', '.join(ALLOWED_EXTENSIONS)}"}), 400

    filename = secure_filename(file.filename)
    filepath = UPLOAD_FOLDER / filename
    file.save(str(filepath))
    return jsonify({"success": True, "filename": filename, "files": list_uploaded_files()})


@app.route("/api/files", methods=["GET"])
def files():
    return jsonify({"files": list_uploaded_files()})


@app.route("/api/files/<filename>", methods=["DELETE"])
def delete_file(filename):
    filepath = UPLOAD_FOLDER / secure_filename(filename)
    if filepath.exists():
        filepath.unlink()
    return jsonify({"success": True, "files": list_uploaded_files()})


@app.route("/api/quote/<ticker>", methods=["GET"])
def quote(ticker):
    return jsonify(get_stock_quote(ticker))


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
