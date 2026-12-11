"""
授業用 株式投資シミュレーター（現実株価連動版 / Streamlit + yfinance）
- 東証の全上場企業（約4,000社）の実際の株価（約15〜20分遅れ）とチャートに自動連動
- 企業名（名称）検索 ＆ 4桁証券コード検索 ＆ 主要銘柄プリセットに対応
- ワンクリック「最新株価に更新」ボタン ＆ お気に入り（ウォッチリスト）機能搭載
- 初期資金 5,000,000円（500万円）、運用期間 3ヶ月（90日間）の自由売買
- 班の作成時の数字4桁暗証番号設定 ＆ 班切り替え・削除時のロック認証機能
- クラス内ランキング ＆ 教員用管理メニュー（一括ZIPバックアップ・復元・暗証番号確認）搭載
- 日本標準時（JST / UTC+9）完全対応版
"""
import hashlib
import io
import json
import re
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

# ==============================================================================
# ページ設定・定数
# ==============================================================================
st.set_page_config(
    page_title="授業用 株式投資シミュレーター（現実株価連動版）",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

JST = timezone(timedelta(hours=9))
INITIAL_CASH = 5_000_000
DEFAULT_DAYS = 90
DATA_DIR = Path("sim_data")
TEACHER_CONFIG_PATH = DATA_DIR / "_teacher_config.json"


def now_jst() -> datetime:
    """日本標準時（JST）の現在日時を返す"""
    return datetime.now(JST)


def today_jst() -> date:
    """日本標準時（JST）の今日の日付を返す"""
    return now_jst().date()


# チャート右上のツールバーをシンプルにし、誤操作を防ぐ設定
PLOTLY_CONFIG = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
}

# プルダウンからすぐ選べる主要銘柄プリセット
PRESET_STOCKS = {
    "7203": "トヨタ自動車",
    "7267": "本田技研工業（ホンダ）",
    "6758": "ソニーグループ",
    "7974": "任天堂",
    "6501": "日立製作所",
    "6861": "キーエンス",
    "8035": "東京エレクトロン",
    "6752": "パナソニックHD",
    "9984": "ソフトバンクグループ",
    "9432": "日本電信電話（NTT）",
    "9433": "KDDI",
    "4661": "オリエンタルランド",
    "9983": "ファーストリテイリング（ユニクロ）",
    "3382": "セブン＆アイ・ホールディングス",
    "8267": "イオン",
    "2702": "日本マクドナルドHD",
    "6098": "リクルートホールディングス",
    "2802": "味の素",
    "2502": "アサヒグループHD",
    "4452": "花王",
    "8306": "三菱UFJフィナンシャルG",
    "8316": "三井住友フィナンシャルG",
    "8058": "三菱商事",
    "8001": "伊藤忠商事",
    "4502": "武田薬品工業",
    "4568": "第一三共",
    "9020": "JR東日本",
    "9201": "日本航空（JAL）",
    "9501": "東京電力HD",
}

# 米国株（NYSE / NASDAQ）主要銘柄プリセット
US_PRESET_STOCKS = {
    "AAPL": "Apple（アップル）",
    "NVDA": "NVIDIA（エヌビディア）",
    "MSFT": "Microsoft（マイクロソフト）",
    "AMZN": "Amazon.com（アマゾン）",
    "GOOGL": "Alphabet / Google（グーグル）",
    "META": "Meta Platforms（メタ）",
    "TSLA": "Tesla（テスラ）",
    "NFLX": "Netflix（ネットフリックス）",
    "KO": "Coca-Cola（コカ・コーラ）",
    "MCD": "McDonald's（マクドナルド）",
    "DIS": "Walt Disney（ディズニー）",
    "NKE": "NIKE（ナイキ）",
    "SBUX": "Starbucks（スターバックス）",
    "COST": "Costco（コストコ）",
    "AMD": "AMD（アドバンスト・マイクロ・デバイセズ）",
    "INTC": "Intel（インテル）",
    "V": "Visa（ビザ）",
    "JPM": "JPMorgan Chase（JPモルガン）",
}

# 米国株の検索・名称解決用辞書
US_STOCK_NAMES = {
    **US_PRESET_STOCKS,
    "WMT": "Walmart（ウォルマート）",
    "PG": "Procter & Gamble（P&G）",
    "JNJ": "Johnson & Johnson（J&J）",
    "BA": "Boeing（ボーイング）",
    "CRM": "Salesforce（セールスフォース）",
    "ORCL": "Oracle（オラクル）",
    "ADBE": "Adobe（アドビ）",
    "QCOM": "Qualcomm（クアルコム）",
    "UBER": "Uber Technologies（ウーバー）",
    "PYPL": "PayPal（ペイパル）",
    "SPOT": "Spotify（スポティファイ）",
    "BRK-B": "Berkshire Hathaway（バークシャー）",
}

# 企業名検索・コード直接入力時に即座に日本語名を表示するための拡張辞書
JP_STOCK_NAMES = {
    **PRESET_STOCKS,
    "7201": "日産自動車",
    "7269": "スズキ",
    "7270": "SUBARU",
    "7261": "マツダ",
    "6902": "デンソー",
    "5108": "ブリヂストン",
    "6954": "ファナック",
    "6702": "富士通",
    "6701": "日本電気（NEC）",
    "6503": "三菱電機",
    "6762": "TDK",
    "6981": "村田製作所",
    "6857": "アドバンテスト",
    "6920": "レーザーテック",
    "6146": "ディスコ",
    "6723": "ルネサスエレクトロニクス",
    "6594": "ニデック",
    "6971": "京セラ",
    "7751": "キヤノン",
    "4901": "富士フイルムHD",
    "7741": "HOYA",
    "9434": "ソフトバンク",
    "4755": "楽天グループ",
    "9684": "スクウェア・エニックスHD",
    "4385": "メルカリ",
    "4689": "LINEヤフー",
    "9613": "NTTデータグループ",
    "4307": "野村総合研究所",
    "9766": "コナミグループ",
    "9697": "カプコン",
    "7832": "バンダイナムコHD",
    "9602": "東宝",
    "4751": "サイバーエージェント",
    "8136": "サンリオ",
    "7936": "アシックス",
    "7532": "パン・パシフィックHD（ドンキ）",
    "3099": "三越伊勢丹HD",
    "9843": "ニトリHD",
    "7453": "良品計画（無印良品）",
    "3092": "ZOZO",
    "7550": "ゼンショーHD（すき家）",
    "9861": "吉野家ホールディングス",
    "3563": "FOOD & LIFE COMPANIES（スシロー）",
    "2503": "キリンHD",
    "4911": "資生堂",
    "2914": "日本たばこ産業（JT）",
    "2269": "明治ホールディングス",
    "2801": "キッコーマン",
    "2897": "日清食品HD",
    "8411": "みずほフィナンシャルG",
    "8604": "野村ホールディングス",
    "8766": "東京海上HD",
    "8591": "オリックス",
    "8031": "三井物産",
    "8053": "住友商事",
    "8002": "丸紅",
    "4503": "アステラス製薬",
    "4519": "中外製薬",
    "4543": "テルモ",
    "4063": "信越化学工業",
    "5401": "日本製鉄",
    "1925": "大和ハウス工業",
    "1928": "積水ハウス",
    "8801": "三井不動産",
    "8802": "三菱地所",
    "6301": "小松製作所（コマツ）",
    "6367": "ダイキン工業",
    "7011": "三菱重工業",
    "7012": "川崎重工業",
    "7013": "IHI",
    "9021": "JR西日本",
    "9022": "JR東海",
    "9202": "ANAホールディングス",
    "9101": "日本郵船",
    "9104": "商船三井",
    "9064": "ヤマトHD",
    "9531": "東京ガス",
    "5020": "ENEOSホールディングス",
}


def is_us_stock(code: str) -> bool:
    """銘柄コードが米国株ティッカー（英字のみ）かどうかを判定する"""
    clean = code.strip().upper().replace(".T", "")
    return bool(re.fullmatch(r"[A-Z]{1,5}(?:-[A-Z]{1,2})?", clean))


# ==============================================================================
# 企業名取得・名称検索・データ永続化ヘルパー
# ==============================================================================
@st.cache_data(ttl=86400, show_spinner=False)
def resolve_japanese_company_name(code: str) -> str:
    """証券コード／ティッカーから企業名を取得する（日本株・米国株両対応）"""
    clean_code = code.strip().upper().replace(".T", "")
    if clean_code in JP_STOCK_NAMES:
        return JP_STOCK_NAMES[clean_code]
    if clean_code in US_STOCK_NAMES:
        return US_STOCK_NAMES[clean_code]

    if is_us_stock(clean_code):
        try:
            info = yf.Ticker(clean_code).info
            short_name = info.get("shortName") or info.get("longName")
            if short_name:
                return f"{short_name}"
        except Exception:
            pass
        return f"米国株 ({clean_code})"

    try:
        url = f"https://finance.yahoo.co.jp/quote/{clean_code}.T"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        match = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
        if match:
            title_text = match.group(1).strip()
            name_part = re.split(r"【|\[|：", title_text)[0].strip()
            name_part = name_part.replace("(株)", "").replace("（株）", "").strip()
            if name_part and "Yahoo" not in name_part and "見つかりません" not in name_part:
                return name_part
    except Exception:
        pass

    return f"東証銘柄 ({clean_code})"


@st.cache_data(ttl=86400, show_spinner=False)
def search_japanese_stocks(query: str, market_filter: str = "ALL") -> list[tuple[str, str]]:
    """企業名（一部でも可）から日本株・米国株を検索し、(コード, 企業名) のリストを返す"""
    q = query.strip()
    if not q:
        return []

    results: list[tuple[str, str]] = []
    seen_codes: set[str] = set()
    q_lower = q.lower()

    # 1. 米国株辞書から部分一致検索
    if market_filter in ("ALL", "US"):
        for code, name in US_STOCK_NAMES.items():
            if q_lower in name.lower() or q_lower == code.lower():
                results.append((code, name))
                seen_codes.add(code)

    # 2. 日本株辞書から部分一致検索
    if market_filter in ("ALL", "JP"):
        for code, name in JP_STOCK_NAMES.items():
            if q_lower in name.lower() or q_lower == code.lower():
                results.append((code, name))
                seen_codes.add(code)

    # 3. 日本株モード時はYahoo!ファイナンス日本版の検索結果も補完
    if market_filter in ("ALL", "JP"):
        try:
            encoded_q = urllib.parse.quote(q)
            url = f"https://finance.yahoo.co.jp/search/?query={encoded_q}"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
            with urllib.request.urlopen(req, timeout=4.0) as resp:
                html = resp.read().decode("utf-8", errors="ignore")

            found_codes = re.findall(r"/quote/([0-9A-Za-z]{4})\.T", html)
            for raw_c in found_codes:
                c = raw_c.upper()
                if c not in seen_codes:
                    seen_codes.add(c)
                    comp_name = resolve_japanese_company_name(c)
                    results.append((c, comp_name))
                    if len(results) >= 12:
                        break
        except Exception:
            pass

    return results


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_account_id(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return cleaned or "default_group"


def make_auth_token(identifier: str, secret: str) -> str:
    """ページ更新後もログイン状態を安全に維持するための検証トークンを生成する"""
    raw = f"classroom_stock_sim_auth_v1:{identifier}:{secret}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def get_account_path(account_id: str) -> Path:
    ensure_data_dir()
    return DATA_DIR / f"{account_id}.json"


def list_existing_accounts() -> list[str]:
    ensure_data_dir()
    files = sorted(DATA_DIR.glob("*.json"))
    names = [f.stem for f in files if not f.stem.startswith("_")]
    return names if names else ["1年A組_1班"]


def load_teacher_password() -> str:
    """教員用管理メニューのパスワードを取得する（未設定時は空文字）"""
    ensure_data_dir()
    if TEACHER_CONFIG_PATH.exists():
        try:
            with open(TEACHER_CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            return str(cfg.get("password", "")).strip()
        except Exception:
            pass
    return ""


def save_teacher_password(password: str) -> None:
    """教員用管理メニューのパスワードを保存する"""
    ensure_data_dir()
    with open(TEACHER_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"password": password.strip()}, f, ensure_ascii=False, indent=2)


def build_all_accounts_zip() -> tuple[bytes, int]:
    """登録されている全班のJSONデータを1つのZIPファイルにまとめる"""
    ensure_data_dir()
    buf = io.BytesIO()
    count = 0
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for json_file in sorted(DATA_DIR.glob("*.json")):
            if json_file.stem.startswith("_"):
                continue
            zf.write(json_file, arcname=json_file.name)
            count += 1
    return buf.getvalue(), count


def restore_all_accounts_from_zip(zip_bytes: bytes) -> int:
    """ZIPファイル内の全班JSONデータを一括復元し、復元した班数を返す"""
    ensure_data_dir()
    restored_count = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes), mode="r") as zf:
        for info in zf.infolist():
            if info.is_dir() or not info.filename.lower().endswith(".json"):
                continue
            base_stem = Path(info.filename).stem
            if base_stem.startswith("_"):
                continue
            raw_bytes = zf.read(info.filename)
            parsed = json.loads(raw_bytes.decode("utf-8"))
            if isinstance(parsed, dict) and "cash" in parsed and "portfolio" in parsed:
                acc_id = sanitize_account_id(base_stem)
                save_account_data(acc_id, parsed)
                restored_count += 1
    return restored_count


def create_default_account_data(display_name: str, pin: str = "") -> dict:
    today_d = today_jst()
    today_str = today_d.isoformat()
    end_str = (today_d + timedelta(days=DEFAULT_DAYS)).isoformat()
    return {
        "display_name": display_name,
        "pin": pin,
        "initial_cash": INITIAL_CASH,
        "cash": INITIAL_CASH,
        "start_date": today_str,
        "end_date": end_str,
        "favorites": [],
        "portfolio": {},
        "transactions": [],
        "history": [
            {"date": today_str, "total_asset": INITIAL_CASH, "cash": INITIAL_CASH, "stock_value": 0}
        ],
    }


def load_account_data(account_id: str) -> dict:
    path = get_account_path(account_id)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "cash" in data:
                if "favorites" not in data or not isinstance(data["favorites"], list):
                    data["favorites"] = []
                return data
        except Exception:
            pass
    default_data = create_default_account_data(account_id, pin="")
    save_account_data(account_id, default_data)
    return default_data


def save_account_data(account_id: str, data: dict) -> None:
    path = get_account_path(account_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def delete_account_data(account_id: str) -> None:
    path = get_account_path(account_id)
    if path.exists():
        path.unlink()


# ==============================================================================
# 現実株価・為替レート・チャートデータ取得（yfinance）
# ==============================================================================
@st.cache_data(ttl=120, show_spinner=False)
def fetch_usdjpy_rate() -> float:
    """現在のドル円為替レート（USD/JPY）を取得する"""
    try:
        df = yf.Ticker("USDJPY=X").history(period="5d", interval="1d", auto_adjust=False)
        if df is not None and not df.empty:
            df = df.dropna(subset=["Close"])
            if not df.empty:
                rate = float(df["Close"].iloc[-1])
                if rate > 50.0:
                    return rate
    except Exception:
        pass
    return 150.0


@st.cache_data(ttl=120, show_spinner=False)
def fetch_stock_data(code: str, period: str = "3mo", interval: str = "1d") -> dict:
    """東証銘柄(.T)または米国株の最新株価と過去の価格履歴を取得する"""
    clean_code = code.strip().upper().replace(".T", "")
    us_flag = is_us_stock(clean_code)
    ticker_symbol = clean_code if us_flag else f"{clean_code}.T"
    currency = "USD" if us_flag else "JPY"
    company_name = resolve_japanese_company_name(clean_code)

    try:
        ticker = yf.Ticker(ticker_symbol)
        df = ticker.history(period=period, interval=interval, auto_adjust=False)

        if df is None or df.empty:
            df = ticker.history(period="5d", interval="1d", auto_adjust=False)

        if df is None or df.empty:
            return {"ok": False, "error": f"銘柄コード「{clean_code}」の株価データが見つかりませんでした。"}

        df = df.dropna(subset=["Close"])
        if df.empty:
            return {"ok": False, "error": f"銘柄コード「{clean_code}」の有効な終値データがありません。"}

        current_price = float(df["Close"].iloc[-1])
        prev_price = float(df["Close"].iloc[-2]) if len(df) >= 2 else float(df["Open"].iloc[-1])
        open_price = float(df["Open"].iloc[-1])
        high_price = float(df["High"].iloc[-1])
        low_price = float(df["Low"].iloc[-1])

        diff = current_price - prev_price
        diff_pct = (diff / prev_price * 100.0) if prev_price > 0 else 0.0

        return {
            "ok": True,
            "code": clean_code,
            "name": company_name,
            "is_us": us_flag,
            "currency": currency,
            "price": current_price,
            "prev_price": prev_price,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "diff": diff,
            "diff_pct": diff_pct,
            "df": df,
        }
    except Exception as e:
        return {"ok": False, "error": f"株価取得中にエラーが発生しました: {e}"}


@st.cache_data(ttl=180, show_spinner=False)
def fetch_latest_prices_batch(codes: tuple[str, ...]) -> dict[str, float]:
    """保有銘柄の最新株価をまとめて取得する（米国株は現在のドル円レートで自動円換算）"""
    prices: dict[str, float] = {}
    usdjpy = fetch_usdjpy_rate() if any(is_us_stock(c) for c in codes) else 150.0
    for code in codes:
        res = fetch_stock_data(code, period="5d", interval="1d")
        if res.get("ok"):
            raw_p = float(res["price"])
            prices[code] = (raw_p * usdjpy) if res.get("is_us") else raw_p
    return prices


# ==============================================================================
# チャート描画（Plotly）
# ==============================================================================
def build_candlestick_chart(
    df: pd.DataFrame,
    title_label: str,
    currency: str = "JPY",
    avg_buy_price: float | None = None,
) -> go.Figure:
    plot_df = df.copy()
    plot_df["MA5"] = plot_df["Close"].rolling(window=5).mean()
    plot_df["MA20"] = plot_df["Close"].rolling(window=20).mean()

    x_labels = [
        idx.strftime("%m/%d %H:%M") if getattr(idx, "hour", 0) != 0 or getattr(idx, "minute", 0) != 0 else idx.strftime("%Y/%m/%d")
        for idx in plot_df.index
    ]

    fig = go.Figure()

    fig.add_trace(
        go.Candlestick(
            x=x_labels,
            open=plot_df["Open"],
            high=plot_df["High"],
            low=plot_df["Low"],
            close=plot_df["Close"],
            name="株価",
            increasing_line_color="#10b981",
            decreasing_line_color="#ef4444",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=plot_df["MA5"],
            mode="lines",
            name="MA5(短期)",
            line=dict(color="#f59e0b", width=1.6),
        )
    )

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=plot_df["MA20"],
            mode="lines",
            name="MA20(中期)",
            line=dict(color="#8b5cf6", width=1.6, dash="dot"),
        )
    )

    # 保有中の銘柄であれば、平均取得単価（買値）の水平ラインを表示
    if avg_buy_price is not None and avg_buy_price > 0:
        buy_label = (
            f"平均買値目安: ${avg_buy_price:,.2f}"
            if currency == "USD"
            else f"平均取得単価(買値): ¥{avg_buy_price:,.1f}"
        )
        fig.add_hline(
            y=avg_buy_price,
            line_dash="dash",
            line_color="#0284c7",
            line_width=2,
            annotation_text=buy_label,
            annotation_position="bottom left",
            annotation_font=dict(color="#0369a1", size=12),
            annotation_bgcolor="rgba(240, 249, 255, 0.88)",
        )

    y_axis_cfg = (
        dict(tickprefix="$", tickformat=",.2f", title="株価 (USD $)")
        if currency == "USD"
        else dict(tickformat=",", title="株価 (円)")
    )

    fig.update_layout(
        title=dict(text=title_label, font=dict(size=15), x=0, xanchor="left", y=0.98, yanchor="top"),
        xaxis_rangeslider_visible=False,
        height=440,
        margin=dict(l=10, r=10, t=85, b=35),
        # 凡例をグラフ枠のすぐ上（左寄せ）に配置し、右上のズーム機能とも下の日付ラベルとも重ならないように分離
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        yaxis=y_axis_cfg,
        hovermode="x unified",
    )
    return fig


def build_asset_history_chart(history: list[dict], initial_cash: int) -> go.Figure:
    hist_df = pd.DataFrame(history)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=hist_df["date"],
            y=hist_df["total_asset"],
            mode="lines+markers",
            name="総資産",
            line=dict(color="#2563eb", width=3),
            fill="tozeroy",
            fillcolor="rgba(37, 99, 235, 0.1)",
        )
    )
    fig.add_hline(
        y=initial_cash,
        line_dash="dash",
        line_color="#94a3b8",
        annotation_text="初期資金 (500万円)",
        annotation_position="top left",
    )
    fig.update_layout(
        title="総資産の推移",
        height=340,
        margin=dict(l=10, r=10, t=45, b=10),
        yaxis=dict(tickformat=",", title="金額 (円)"),
        hovermode="x unified",
    )
    return fig


def build_portfolio_donut_chart(cash: float, held_items: list[dict], total_asset: float) -> go.Figure:
    """現金と保有銘柄の資産構成比率を示すドーナツ円グラフを作成する"""
    labels = ["現金（買付余力）"]
    values = [max(0, round(cash))]
    palette = [
        "#94a3b8",  # 現金: グレー
        "#2563eb",  # ブルー
        "#10b981",  # エメラルド
        "#f59e0b",  # アンバー
        "#8b5cf6",  # パープル
        "#ec4899",  # ピンク
        "#06b6d4",  # シアン
        "#f97316",  # オレンジ
        "#14b8a6",  # ティール
        "#6366f1",  # インディゴ
    ]

    for item in sorted(held_items, key=lambda x: x["eval_val"], reverse=True):
        labels.append(f"{item['name']} ({item['code']})")
        values.append(max(0, round(item["eval_val"])))

    colors = [palette[i % len(palette)] for i in range(len(labels))]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hole=0.55,
                marker=dict(colors=colors, line=dict(color="#ffffff", width=2)),
                textinfo="percent",
                textposition="inside",
                hovertemplate="%{label}<br>金額: ¥%{value:,}<br>構成比: %{percent}<extra></extra>",
                sort=False,
            )
        ]
    )
    fig.update_layout(
        title="資産構成割合（分散投資チェック）",
        height=340,
        margin=dict(l=10, r=10, t=45, b=10),
        legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
        annotations=[
            dict(
                text=f"総資産<br><b>¥{round(total_asset):,}</b>",
                x=0.5,
                y=0.5,
                font_size=13,
                showarrow=False,
            )
        ],
    )
    return fig


def compute_class_ranking() -> pd.DataFrame:
    """全班の最新株価に基づく総資産・損益率を計算し、順位付きDataFrameを返す"""
    account_ids = list_existing_accounts()
    accounts_data: list[dict] = []
    all_codes: set[str] = set()

    for acc_id in account_ids:
        acc_data = load_account_data(acc_id)
        accounts_data.append(acc_data)
        for code, pos in acc_data.get("portfolio", {}).items():
            if pos.get("shares", 0) > 0:
                all_codes.add(code)

    latest_prices = fetch_latest_prices_batch(tuple(sorted(all_codes))) if all_codes else {}

    records = []
    for acc_data in accounts_data:
        cash_val = float(acc_data.get("cash", INITIAL_CASH))
        init_val = float(acc_data.get("initial_cash", INITIAL_CASH))
        port = acc_data.get("portfolio", {})

        stock_val = 0.0
        held_cnt = 0
        for code, pos in port.items():
            shares = int(pos.get("shares", 0))
            if shares > 0:
                cur_p = float(latest_prices.get(code, pos.get("avg_price", 0.0)))
                stock_val += cur_p * shares
                held_cnt += 1

        total_val = cash_val + stock_val
        pl_val = total_val - init_val
        pl_pct = (pl_val / init_val * 100.0) if init_val > 0 else 0.0
        tx_cnt = len(acc_data.get("transactions", []))

        records.append(
            {
                "display_name": acc_data.get("display_name", "名称未設定"),
                "total_asset": round(total_val),
                "cash": round(cash_val),
                "stock_value": round(stock_val),
                "profit_loss": round(pl_val),
                "profit_rate": pl_pct,
                "holdings_count": held_cnt,
                "tx_count": tx_cnt,
            }
        )

    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)
    df = df.sort_values(by=["total_asset", "tx_count"], ascending=[False, False]).reset_index(drop=True)
    df["rank_num"] = df["total_asset"].rank(ascending=False, method="min").astype(int)
    return df


def build_ranking_bar_chart(rank_df: pd.DataFrame) -> go.Figure:
    """全班の総資産を比較する横棒グラフを作成する"""
    plot_df = rank_df.iloc[::-1].copy()
    colors = [
        "#10b981" if pl > 0 else ("#ef4444" if pl < 0 else "#3b82f6")
        for pl in plot_df["profit_loss"]
    ]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=plot_df["total_asset"],
            y=plot_df["display_name"],
            orientation="h",
            marker_color=colors,
            text=[f"¥{v:,} ({r:+.2f}%)" for v, r in zip(plot_df["total_asset"], plot_df["profit_rate"])],
            textposition="auto",
        )
    )
    fig.add_vline(
        x=INITIAL_CASH,
        line_dash="dash",
        line_color="#64748b",
        annotation_text="初期資金 (500万円)",
        annotation_position="top right",
    )
    chart_height = max(280, len(plot_df) * 48 + 90)
    fig.update_layout(
        title="クラス内 総資産比較グラフ",
        height=chart_height,
        margin=dict(l=10, r=20, t=45, b=10),
        xaxis=dict(tickformat=",", title="総資産 (円)"),
        yaxis=dict(title=""),
    )
    return fig


def render_ranking_section(current_display_name: str = "") -> None:
    """クラス内ランキングUIを描画する"""
    r_head1, r_head2 = st.columns([3.0, 1.0])
    with r_head1:
        st.subheader("🏆 クラス内 運用成績ランキング")
        st.caption("全班の最新現実株価をもとに総資産をリアルタイム集計しています（※保有銘柄の中身は非公開です）。")
    with r_head2:
        if st.button("🔄 ランキングを最新化", key="refresh_ranking_btn", use_container_width=True):
            fetch_stock_data.clear()
            fetch_latest_prices_batch.clear()
            fetch_usdjpy_rate.clear()
            st.toast("最新株価でランキングを再集計しました！", icon="🏆")
            st.rerun()

    with st.spinner("全班の最新資産を集計中..."):
        rank_df = compute_class_ranking()

    if rank_df.empty:
        st.info("まだ班のデータがありません。")
        return

    # 上位3班の表彰台カード
    top_n = min(3, len(rank_df))
    medals = ["🥇 1位", "🥈 2位", "🥉 3位"]
    podium_cols = st.columns(top_n)
    for idx in range(top_n):
        row = rank_df.iloc[idx]
        medal_label = medals[row["rank_num"] - 1] if row["rank_num"] <= 3 else f"{row['rank_num']}位"
        with podium_cols[idx]:
            st.metric(
                label=f"{medal_label}：{row['display_name']}",
                value=f"¥{row['total_asset']:,}",
                delta=f"{row['profit_loss']:+,}円 ({row['profit_rate']:+.2f}%)",
            )

    st.divider()

    # 順位一覧テーブル
    display_rows = []
    for _, row in rank_df.iterrows():
        r_num = int(row["rank_num"])
        rank_str = "🥇 1位" if r_num == 1 else ("🥈 2位" if r_num == 2 else ("🥉 3位" if r_num == 3 else f"{r_num}位"))
        name_label = (
            f"👉 {row['display_name']}（自班）"
            if current_display_name and row["display_name"] == current_display_name
            else row["display_name"]
        )
        display_rows.append(
            {
                "順位": rank_str,
                "クラス・班名": name_label,
                "総資産": f"¥{row['total_asset']:,}",
                "通算損益": f"{row['profit_loss']:+,}円",
                "通算損益率": f"{row['profit_rate']:+.2f}%",
                "保有銘柄数": f"{int(row['holdings_count'])}銘柄",
                "取引回数": f"{int(row['tx_count'])}回",
            }
        )

    st.dataframe(pd.DataFrame(display_rows), use_container_width=True, hide_index=True)

    # 比較棒グラフ
    if len(rank_df) >= 2:
        st.plotly_chart(build_ranking_bar_chart(rank_df), use_container_width=True, config=PLOTLY_CONFIG)


# ==============================================================================
# メインアプリケーション
# ==============================================================================
def main() -> None:
    if "unlocked_accounts" not in st.session_state:
        st.session_state.unlocked_accounts = set()

    # --------------------------------------------------------------------------
    # サイドバー：生徒・班アカウント管理 ＆ パスワードロック ＆ バックアップ
    # --------------------------------------------------------------------------
    with st.sidebar:
        st.header("🏫 授業アカウント・設定")

        existing_accounts = list_existing_accounts()
        qp_acc = str(st.query_params.get("acc", "")).strip()

        if "current_account_id" not in st.session_state:
            if qp_acc and qp_acc in existing_accounts:
                st.session_state.current_account_id = qp_acc
            else:
                st.session_state.current_account_id = existing_accounts[0]
        elif st.session_state.current_account_id not in existing_accounts:
            st.session_state.current_account_id = existing_accounts[0]

        team_filter = st.text_input(
            f"🔍 チームを検索（全{len(existing_accounts)}チーム）",
            placeholder="例: 1年A組、3班、チーム名の一部",
            key="sidebar_team_filter",
        ).strip()

        if team_filter:
            filtered_accounts = [
                acc for acc in existing_accounts if team_filter.lower() in acc.lower()
            ]
            if not filtered_accounts:
                st.caption("⚠️ 一致するチームが見つかりません。")
                filtered_accounts = existing_accounts
            elif st.session_state.current_account_id not in filtered_accounts:
                st.session_state.current_account_id = filtered_accounts[0]
                if "token" in st.query_params:
                    del st.query_params["token"]
        else:
            filtered_accounts = existing_accounts

        selected_acc = st.selectbox(
            "生徒・班を選択",
            options=filtered_accounts,
            index=filtered_accounts.index(st.session_state.current_account_id),
        )
        if selected_acc != st.session_state.current_account_id:
            st.session_state.current_account_id = selected_acc
            if "token" in st.query_params:
                del st.query_params["token"]
        st.query_params["acc"] = selected_acc

        with st.expander("➕ 新しい生徒・班を追加する"):
            new_acc_name = st.text_input("新しいクラス・班名", placeholder="例: 1年A組_2班")
            new_acc_pin = st.text_input(
                "暗証番号（数字4桁）",
                max_chars=4,
                type="password",
                placeholder="例: 1234",
                help="班の切り替えや削除時に必要になります",
            )
            if st.button("新規作成して切り替え", use_container_width=True):
                acc_id = sanitize_account_id(new_acc_name)
                if not new_acc_name.strip():
                    st.error("クラス・班名を入力してください。")
                elif not re.fullmatch(r"\d{4}", new_acc_pin):
                    st.error("暗証番号は半角数字4桁で入力してください。")
                elif get_account_path(acc_id).exists():
                    st.error("同じ名前の班がすでに存在します。")
                else:
                    save_account_data(acc_id, create_default_account_data(new_acc_name.strip(), new_acc_pin))
                    st.session_state.unlocked_accounts.add(acc_id)
                    st.session_state.current_account_id = acc_id
                    st.query_params["acc"] = acc_id
                    st.query_params["token"] = make_auth_token(acc_id, new_acc_pin)
                    st.rerun()

        data = load_account_data(st.session_state.current_account_id)
        account_pin = str(data.get("pin", "")).strip()
        if account_pin and st.query_params.get("token") == make_auth_token(st.session_state.current_account_id, account_pin):
            st.session_state.unlocked_accounts.add(st.session_state.current_account_id)

        is_locked = bool(account_pin) and (st.session_state.current_account_id not in st.session_state.unlocked_accounts)

        if is_locked:
            st.warning("🔒 ロック中のためメニューを非表示にしています。右側の画面で4桁の暗証番号を入力してください。")
        else:
            st.info(
                "🔖 **次回から探さずに開くコツ**\n\n"
                "いま表示されているブラウザのURLを **ブックマーク（☆）** しておくと、"
                "次回からはチーム検索も暗証番号入力も不要で直接このチームの画面が開きます！"
            )
            if account_pin:
                if st.button("🔒 この班をロックする", use_container_width=True):
                    st.session_state.unlocked_accounts.discard(st.session_state.current_account_id)
                    if "token" in st.query_params:
                        del st.query_params["token"]
                    st.rerun()
            else:
                with st.expander("🔑 暗証番号（4桁）を新しく設定"):
                    set_pin_val = st.text_input("数字4桁を入力", max_chars=4, type="password", key="set_new_pin")
                    if st.button("暗証番号を保存", use_container_width=True):
                        if re.fullmatch(r"\d{4}", set_pin_val):
                            data["pin"] = set_pin_val
                            save_account_data(st.session_state.current_account_id, data)
                            st.session_state.unlocked_accounts.add(st.session_state.current_account_id)
                            st.query_params["token"] = make_auth_token(st.session_state.current_account_id, set_pin_val)
                            st.success("暗証番号を設定しました！")
                            st.rerun()
                        else:
                            st.error("半角数字4桁で入力してください。")

            with st.expander("✏️ チーム名（班名）を変更する"):
                renamed_team = st.text_input(
                    "新しいチーム名",
                    value=data["display_name"],
                    key=f"rename_team_input_{st.session_state.current_account_id}",
                    placeholder="例: 1年A組_株式会社〇〇",
                )
                if st.button(
                    "チーム名を変更する",
                    use_container_width=True,
                    key=f"btn_rename_team_{st.session_state.current_account_id}",
                ):
                    clean_new_name = renamed_team.strip()
                    if not clean_new_name:
                        st.error("チーム名を入力してください。")
                    elif clean_new_name == data["display_name"]:
                        st.info("現在と同じチーム名です。")
                    else:
                        new_acc_id = sanitize_account_id(clean_new_name)
                        cur_acc_id = st.session_state.current_account_id
                        if new_acc_id != cur_acc_id and get_account_path(new_acc_id).exists():
                            st.error("同じ名前のチームがすでに存在します。別の名前を入力してください。")
                        else:
                            data["display_name"] = clean_new_name
                            save_account_data(new_acc_id, data)
                            if new_acc_id != cur_acc_id:
                                delete_account_data(cur_acc_id)
                                st.session_state.unlocked_accounts.discard(cur_acc_id)
                                st.session_state.unlocked_accounts.add(new_acc_id)
                                st.session_state.current_account_id = new_acc_id
                                st.query_params["acc"] = new_acc_id
                                if account_pin:
                                    st.query_params["token"] = make_auth_token(new_acc_id, account_pin)
                            st.toast(f"チーム名を「{clean_new_name}」に変更しました！", icon="✏️")
                            st.rerun()

            st.divider()
            st.subheader("💾 データの保存・復元（重要）")
            st.caption("クラウドサーバー再起動に備え、授業の終わりにJSON保存をおすすめします。")

            json_str = json.dumps(data, ensure_ascii=False, indent=2)
            st.download_button(
                label="📥 今日のデータを保存 (JSON)",
                data=json_str.encode("utf-8"),
                file_name=f"stock_sim_{st.session_state.current_account_id}_{today_jst().isoformat()}.json",
                mime="application/json",
                use_container_width=True,
            )

            with st.expander("📂 保存したJSONから復元する"):
                uploaded_backup = st.file_uploader("バックアップJSONを選択", type=["json"], key="backup_uploader")
                if uploaded_backup is not None:
                    if st.button("このファイルでデータを復元", type="primary", use_container_width=True):
                        try:
                            restored = json.loads(uploaded_backup.getvalue().decode("utf-8"))
                            if isinstance(restored, dict) and "cash" in restored and "portfolio" in restored:
                                disp = restored.get("display_name") or st.session_state.current_account_id
                                acc_id = sanitize_account_id(disp)
                                save_account_data(acc_id, restored)
                                st.session_state.unlocked_accounts.add(acc_id)
                                st.session_state.current_account_id = acc_id
                                st.query_params["acc"] = acc_id
                                restored_pin = str(restored.get("pin", "")).strip()
                                if restored_pin:
                                    st.query_params["token"] = make_auth_token(acc_id, restored_pin)
                                elif "token" in st.query_params:
                                    del st.query_params["token"]
                                st.success("データを復元しました！")
                                st.rerun()
                            else:
                                st.error("有効なバックアップファイルではありません。")
                        except Exception as e:
                            st.error(f"読み込みに失敗しました: {e}")

            st.divider()
            with st.expander("📅 運用期間設定（3ヶ月）"):
                start_d = st.date_input("開始日", value=date.fromisoformat(data["start_date"]))
                end_d = st.date_input("終了日", value=date.fromisoformat(data["end_date"]))
                if st.button("期間を保存", use_container_width=True):
                    data["start_date"] = start_d.isoformat()
                    data["end_date"] = end_d.isoformat()
                    save_account_data(st.session_state.current_account_id, data)
                    st.success("期間を更新しました。")
                    st.rerun()

            with st.expander("⚠️ データ初期化・班の削除"):
                st.caption("初期資金500万円・取引履歴ゼロの状態に戻します。")
                reset_pin_input = (
                    st.text_input(
                        "確認用：暗証番号（4桁）",
                        max_chars=4,
                        type="password",
                        key=f"reset_pin_{st.session_state.current_account_id}",
                    )
                    if account_pin
                    else ""
                )
                if st.button("この班のデータをリセット", type="secondary", use_container_width=True):
                    if account_pin and reset_pin_input != account_pin:
                        st.error("暗証番号が一致しません。")
                    else:
                        fresh = create_default_account_data(data["display_name"], account_pin)
                        save_account_data(st.session_state.current_account_id, fresh)
                        st.toast("データをリセットしました。", icon="🔄")
                        st.rerun()

                st.markdown("---")
                st.caption("間違えて作成した班や不要になった班をリストから完全に削除します。")
                confirm_delete = st.checkbox(
                    f"「{data['display_name']}」を完全に削除する",
                    key=f"confirm_del_{st.session_state.current_account_id}",
                )
                del_pin_input = (
                    st.text_input(
                        "削除用：暗証番号（4桁）を入力",
                        max_chars=4,
                        type="password",
                        key=f"del_pin_{st.session_state.current_account_id}",
                    )
                    if account_pin
                    else ""
                )
                if st.button(
                    "🗑️ この班を削除する",
                    type="primary",
                    disabled=not confirm_delete,
                    use_container_width=True,
                ):
                    if account_pin and del_pin_input != account_pin:
                        st.error("暗証番号が一致しないため削除できません。")
                    else:
                        st.session_state.unlocked_accounts.discard(st.session_state.current_account_id)
                        delete_account_data(st.session_state.current_account_id)
                        remaining_accounts = list_existing_accounts()
                        st.session_state.current_account_id = remaining_accounts[0]
                        st.query_params["acc"] = remaining_accounts[0]
                        if "token" in st.query_params:
                            del st.query_params["token"]
                        st.toast("班を削除しました。", icon="🗑️")
                        st.rerun()

        st.divider()
        with st.expander("👩‍🏫 教員用管理メニュー（一括保存・復元）"):
            teacher_pw = load_teacher_password()
            if "teacher_unlocked" not in st.session_state:
                st.session_state.teacher_unlocked = False
            if teacher_pw and st.query_params.get("t_token") == make_auth_token("teacher", teacher_pw):
                st.session_state.teacher_unlocked = True

            if not teacher_pw:
                st.caption("最初に教員用パスワードを設定すると、全班の一括バックアップ・復元・成績CSV出力が使えます。")
                new_tpw = st.text_input(
                    "教員用パスワードを設定（4文字以上）",
                    type="password",
                    key="setup_teacher_pw",
                    placeholder="例: 9999",
                )
                if st.button("教員用パスワードを登録", use_container_width=True, key="btn_setup_tpw"):
                    if len(new_tpw.strip()) < 4:
                        st.error("4文字以上のパスワードを入力してください。")
                    else:
                        save_teacher_password(new_tpw.strip())
                        st.session_state.teacher_unlocked = True
                        st.query_params["t_token"] = make_auth_token("teacher", new_tpw.strip())
                        st.success("教員用パスワードを設定しました！")
                        st.rerun()

            elif not st.session_state.teacher_unlocked:
                entered_tpw = st.text_input(
                    "教員用パスワードを入力",
                    type="password",
                    key="login_teacher_pw",
                )
                if st.button("🔓 教員メニューを開く", use_container_width=True, key="btn_login_tpw"):
                    if entered_tpw == teacher_pw:
                        st.session_state.teacher_unlocked = True
                        st.query_params["t_token"] = make_auth_token("teacher", teacher_pw)
                        st.rerun()
                    else:
                        st.error("教員用パスワードが違います。")

            else:
                st.success("✅ 教員モード認証済み")

                # 1. 全班一括バックアップ（ZIP）
                zip_bytes, group_cnt = build_all_accounts_zip()
                st.download_button(
                    label=f"📦 全班一括バックアップ (ZIP / {group_cnt}班)",
                    data=zip_bytes,
                    file_name=f"class_all_groups_backup_{now_jst().strftime('%Y%m%d_%H%M')}.zip",
                    mime="application/zip",
                    type="primary",
                    use_container_width=True,
                )

                # 2. 全班の成績評価用CSV出力
                rank_df_export = compute_class_ranking()
                if not rank_df_export.empty:
                    csv_export_df = rank_df_export[
                        [
                            "rank_num",
                            "display_name",
                            "total_asset",
                            "cash",
                            "stock_value",
                            "profit_loss",
                            "profit_rate",
                            "holdings_count",
                            "tx_count",
                        ]
                    ].rename(
                        columns={
                            "rank_num": "順位",
                            "display_name": "クラス・班名",
                            "total_asset": "総資産(円)",
                            "cash": "現金残高(円)",
                            "stock_value": "保有株式評価額(円)",
                            "profit_loss": "通算損益(円)",
                            "profit_rate": "通算損益率(%)",
                            "holdings_count": "保有銘柄数",
                            "tx_count": "取引回数",
                        }
                    )
                    csv_export_df["通算損益率(%)"] = csv_export_df["通算損益率(%)"].map(lambda x: f"{x:.2f}")
                    all_csv_bytes = ("\ufeff" + csv_export_df.to_csv(index=False)).encode("utf-8")
                    st.download_button(
                        label="📊 全班の成績一覧CSVを出力",
                        data=all_csv_bytes,
                        file_name=f"クラス全員成績一覧_{today_jst().isoformat()}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )

                st.markdown("---")
                # 3. 各班の暗証番号（4桁）一覧確認・再設定
                st.markdown("**🔑 各班の暗証番号（4桁）確認・再設定**")
                st.caption("生徒が暗証番号を忘れた場合は、以下の一覧から確認または再設定できます。")
                pin_rows = []
                for acc_id in list_existing_accounts():
                    acc_d = load_account_data(acc_id)
                    p_val = str(acc_d.get("pin", "")).strip()
                    pin_rows.append(
                        {
                            "クラス・班名": acc_d.get("display_name", acc_id),
                            "暗証番号": p_val if p_val else "未設定",
                        }
                    )
                st.dataframe(pd.DataFrame(pin_rows), use_container_width=True, hide_index=True)

                target_pin_acc = st.selectbox(
                    "暗証番号を変更する班",
                    options=list_existing_accounts(),
                    key="teacher_edit_pin_acc",
                )
                new_pin_by_teacher = st.text_input(
                    "新しい数字4桁（空欄でロック解除）",
                    max_chars=4,
                    key="teacher_new_pin_val",
                    placeholder="例: 1234",
                )
                if st.button("暗証番号を更新する", use_container_width=True, key="btn_teacher_update_pin"):
                    cleaned_p = new_pin_by_teacher.strip()
                    if cleaned_p and not re.fullmatch(r"\d{4}", cleaned_p):
                        st.error("半角数字4桁、または空欄を入力してください。")
                    else:
                        t_data = load_account_data(target_pin_acc)
                        t_data["pin"] = cleaned_p
                        save_account_data(target_pin_acc, t_data)
                        if not cleaned_p:
                            st.session_state.unlocked_accounts.add(target_pin_acc)
                        st.success(f"「{t_data.get('display_name', target_pin_acc)}」の暗証番号を更新しました！")
                        st.rerun()

                st.markdown("---")
                # 4. 各班のチーム名（班名）変更
                st.markdown("**✏️ 各班のチーム名（班名）変更**")
                st.caption("生徒が入力ミスをした場合や、後から班名を変更したい場合に修正できます。")
                target_rename_acc = st.selectbox(
                    "チーム名を変更する班",
                    options=list_existing_accounts(),
                    key="teacher_rename_acc",
                )
                target_rename_data = load_account_data(target_rename_acc)
                new_team_name_by_teacher = st.text_input(
                    "新しいチーム名",
                    value=target_rename_data.get("display_name", target_rename_acc),
                    key=f"teacher_new_team_name_{target_rename_acc}",
                    placeholder="例: 1年A組_2班",
                )
                if st.button("チーム名を変更する", use_container_width=True, key="btn_teacher_rename_team"):
                    clean_t_name = new_team_name_by_teacher.strip()
                    if not clean_t_name:
                        st.error("新しいチーム名を入力してください。")
                    elif clean_t_name == target_rename_data.get("display_name"):
                        st.info("現在と同じチーム名です。")
                    else:
                        new_t_acc_id = sanitize_account_id(clean_t_name)
                        if new_t_acc_id != target_rename_acc and get_account_path(new_t_acc_id).exists():
                            st.error("同じ名前のチームがすでに存在します。別の名前を入力してください。")
                        else:
                            old_disp_name = target_rename_data.get("display_name", target_rename_acc)
                            target_rename_data["display_name"] = clean_t_name
                            save_account_data(new_t_acc_id, target_rename_data)
                            if new_t_acc_id != target_rename_acc:
                                delete_account_data(target_rename_acc)
                                if target_rename_acc in st.session_state.unlocked_accounts:
                                    st.session_state.unlocked_accounts.discard(target_rename_acc)
                                    st.session_state.unlocked_accounts.add(new_t_acc_id)
                                if st.session_state.current_account_id == target_rename_acc:
                                    st.session_state.current_account_id = new_t_acc_id
                                    st.query_params["acc"] = new_t_acc_id
                                    t_pin_val = str(target_rename_data.get("pin", "")).strip()
                                    if t_pin_val:
                                        st.query_params["token"] = make_auth_token(new_t_acc_id, t_pin_val)
                            st.success(f"「{old_disp_name}」を「{clean_t_name}」に変更しました！")
                            st.rerun()

                st.markdown("---")
                # 5. ZIPから全班一括復元
                st.caption("サーバー再起動時は、保存したZIPから全班を一括復元できます。")
                uploaded_zip = st.file_uploader(
                    "一括バックアップZIPを選択",
                    type=["zip"],
                    key="teacher_zip_uploader",
                )
                if uploaded_zip is not None:
                    if st.button("📂 ZIPから全班を一括復元する", use_container_width=True, key="btn_restore_zip"):
                        try:
                            cnt = restore_all_accounts_from_zip(uploaded_zip.getvalue())
                            if cnt > 0:
                                existing_after = list_existing_accounts()
                                if st.session_state.current_account_id not in existing_after:
                                    st.session_state.current_account_id = existing_after[0]
                                st.success(f"{cnt} 班分のデータを一括復元しました！")
                                st.rerun()
                            else:
                                st.error("ZIP内に有効な班データが見つかりませんでした。")
                        except Exception as e:
                            st.error(f"ZIPの復元に失敗しました: {e}")

                st.markdown("---")
                if st.button("🔒 教員メニューをロックする", use_container_width=True, key="btn_lock_tpw"):
                    st.session_state.teacher_unlocked = False
                    if "t_token" in st.query_params:
                        del st.query_params["t_token"]
                    st.rerun()

    # --------------------------------------------------------------------------
    # ロック中の場合はパスワード認証画面のみを表示して保護
    # --------------------------------------------------------------------------
    if is_locked:
        st.title(f"🔒 {data['display_name']} のアカウント認証")
        st.info("他の班からの誤操作・いたずら防止のため、班の作成時に設定した **4桁の暗証番号** を入力してください。")
        col_auth, _ = st.columns([1, 1.5])
        with col_auth:
            with st.form(key=f"unlock_form_{st.session_state.current_account_id}"):
                entered_pin = st.text_input("暗証番号（数字4桁）", max_chars=4, type="password")
                submitted = st.form_submit_button("🔓 ロックを解除して開く", type="primary", use_container_width=True)
                if submitted:
                    if entered_pin == account_pin:
                        st.session_state.unlocked_accounts.add(st.session_state.current_account_id)
                        st.query_params["acc"] = st.session_state.current_account_id
                        st.query_params["token"] = make_auth_token(st.session_state.current_account_id, account_pin)
                        st.rerun()
                    else:
                        st.error("暗証番号が違います。正しい数字4桁を入力してください。")
        st.divider()
        with st.expander("🏆 クラス内ランキングを表示する（黒板・プロジェクター投影用）"):
            render_ranking_section()
        return

    # --------------------------------------------------------------------------
    # ヘッダー・最新株価更新ボタン
    # --------------------------------------------------------------------------
    usdjpy_rate = fetch_usdjpy_rate()
    head_col1, head_col2 = st.columns([3.4, 1.0])
    with head_col1:
        st.title("📈 授業用 株式投資シミュレーター（日米・現実株価連動版）")
        st.caption(
            f"現在の選択中アカウント：**{data['display_name']}** ｜ 初期資金：500万円 ｜ "
            f"為替レート：**1ドル = {usdjpy_rate:.2f}円** ｜ 取得時刻：{now_jst().strftime('%H:%M:%S')}（日本時間）"
        )
    with head_col2:
        st.write("")
        if st.button(
            "🔄 最新株価に更新",
            use_container_width=True,
            help="チャートと保有銘柄の評価額・為替レートを最新に更新します",
        ):
            fetch_stock_data.clear()
            fetch_latest_prices_batch.clear()
            fetch_usdjpy_rate.clear()
            st.toast("最新の現実株価と為替レートに更新しました！", icon="🔄")
            st.rerun()

    # --------------------------------------------------------------------------
    # 保有銘柄の最新株価評価 ＆ 上部ダッシュボード
    # --------------------------------------------------------------------------
    portfolio: dict = data.get("portfolio", {})
    held_codes = tuple(sorted([c for c, pos in portfolio.items() if pos.get("shares", 0) > 0]))
    latest_prices = fetch_latest_prices_batch(held_codes) if held_codes else {}

    stock_value = 0.0
    for code, pos in portfolio.items():
        shares = pos.get("shares", 0)
        if shares > 0:
            cur_p = latest_prices.get(code, pos.get("avg_price", 0.0))
            stock_value += cur_p * shares

    cash = float(data.get("cash", INITIAL_CASH))
    initial_cash = float(data.get("initial_cash", INITIAL_CASH))
    total_asset = cash + stock_value
    profit_loss = total_asset - initial_cash
    profit_rate = (profit_loss / initial_cash * 100.0) if initial_cash > 0 else 0.0

    # 本日の資産評価スナップショットを自動記録（日本時間ベース）
    today_obj = today_jst()
    today_str = today_obj.isoformat()
    history = data.get("history", [])
    snapshot = {
        "date": today_str,
        "total_asset": round(total_asset),
        "cash": round(cash),
        "stock_value": round(stock_value),
    }
    if history and history[-1].get("date") == today_str:
        if history[-1] != snapshot:
            history[-1] = snapshot
            data["history"] = history
            save_account_data(st.session_state.current_account_id, data)
    else:
        history.append(snapshot)
        data["history"] = history
        save_account_data(st.session_state.current_account_id, data)

    # 期間チェック（日本時間ベース）
    end_date_obj = date.fromisoformat(data["end_date"])
    remaining_days = (end_date_obj - today_obj).days
    is_expired = remaining_days < 0

    if is_expired:
        st.warning("⏰ シミュレーション運用期間が終了しました！新規の売買はロックされています。「取引履歴・提出用CSV」タブから提出用ファイルを出力してください。")

    # ダッシュボード4指標
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("総資産（現金＋株式）", f"¥{round(total_asset):,}", f"{profit_loss:+,.0f}円 ({profit_rate:+.2f}%)")
    m2.metric("現金残高（買付余力）", f"¥{round(cash):,}")
    m3.metric("保有株式 評価額", f"¥{round(stock_value):,}", f"保有銘柄数: {len(held_codes)}銘柄")
    m4.metric(
        "残り運用期間",
        "期間終了" if is_expired else f"残り {remaining_days} 日",
        f"{data['start_date']} ～ {data['end_date']}",
        delta_color="off",
    )

    st.divider()

    # --------------------------------------------------------------------------
    # メイン4タブ
    # --------------------------------------------------------------------------
    tab_trade, tab_portfolio, tab_history, tab_ranking = st.tabs(
        ["📊 現実チャート・株式売買", "💼 ポートフォリオ・資産推移", "📝 取引履歴・提出用CSV", "🏆 クラス内ランキング"]
    )

    # ==========================================================================
    # タブ1：現実チャート・株式売買
    # ==========================================================================
    with tab_trade:
        col_chart, col_order = st.columns([1.65, 1.0], gap="large")

        with col_chart:
            st.subheader("1. 企業を選ぶ（日本株 約4,000社 ＆ 米国株対応）")

            if "selected_stock_code" not in st.session_state:
                st.session_state.selected_stock_code = "7203"
            if "last_search_query" not in st.session_state:
                st.session_state.last_search_query = ""
            if "market_choice" not in st.session_state:
                st.session_state.market_choice = "🇯🇵 日本株（東証）"

            def _on_market_change() -> None:
                m_val = st.session_state.get("market_choice", "")
                cur_c = st.session_state.get("selected_stock_code", "7203")
                if m_val.startswith("🇺🇸") and not is_us_stock(cur_c):
                    st.session_state.selected_stock_code = "AAPL"
                    st.session_state.last_search_query = ""
                elif m_val.startswith("🇯🇵") and is_us_stock(cur_c):
                    st.session_state.selected_stock_code = "7203"
                    st.session_state.last_search_query = ""

            def _on_preset_change() -> None:
                val = st.session_state.get("preset_stock_selector", "")
                if ":" in val:
                    st.session_state.selected_stock_code = val.split(":")[0].strip()

            def _on_search_match_change() -> None:
                val = st.session_state.get("search_match_selector", "")
                if ":" in val:
                    st.session_state.selected_stock_code = val.split(":")[0].strip()

            st.radio(
                "市場を選択",
                options=["🇯🇵 日本株（東証）", "🇺🇸 米国株（NYSE・NASDAQ）"],
                horizontal=True,
                key="market_choice",
                on_change=_on_market_change,
            )
            is_us_mode = st.session_state.market_choice.startswith("🇺🇸")

            sel_c1, sel_c2 = st.columns([1.15, 1.05])

            with sel_c1:
                active_presets = US_PRESET_STOCKS if is_us_mode else PRESET_STOCKS
                preset_options = [f"{code} : {name}" for code, name in active_presets.items()]
                st.selectbox(
                    "米国株プリセットから選ぶ" if is_us_mode else "主要銘柄プリセットから選ぶ",
                    options=preset_options,
                    key="preset_stock_selector",
                    on_change=_on_preset_change,
                )

            with sel_c2:
                search_query = st.text_input(
                    "企業名 または ティッカー（例: AAPL）で検索" if is_us_mode else "企業名 または 証券コード（4桁）で検索",
                    placeholder="例: アップル、エヌビディア、TSLA" if is_us_mode else "例: 任天堂、サンリオ、6981",
                ).strip()

            search_not_found = False

            if search_query:
                is_new_query = search_query != st.session_state.last_search_query
                # 4桁の東証コードまたは米国株ティッカー（英字1〜5文字）が直接入力された場合
                if re.fullmatch(r"[0-9A-Za-z]{4}", search_query) and not is_us_stock(search_query):
                    if is_new_query:
                        st.session_state.selected_stock_code = search_query.upper()
                        st.session_state.last_search_query = search_query
                elif is_us_stock(search_query) and search_query.upper() not in {
                    "SONY", "HONDA", "CANON", "RICOH", "NIKON", "SECOM", "ASICS", "AEON", "ENEOS", "INPEX"
                }:
                    if is_new_query:
                        st.session_state.selected_stock_code = search_query.upper()
                        st.session_state.last_search_query = search_query
                else:
                    # 企業名（名称）で検索
                    with st.spinner(f"「{search_query}」で上場企業を検索中..."):
                        matched_stocks = search_japanese_stocks(search_query, market_filter="ALL")

                    if not matched_stocks:
                        search_not_found = True
                    else:
                        if is_new_query:
                            st.session_state.selected_stock_code = matched_stocks[0][0]
                            st.session_state.last_search_query = search_query
                        match_options = [f"{c} : {n}" for c, n in matched_stocks]
                        st.selectbox(
                            f"🔍 「{search_query}」の検索結果（{len(matched_stocks)}件）から選択",
                            options=match_options,
                            key="search_match_selector",
                            on_change=_on_search_match_change,
                        )
            else:
                st.session_state.last_search_query = ""

            target_code = st.session_state.selected_stock_code

            # ⭐ お気に入り（ウォッチリスト）クイック切替バー
            favorites: list[str] = data.get("favorites", [])
            if not favorites:
                st.caption("⭐ お気に入り未登録：気になる企業のチャート右上にある「☆ お気に入り登録」を押すと、ここに登録されてワンクリックで切り替えられます。")
            else:
                st.markdown("**⭐ お気に入り（ワンクリック切替）**")
                for row_start in range(0, len(favorites), 4):
                    chunk = favorites[row_start : row_start + 4]
                    fav_cols = st.columns(4)
                    for idx, f_code in enumerate(chunk):
                        f_name = resolve_japanese_company_name(f_code)
                        short_name = f_name if len(f_name) <= 10 else f_name[:9] + "…"
                        is_current = f_code == target_code
                        with fav_cols[idx]:
                            if st.button(
                                f"⭐ {short_name}",
                                key=f"fav_quick_btn_{f_code}",
                                type="primary" if is_current else "secondary",
                                use_container_width=True,
                                help=f"{f_code} : {f_name}",
                            ):
                                st.session_state.selected_stock_code = f_code
                                st.session_state.market_choice = (
                                    "🇺🇸 米国株（NYSE・NASDAQ）" if is_us_stock(f_code) else "🇯🇵 日本株（東証）"
                                )
                                st.rerun()

                with st.expander(f"📋 お気に入り銘柄の最新株価を一覧比較する（{len(favorites)}社）"):
                    fav_prices = fetch_latest_prices_batch(tuple(sorted(favorites)))
                    fav_rows = []
                    for f_code in favorites:
                        f_name = resolve_japanese_company_name(f_code)
                        p_val = fav_prices.get(f_code)
                        market_tag = "🇺🇸 米国" if is_us_stock(f_code) else "🇯🇵 日本"
                        fav_rows.append(
                            {
                                "市場": market_tag,
                                "コード": f_code,
                                "企業名": f_name,
                                "現在株価（円換算）": f"¥{p_val:,.1f}" if p_val is not None else "取得中",
                            }
                        )
                    st.dataframe(pd.DataFrame(fav_rows), use_container_width=True, hide_index=True)

            period_map = {
                "3ヶ月（日足）": ("3mo", "1d"),
                "6ヶ月（日足）": ("6mo", "1d"),
                "1年（日足）": ("1y", "1d"),
                "1日（5分足）": ("1d", "5m"),
                "5日（15分足）": ("5d", "15m"),
            }
            period_label = st.radio(
                "チャートの時間足",
                options=list(period_map.keys()),
                horizontal=True,
            )
            period_val, interval_val = period_map[period_label]

            if search_not_found:
                st.warning(f"「{search_query}」に一致する上場企業が見つかりませんでした。別の企業名か、証券コード／ティッカーを入力してください。")
                stock_res = {"ok": False}
            else:
                with st.spinner(f"銘柄 {target_code} の最新株価を取得中..."):
                    stock_res = fetch_stock_data(target_code, period=period_val, interval=interval_val)

                if not stock_res.get("ok"):
                    st.error(stock_res.get("error", "株価を取得できませんでした。"))
                else:
                    disp_name = stock_res["name"]
                    cur_price = stock_res["price"]
                    diff_val = stock_res["diff"]
                    diff_pct = stock_res["diff_pct"]
                    res_is_us = stock_res.get("is_us", False)

                    title_c1, title_c2 = st.columns([3.0, 1.2])
                    with title_c1:
                        ticker_badge = f"{stock_res['code']} (米国株)" if res_is_us else f"{stock_res['code']}.T"
                        st.markdown(f"### {disp_name} `[{ticker_badge}]`")
                    with title_c2:
                        is_fav = stock_res["code"] in favorites
                        fav_btn_label = "★ お気に入り解除" if is_fav else "☆ お気に入り登録"
                        if st.button(fav_btn_label, key=f"fav_toggle_{stock_res['code']}", use_container_width=True):
                            if is_fav:
                                favorites.remove(stock_res["code"])
                                st.toast(f"{disp_name} をお気に入りから解除しました", icon="🔖")
                            else:
                                favorites.append(stock_res["code"])
                                st.toast(f"{disp_name} をお気に入りに登録しました！", icon="⭐")
                            data["favorites"] = favorites
                            save_account_data(st.session_state.current_account_id, data)
                            st.rerun()

                    p1, p2, p3, p4 = st.columns(4)
                    if res_is_us:
                        jpy_converted = cur_price * usdjpy_rate
                        p1.metric(
                            f"現在株価（約 ¥{round(jpy_converted):,}）",
                            f"${cur_price:,.2f}",
                            f"{diff_val:+.2f}$ ({diff_pct:+.2f}%)",
                        )
                        p2.metric("始値", f"${stock_res['open']:,.2f}")
                        p3.metric("高値", f"${stock_res['high']:,.2f}")
                        p4.metric("安値", f"${stock_res['low']:,.2f}")
                    else:
                        p1.metric("現在株価", f"¥{cur_price:,.1f}", f"{diff_val:+.1f}円 ({diff_pct:+.2f}%)")
                        p2.metric("始値", f"¥{stock_res['open']:,.1f}")
                        p3.metric("高値", f"¥{stock_res['high']:,.1f}")
                        p4.metric("安値", f"¥{stock_res['low']:,.1f}")

                    # 最新ニュースボタン（Yahoo!ファイナンス）
                    news_url = (
                        f"https://finance.yahoo.co.jp/quote/{stock_res['code']}/news"
                        if res_is_us
                        else f"https://finance.yahoo.co.jp/quote/{stock_res['code']}.T/news"
                    )
                    st.link_button(
                        "📰 最新ニュースを見る（Yahoo!ファイナンス）",
                        news_url,
                        use_container_width=True,
                    )

                    owned_pos = portfolio.get(stock_res["code"])
                    avg_buy_for_chart = None
                    if owned_pos and int(owned_pos.get("shares", 0)) > 0:
                        avg_jpy = float(owned_pos.get("avg_price", 0.0))
                        if avg_jpy > 0:
                            avg_buy_for_chart = (avg_jpy / usdjpy_rate) if res_is_us else avg_jpy

                    fig = build_candlestick_chart(
                        stock_res["df"],
                        f"{disp_name}（{stock_res['code']}）株価チャート",
                        currency="USD" if res_is_us else "JPY",
                        avg_buy_price=avg_buy_for_chart,
                    )
                    st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

        with col_order:
            st.subheader("2. 売買注文を出す")
            if not stock_res.get("ok"):
                st.info("有効な銘柄を選択すると注文パネルが表示されます。")
            else:
                code_str = stock_res["code"]
                disp_name = stock_res["name"]
                res_is_us = stock_res.get("is_us", False)
                raw_usd_price = float(stock_res["price"])
                unit_price_jpy = (raw_usd_price * usdjpy_rate) if res_is_us else raw_usd_price
                owned_shares = int(portfolio.get(code_str, {}).get("shares", 0))

                if res_is_us:
                    st.info(
                        f"**対象銘柄**: {disp_name}（{code_str} / 米国株）\n\n"
                        f"**1株あたり円換算**: ¥{unit_price_jpy:,.1f}（${raw_usd_price:,.2f} × {usdjpy_rate:.2f}円）\n\n"
                        f"**現在保有株数**: {owned_shares:,} 株"
                    )
                else:
                    st.info(f"**対象銘柄**: {disp_name}（{code_str}）\n\n**現在保有株数**: {owned_shares:,} 株")

                side = st.radio("売買区分", options=["買い注文（BUY）", "売り注文（SELL）"], horizontal=True)
                is_buy = side.startswith("買い")

                if is_buy:
                    max_shares = int(cash // unit_price_jpy) if unit_price_jpy > 0 else 0
                    st.caption(f"買付可能上限: **{max_shares:,} 株**（買付余力: ¥{round(cash):,}）")
                else:
                    max_shares = owned_shares
                    st.caption(f"売却可能上限: **{max_shares:,} 株**")

                shares_key = f"order_shares_{code_str}_{'buy' if is_buy else 'sell'}"
                default_shares = (
                    min(10, max(1, max_shares))
                    if (res_is_us and max_shares > 0)
                    else (min(100, max(1, max_shares)) if max_shares > 0 else 1)
                )
                if shares_key not in st.session_state:
                    st.session_state[shares_key] = default_shares
                else:
                    st.session_state[shares_key] = max(1, min(max(1, max_shares), int(st.session_state[shares_key])))

                def _set_shares_preset(target_val: int) -> None:
                    st.session_state[shares_key] = max(1, min(max(1, max_shares), target_val))

                def _adjust_shares_delta(delta: int) -> None:
                    cur_val = int(st.session_state.get(shares_key, default_shares))
                    st.session_state[shares_key] = max(1, min(max(1, max_shares), cur_val + delta))

                if is_buy:
                    b_c1, b_c2, b_c3 = st.columns(3)
                    shares_1m = int(1_000_000 // unit_price_jpy) if unit_price_jpy > 0 else 0
                    shares_half = int((cash * 0.5) // unit_price_jpy) if unit_price_jpy > 0 else 0
                    with b_c1:
                        st.button(
                            "💵 100万円分",
                            key=f"btn_1m_{code_str}",
                            disabled=is_expired or max_shares <= 0 or shares_1m <= 0,
                            use_container_width=True,
                            on_click=_set_shares_preset,
                            args=(shares_1m,),
                            help=f"約100万円分（{min(max_shares, shares_1m):,}株）をセット",
                        )
                    with b_c2:
                        st.button(
                            "🌗 余力の半分",
                            key=f"btn_half_{code_str}",
                            disabled=is_expired or max_shares <= 0 or shares_half <= 0,
                            use_container_width=True,
                            on_click=_set_shares_preset,
                            args=(shares_half,),
                            help=f"買付余力の50%（{shares_half:,}株）をセット",
                        )
                    with b_c3:
                        st.button(
                            "🔥 MAX（全額）",
                            key=f"btn_max_{code_str}",
                            disabled=is_expired or max_shares <= 0,
                            use_container_width=True,
                            on_click=_set_shares_preset,
                            args=(max_shares,),
                            help=f"買付可能な最大株数（{max_shares:,}株）をセット",
                        )
                else:
                    s_c1, s_c2 = st.columns(2)
                    half_owned = max(1, owned_shares // 2)
                    with s_c1:
                        st.button(
                            "🌗 保有の半分",
                            key=f"btn_sell_half_{code_str}",
                            disabled=is_expired or owned_shares <= 1,
                            use_container_width=True,
                            on_click=_set_shares_preset,
                            args=(half_owned,),
                        )
                    with s_c2:
                        st.button(
                            "🔥 全株売却（MAX）",
                            key=f"btn_sell_max_{code_str}",
                            disabled=is_expired or owned_shares <= 0,
                            use_container_width=True,
                            on_click=_set_shares_preset,
                            args=(owned_shares,),
                        )

                shares_input = st.number_input(
                    "注文株数（1株単位で購入可能）",
                    min_value=1,
                    max_value=max(1, max_shares),
                    step=1,
                    key=shares_key,
                )

                step10_c1, step10_c2 = st.columns(2)
                with step10_c1:
                    st.button(
                        "➖ 10株",
                        key=f"btn_minus10_{code_str}_{'buy' if is_buy else 'sell'}",
                        disabled=is_expired or max_shares <= 0 or int(shares_input) <= 1,
                        use_container_width=True,
                        on_click=_adjust_shares_delta,
                        args=(-10,),
                        help="注文株数を10株減らします",
                    )
                with step10_c2:
                    st.button(
                        "➕ 10株",
                        key=f"btn_plus10_{code_str}_{'buy' if is_buy else 'sell'}",
                        disabled=is_expired or max_shares <= 0 or int(shares_input) >= max_shares,
                        use_container_width=True,
                        on_click=_adjust_shares_delta,
                        args=(10,),
                        help="注文株数を10株増やします",
                    )

                est_total = unit_price_jpy * shares_input
                st.metric("概算約定金額（円換算・手数料無料）", f"¥{round(est_total):,}")

                memo_input = st.text_input(
                    "投資理由メモ（振り返り・提出用）",
                    placeholder="例: AI半導体の需要拡大と円安トレンドを期待",
                )

                btn_disabled = is_expired or (max_shares <= 0) or (shares_input > max_shares)
                btn_label = "買い注文を確定する" if is_buy else "売り注文を確定する"

                if st.button(btn_label, type="primary", disabled=btn_disabled, use_container_width=True):
                    now_str = now_jst().strftime("%Y-%m-%d %H:%M")
                    fx_note = f" [米国株 ${raw_usd_price:,.2f} / 1ドル={usdjpy_rate:.2f}円]" if res_is_us else ""
                    final_memo = (memo_input.strip() + fx_note).strip()

                    if is_buy:
                        if est_total > cash:
                            st.error("現金残高が不足しています。")
                        else:
                            data["cash"] = cash - est_total
                            pos = portfolio.get(code_str, {"name": disp_name, "shares": 0, "avg_price": 0.0})
                            new_shares = pos["shares"] + int(shares_input)
                            new_avg = ((pos["shares"] * pos["avg_price"]) + est_total) / new_shares
                            portfolio[code_str] = {
                                "name": disp_name,
                                "shares": new_shares,
                                "avg_price": new_avg,
                            }
                            data["portfolio"] = portfolio
                            data["transactions"].append(
                                {
                                    "datetime": now_str,
                                    "type": "購入",
                                    "code": code_str,
                                    "name": disp_name,
                                    "shares": int(shares_input),
                                    "price": round(unit_price_jpy, 1),
                                    "total": round(est_total),
                                    "memo": final_memo,
                                }
                            )
                            save_account_data(st.session_state.current_account_id, data)
                            st.success(f"{disp_name} を {shares_input:,}株 購入しました！")
                            st.rerun()
                    else:
                        if shares_input > owned_shares:
                            st.error("保有株数を超えています。")
                        else:
                            data["cash"] = cash + est_total
                            rem_shares = owned_shares - int(shares_input)
                            if rem_shares == 0:
                                portfolio.pop(code_str, None)
                            else:
                                portfolio[code_str]["shares"] = rem_shares
                            data["portfolio"] = portfolio
                            data["transactions"].append(
                                {
                                    "datetime": now_str,
                                    "type": "売却",
                                    "code": code_str,
                                    "name": disp_name,
                                    "shares": int(shares_input),
                                    "price": round(unit_price_jpy, 1),
                                    "total": round(est_total),
                                    "memo": final_memo,
                                }
                            )
                            save_account_data(st.session_state.current_account_id, data)
                            st.success(f"{disp_name} を {shares_input:,}株 売却しました！")
                            st.rerun()

    # ==========================================================================
    # タブ2：ポートフォリオ・資産推移
    # ==========================================================================
    with tab_portfolio:
        rows = []
        held_info_map: dict[str, dict] = {}
        for code in held_codes:
            pos = portfolio[code]
            shares = int(pos["shares"])
            avg_p = float(pos["avg_price"])
            cur_p = float(latest_prices.get(code, avg_p))
            eval_val = cur_p * shares
            cost_val = avg_p * shares
            pl = eval_val - cost_val
            pl_pct = (pl / cost_val * 100.0) if cost_val > 0 else 0.0
            name_str = pos.get("name") or resolve_japanese_company_name(code)
            held_info_map[code] = {
                "code": code,
                "name": name_str,
                "shares": shares,
                "avg_p": avg_p,
                "cur_p": cur_p,
                "eval_val": eval_val,
                "pl": pl,
                "pl_pct": pl_pct,
            }
            rows.append(
                {
                    "市場": "🇺🇸 米国" if is_us_stock(code) else "🇯🇵 日本",
                    "コード": code,
                    "企業名": name_str,
                    "保有株数": f"{shares:,}株",
                    "平均取得単価(円)": f"¥{avg_p:,.1f}",
                    "現在株価(円換算)": f"¥{cur_p:,.1f}",
                    "評価額": f"¥{round(eval_val):,}",
                    "含み損益": f"{pl:+,.0f}円 ({pl_pct:+.2f}%)",
                }
            )

        g_col1, g_col2 = st.columns([1.3, 1.0], gap="medium")
        with g_col1:
            st.subheader("総資産の推移グラフ")
            if data.get("history"):
                st.plotly_chart(
                    build_asset_history_chart(data["history"], int(initial_cash)),
                    use_container_width=True,
                    config=PLOTLY_CONFIG,
                )

        with g_col2:
            st.subheader("資産構成グラフ")
            st.plotly_chart(
                build_portfolio_donut_chart(cash, list(held_info_map.values()), total_asset),
                use_container_width=True,
                config=PLOTLY_CONFIG,
            )
            if not held_codes:
                st.caption("💡 現在はすべて現金（100%）です。株を購入すると銘柄ごとの割合が表示されます。")
            else:
                max_ratio = max((item["eval_val"] / total_asset * 100.0) for item in held_info_map.values()) if total_asset > 0 else 0.0
                if max_ratio >= 50.0:
                    st.caption(f"⚠️ 1社に総資産の {max_ratio:.1f}% が集中しています。複数社に分けると値下がりリスクを抑えられます。")
                elif len(held_codes) >= 3:
                    st.caption(f"✅ {len(held_codes)}社にバランスよく分散投資できています！")
                else:
                    st.caption(f"📊 現在 {len(held_codes)}社を保有中（最大構成比: {max_ratio:.1f}%）。")

        st.subheader("保有銘柄一覧（リアルタイム評価）")
        if not held_codes:
            st.info("現在保有している銘柄はありません。「現実チャート・株式売買」タブから購入してみましょう。")
        else:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

            st.divider()
            st.subheader("⚡ 保有銘柄のクイック売却")
            st.caption("保有中の銘柄を選んで、この画面からそのまま利益確定・損切り（売却）ができます。")

            sell_options = [
                f"{c} : {held_info_map[c]['name']}（保有 {held_info_map[c]['shares']:,}株｜損益 {held_info_map[c]['pl']:+,.0f}円）"
                for c in held_codes
            ]
            selected_sell_opt = st.selectbox(
                "売却する保有銘柄を選択",
                options=sell_options,
                key="portfolio_quick_sell_select",
            )
            sell_code = selected_sell_opt.split(":")[0].strip()
            sell_info = held_info_map[sell_code]
            owned_s = sell_info["shares"]
            cur_sell_p = sell_info["cur_p"]

            q_col1, q_col2, q_col3 = st.columns([1.2, 1.0, 1.3])
            with q_col1:
                st.metric(
                    label=f"現在株価（取得単価: ¥{sell_info['avg_p']:,.1f}）",
                    value=f"¥{cur_sell_p:,.1f}",
                    delta=f"含み損益 {sell_info['pl']:+,.0f}円 ({sell_info['pl_pct']:+.2f}%)",
                )
            with q_col2:
                q_shares_key = f"portfolio_quick_sell_shares_{sell_code}"
                if q_shares_key not in st.session_state:
                    st.session_state[q_shares_key] = owned_s
                else:
                    st.session_state[q_shares_key] = max(1, min(max(1, owned_s), int(st.session_state[q_shares_key])))

                def _adjust_quick_sell_delta(delta: int) -> None:
                    cur_v = int(st.session_state.get(q_shares_key, owned_s))
                    st.session_state[q_shares_key] = max(1, min(max(1, owned_s), cur_v + delta))

                quick_sell_shares = st.number_input(
                    f"売却株数（最大 {owned_s:,}株）",
                    min_value=1,
                    max_value=max(1, owned_s),
                    step=1,
                    key=q_shares_key,
                )

                qs_c1, qs_c2 = st.columns(2)
                with qs_c1:
                    st.button(
                        "➖ 10株",
                        key=f"btn_qs_minus10_{sell_code}",
                        disabled=is_expired or owned_s <= 0 or int(quick_sell_shares) <= 1,
                        use_container_width=True,
                        on_click=_adjust_quick_sell_delta,
                        args=(-10,),
                    )
                with qs_c2:
                    st.button(
                        "➕ 10株",
                        key=f"btn_qs_plus10_{sell_code}",
                        disabled=is_expired or owned_s <= 0 or int(quick_sell_shares) >= owned_s,
                        use_container_width=True,
                        on_click=_adjust_quick_sell_delta,
                        args=(10,),
                    )
            with q_col3:
                quick_est_total = cur_sell_p * quick_sell_shares
                st.metric("売却予定金額（手数料無料）", f"¥{round(quick_est_total):,}")

            quick_sell_memo = st.text_input(
                "売却理由メモ（振り返り・提出用）",
                placeholder="例: 目標の利益に達したため利益確定 / 下落が続いたため損切り",
                key=f"portfolio_quick_sell_memo_{sell_code}",
            )

            if st.button(
                f"💰 {sell_info['name']} を {quick_sell_shares:,}株 売却する",
                type="primary",
                disabled=is_expired or (owned_s <= 0),
                use_container_width=True,
                key="portfolio_quick_sell_submit",
            ):
                if quick_sell_shares > owned_s:
                    st.error("保有株数を超えています。")
                else:
                    now_str = now_jst().strftime("%Y-%m-%d %H:%M")
                    data["cash"] = cash + quick_est_total
                    rem_s = owned_s - int(quick_sell_shares)
                    if rem_s == 0:
                        portfolio.pop(sell_code, None)
                    else:
                        portfolio[sell_code]["shares"] = rem_s
                    data["portfolio"] = portfolio
                    data["transactions"].append(
                        {
                            "datetime": now_str,
                            "type": "売却",
                            "code": sell_code,
                            "name": sell_info["name"],
                            "shares": int(quick_sell_shares),
                            "price": round(cur_sell_p, 1),
                            "total": round(quick_est_total),
                            "memo": quick_sell_memo.strip(),
                        }
                    )
                    save_account_data(st.session_state.current_account_id, data)
                    st.success(f"{sell_info['name']} を {quick_sell_shares:,}株 売却しました！")
                    st.rerun()

    # ==========================================================================
    # タブ3：取引履歴・提出用CSV
    # ==========================================================================
    with tab_history:
        st.subheader("先生への提出用CSV出力")
        st.caption("ExcelやGoogleスプレッドシートでそのまま開けるCSVファイル（総資産サマリー・全取引履歴・投資理由メモ入り）をダウンロードできます。")

        tx_list = data.get("transactions", [])

        summary_lines = [
            f"クラス・班名,{data['display_name']}",
            f"運用期間,{data['start_date']} ～ {data['end_date']}",
            f"初期資金,{round(initial_cash)}",
            f"現在総資産,{round(total_asset)}",
            f"現金残高,{round(cash)}",
            f"保有株式評価額,{round(stock_value)}",
            f"通算損益,{round(profit_loss)}",
            f"通算損益率,{profit_rate:.2f}%",
            "",
            "日時,売買,証券コード,企業名,株数,約定単価,約定金額,投資理由メモ",
        ]
        for tx in tx_list:
            memo_escaped = str(tx.get("memo", "")).replace('"', '""')
            summary_lines.append(
                f"{tx['datetime']},{tx['type']},{tx['code']},{tx['name']},{tx['shares']},{tx['price']},{tx['total']},\"{memo_escaped}\""
            )

        csv_bytes = ("\ufeff" + "\r\n".join(summary_lines)).encode("utf-8")
        st.download_button(
            label="📥 提出用CSVをダウンロード",
            data=csv_bytes,
            file_name=f"投資シミュレーション提出_{st.session_state.current_account_id}_{today_jst().isoformat()}.csv",
            mime="text/csv",
            type="primary",
        )

        st.divider()
        st.subheader("売買履歴一覧")
        if not tx_list:
            st.info("まだ取引履歴がありません。")
        else:
            tx_df = pd.DataFrame(list(reversed(tx_list)))
            tx_df = tx_df.rename(
                columns={
                    "datetime": "日時",
                    "type": "売買",
                    "code": "証券コード",
                    "name": "企業名",
                    "shares": "株数",
                    "price": "約定単価(円)",
                    "total": "約定金額(円)",
                    "memo": "投資理由メモ",
                }
            )
            st.dataframe(tx_df, use_container_width=True, hide_index=True)

    # ==========================================================================
    # タブ4：クラス内ランキング
    # ==========================================================================
    with tab_ranking:
        render_ranking_section(current_display_name=data["display_name"])


if __name__ == "__main__":
    main()
