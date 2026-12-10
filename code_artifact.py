"""
授業用 現実株価連動 株式投資シミュレーター（Streamlit Community Cloud対応版）
===========================================================================
【主な機能】
1. 東証上場企業（約4,000社）の実際の株価・ローソク足/折れ線チャートを自動取得
2. 4桁の証券コード入力時に、全上場企業の「日本語企業名」を自動取得して表示
3. 初期資金500万円・運用期間3ヶ月（90日間）の自動管理と期限ロック
4. 生徒・グループ別の自動保存 ＋ クラウド再起動に備えたJSONバックアップ保存・復元機能
5. 保有銘柄の現在評価額の一括最新化・投資理由メモ付き売買・提出用CSV出力
"""

import html
import json
import re
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
import yfinance as yf

# Plotlyが利用可能かチェック（未インストール時はStreamlit標準チャートへフォールバック）
try:
    import plotly.graph_objects as go
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

# ==============================================================================
# 定数・初期プリセット設定
# ==============================================================================
INITIAL_CASH = 5_000_000  # 初期資金: 500万円
DEFAULT_DAYS = 90         # 運用期間: 3ヶ月（90日）
DATA_DIR = Path("sim_data")

# 生徒が選びやすい東証プライム主要銘柄プリセット（コード: [企業名, 業種]）
PRESET_STOCKS = {
    "7203": ["トヨタ自動車", "自動車・輸送"],
    "7267": ["本田技研工業（ホンダ）", "自動車・輸送"],
    "7201": ["日産自動車", "自動車・輸送"],
    "7269": ["スズキ", "自動車・輸送"],
    "7270": ["SUBARU", "自動車・輸送"],
    "6902": ["デンソー", "自動車・輸送"],
    "5108": ["ブリヂストン", "自動車・輸送"],
    "6758": ["ソニーグループ", "電機・精密"],
    "6501": ["日立製作所", "電機・精密"],
    "6861": ["キーエンス", "電機・精密"],
    "8035": ["東京エレクトロン", "電機・精密"],
    "6752": ["パナソニックHD", "電機・精密"],
    "6954": ["ファナック", "電機・精密"],
    "6702": ["富士通", "電機・精密"],
    "6701": ["日本電気（NEC）", "電機・精密"],
    "6503": ["三菱電機", "電機・精密"],
    "6981": ["村田製作所", "電機・精密"],
    "6857": ["アドバンテスト", "電機・精密"],
    "7751": ["キヤノン", "電機・精密"],
    "4901": ["富士フイルムHD", "電機・精密"],
    "7974": ["任天堂", "IT・エンタメ"],
    "9984": ["ソフトバンクグループ", "IT・エンタメ"],
    "9434": ["ソフトバンク", "IT・エンタメ"],
    "9432": ["日本電信電話（NTT）", "IT・エンタメ"],
    "9433": ["KDDI", "IT・エンタメ"],
    "4755": ["楽天グループ", "IT・エンタメ"],
    "4661": ["オリエンタルランド", "IT・エンタメ"],
    "4385": ["メルカリ", "IT・エンタメ"],
    "4689": ["LINEヤフー", "IT・エンタメ"],
    "9697": ["カプコン", "IT・エンタメ"],
    "7832": ["バンダイナムコHD", "IT・エンタメ"],
    "9983": ["ファーストリテイリング", "小売・サービス"],
    "3382": ["セブン＆アイHD", "小売・サービス"],
    "8267": ["イオン", "小売・サービス"],
    "2702": ["日本マクドナルドHD", "小売・サービス"],
    "7532": ["パン・パシフィックHD（ドンキ）", "小売・サービス"],
    "6098": ["リクルートHD", "小売・サービス"],
    "9843": ["ニトリHD", "小売・サービス"],
    "7453": ["良品計画", "小売・サービス"],
    "2802": ["味の素", "食品・日用品"],
    "2502": ["アサヒグループHD", "食品・日用品"],
    "2503": ["キリンHD", "食品・日用品"],
    "2914": ["日本たばこ産業（JT）", "食品・日用品"],
    "4452": ["花王", "食品・日用品"],
    "4911": ["資生堂", "食品・日用品"],
    "2269": ["明治ホールディングス", "食品・日用品"],
    "2897": ["日清食品HD", "食品・日用品"],
    "8306": ["三菱UFJフィナンシャルG", "金融・商社"],
    "8316": ["三井住友FG", "金融・商社"],
    "8411": ["みずほFG", "金融・商社"],
    "8766": ["東京海上HD", "金融・商社"],
    "8591": ["オリックス", "金融・商社"],
    "8058": ["三菱商事", "金融・商社"],
    "8001": ["伊藤忠商事", "金融・商社"],
    "8031": ["三井物産", "金融・商社"],
    "8053": ["住友商事", "金融・商社"],
    "8002": ["丸紅", "金融・商社"],
    "4502": ["武田薬品工業", "医薬・化学"],
    "4503": ["アステラス製薬", "医薬・化学"],
    "4568": ["第一三共", "医薬・化学"],
    "4519": ["中外製薬", "医薬・化学"],
    "4063": ["信越化学工業", "医薬・化学"],
    "5401": ["日本製鉄", "鉄鋼・素材"],
    "1925": ["大和ハウス工業", "建設・不動産"],
    "8801": ["三井不動産", "建設・不動産"],
    "6301": ["小松製作所（コマツ）", "機械・重工"],
    "6367": ["ダイキン工業", "機械・重工"],
    "7011": ["三菱重工業", "機械・重工"],
    "9020": ["JR東日本", "インフラ・運輸"],
    "9022": ["JR東海", "インフラ・運輸"],
    "9201": ["日本航空（JAL）", "インフラ・運輸"],
    "9202": ["ANAホールディングス", "インフラ・運輸"],
    "9101": ["日本郵船", "インフラ・運輸"],
    "9501": ["東京電力HD", "インフラ・運輸"],
    "5020": ["ENEOSホールディングス", "インフラ・運輸"],
}


# ==============================================================================
# 企業名（日本語）＆ 株価データ取得ロジック
# ==============================================================================
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_jp_company_name(code: str) -> str:
    """
    東証の証券コードから日本語の正式企業名を取得する。
    1. 内蔵プリセット辞書を確認
    2. Yahoo!ファイナンス日本版の公開ページタイトルから日本語社名を抽出
    """
    clean_code = code.strip().upper().replace(".T", "")
    if clean_code in PRESET_STOCKS:
        return PRESET_STOCKS[clean_code][0]

    url = f"https://finance.yahoo.co.jp/quote/{clean_code}.T"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as res:
            page_html = res.read().decode("utf-8", errors="ignore")
        # 例: <title>(株)村田製作所【6981】：株価・株式情報 - Yahoo!ファイナンス</title>
        match = re.search(r"<title>(.*?)【" + re.escape(clean_code) + r"】", page_html)
        if match:
            jp_name = html.unescape(match.group(1)).strip()
            if jp_name:
                return jp_name
    except Exception:
        pass
    return ""


def normalize_yf_df(df: pd.DataFrame) -> pd.DataFrame:
    """yfinanceのバージョン差異（MultiIndex等）を吸収して標準DataFrameに整える"""
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


@st.cache_data(ttl=300, show_spinner=False)
def fetch_stock_quote(code: str) -> dict:
    """
    指定された証券コード（例: '7203'）の東証株価情報（現在値・前日終値・四本値・企業名）を取得する。
    無料データ仕様により、市場開場中は約15〜20分遅れの株価となります。
    """
    clean_code = code.strip().upper().replace(".T", "")
    if not clean_code:
        return {"ok": False, "error": "4桁の証券コードを入力してください。"}

    ticker_symbol = f"{clean_code}.T"
    try:
        ticker = yf.Ticker(ticker_symbol)
        hist = normalize_yf_df(ticker.history(period="5d", interval="1d"))
        if hist.empty:
            return {"ok": False, "error": f"証券コード「{clean_code}」の株価データが見つかりません。4桁の数字が正しいか確認してください。"}

        latest_row = hist.iloc[-1]
        current_price = int(round(float(latest_row["Close"])))
        open_price = int(round(float(latest_row["Open"])))
        high_price = int(round(float(latest_row["High"])))
        low_price = int(round(float(latest_row["Low"])))

        if len(hist) >= 2:
            prev_close = int(round(float(hist.iloc[-2]["Close"])))
        else:
            prev_close = open_price

        # 日本語企業名の取得（プリセット → Yahoo!ファイナンス日本版 → yfinance英語名）
        jp_name = fetch_jp_company_name(clean_code)
        if clean_code in PRESET_STOCKS:
            company_name = PRESET_STOCKS[clean_code][0]
            sector = PRESET_STOCKS[clean_code][1]
        elif jp_name:
            company_name = jp_name
            sector = "東証上場"
        else:
            info = {}
            try:
                info = ticker.info or {}
            except Exception:
                info = {}
            company_name = info.get("longName") or info.get("shortName") or f"東証銘柄 ({clean_code})"
            sector = info.get("sector") or "東証上場"

        last_dt = hist.index[-1].strftime("%Y-%m-%d")
        return {
            "ok": True,
            "code": clean_code,
            "name": company_name,
            "sector": sector,
            "price": current_price,
            "prev_close": prev_close,
            "open": open_price,
            "high": high_price,
            "low": low_price,
            "last_date": last_dt,
        }
    except Exception as e:
        return {"ok": False, "error": f"株価取得中に通信エラーが発生しました: {e}"}


@st.cache_data(ttl=300, show_spinner=False)
def fetch_stock_chart(code: str, timeframe: str) -> pd.DataFrame:
    """チャート描画用の過去時系列データを取得する"""
    clean_code = code.strip().upper().replace(".T", "")
    ticker_symbol = f"{clean_code}.T"
    mapping = {
        "1日（5分足）": ("1d", "5m"),
        "5日（15分足）": ("5d", "15m"),
        "1ヶ月（日足）": ("1mo", "1d"),
        "3ヶ月（日足）": ("3mo", "1d"),
        "1年（日足）": ("1y", "1d"),
    }
    period, interval = mapping.get(timeframe, ("3mo", "1d"))
    try:
        ticker = yf.Ticker(ticker_symbol)
        df = normalize_yf_df(ticker.history(period=period, interval=interval))
        if df.empty:
            return pd.DataFrame()
        df["MA5"] = df["Close"].rolling(window=5).mean()
        df["MA20"] = df["Close"].rolling(window=20).mean()
        return df
    except Exception:
        return pd.DataFrame()


def fetch_multiple_prices(codes: list[str]) -> dict[str, int]:
    """保有銘柄など複数コードの最新終値をまとめて取得する"""
    prices = {}
    for c in codes:
        q = fetch_stock_quote(c)
        if q.get("ok"):
            prices[c] = q["price"]
    return prices


# ==============================================================================
# データ永続化ロジック（生徒・班ごとのJSON自動保存 ＋ バックアップ復元）
# ==============================================================================
def ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_account_id(raw_id: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zぁ-んァ-ヶ一-龠_-]", "_", raw_id.strip())
    return cleaned or "1A_group1"


def get_account_path(account_id: str) -> Path:
    ensure_data_dir()
    return DATA_DIR / f"{sanitize_account_id(account_id)}.json"


def list_existing_accounts() -> list[str]:
    ensure_data_dir()
    files = sorted(DATA_DIR.glob("*.json"))
    names = [f.stem for f in files]
    return names if names else ["1年A組_1班"]


def create_default_account_data(display_name: str) -> dict:
    today_str = date.today().isoformat()
    end_str = (date.today() + timedelta(days=DEFAULT_DAYS)).isoformat()
    return {
        "display_name": display_name,
        "initial_cash": INITIAL_CASH,
        "cash": INITIAL_CASH,
        "start_date": today_str,
        "end_date": end_str,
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
                return json.load(f)
        except Exception:
            pass
    data = create_default_account_data(account_id)
    save_account_data(account_id, data)
    return data


def save_account_data(account_id: str, data: dict):
    path = get_account_path(account_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def delete_account_data(account_id: str):
    path = get_account_path(account_id)
    if path.exists():
        path.unlink()


def update_asset_history(data: dict, total_asset: int, stock_value: int):
    today_str = date.today().isoformat()
    entry = {
        "date": today_str,
        "total_asset": int(total_asset),
        "cash": int(data["cash"]),
        "stock_value": int(stock_value),
    }
    history = data.get("history", [])
    for idx, item in enumerate(history):
        if item["date"] == today_str:
            history[idx] = entry
            break
    else:
        history.append(entry)
    data["history"] = sorted(history, key=lambda x: x["date"])


# ==============================================================================
# CSVエクスポート生成
# ==============================================================================
def build_submission_csv(data: dict, total_asset: int, stock_value: int) -> bytes:
    profit_loss = total_asset - data["initial_cash"]
    profit_rate = (profit_loss / data["initial_cash"]) * 100

    summary_rows = [
        ["生徒・グループ名", data["display_name"]],
        ["運用期間", f"{data['start_date']} ～ {data['end_date']}"],
        ["出力日", date.today().isoformat()],
        ["初期資金", data["initial_cash"]],
        ["現在総資産", total_asset],
        ["現金残高", data["cash"]],
        ["保有株式評価額", stock_value],
        ["通算損益", profit_loss],
        ["通算損益率", f"{profit_rate:.2f}%"],
        [],
        ["日時", "日付", "売買", "証券コード", "企業名", "株数", "約定単価", "約定金額", "投資理由メモ"],
    ]

    for tx in data.get("transactions", []):
        summary_rows.append([
            tx.get("timestamp", ""),
            tx.get("date", ""),
            "購入" if tx.get("type") == "BUY" else "売却",
            tx.get("code", ""),
            tx.get("name", ""),
            tx.get("shares", 0),
            tx.get("price", 0),
            tx.get("total", 0),
            tx.get("memo", ""),
        ])

    df_out = pd.DataFrame(summary_rows)
    return df_out.to_csv(index=False, header=False).encode("utf-8-sig")


# ==============================================================================
# メインUI構築
# ==============================================================================
def main():
    st.set_page_config(
        page_title="授業用 株式投資シミュレーター（現実株価連動）",
        page_icon="📈",
        layout="wide",
    )

    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
        div[data-testid="stMetric"] {
            background-color: #f8fafc;
            border: 1px solid #e2e8f0;
            padding: 12px 16px;
            border-radius: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------------------
    # サイドバー：生徒・班アカウント管理 ＆ 授業期間設定 ＆ バックアップ
    # --------------------------------------------------------------------------
    with st.sidebar:
        st.header("🏫 授業アカウント・設定")

        existing_accounts = list_existing_accounts()
        if "current_account_id" not in st.session_state:
            st.session_state.current_account_id = existing_accounts[0]

        selected_acc = st.selectbox(
            "生徒・班を選択",
            options=existing_accounts,
            index=existing_accounts.index(st.session_state.current_account_id)
            if st.session_state.current_account_id in existing_accounts
            else 0,
        )
        st.session_state.current_account_id = selected_acc

        with st.expander("➕ 新しい生徒・班を追加する"):
            new_acc_name = st.text_input("新しいクラス・班名", placeholder="例: 1年A組_2班")
            if st.button("新規作成して切り替え", use_container_width=True):
                if new_acc_name.strip():
                    acc_id = sanitize_account_id(new_acc_name)
                    if not get_account_path(acc_id).exists():
                        save_account_data(acc_id, create_default_account_data(new_acc_name.strip()))
                    st.session_state.current_account_id = acc_id
                    st.rerun()

        data = load_account_data(st.session_state.current_account_id)

        st.divider()
        st.subheader("💾 データの保存・復元（重要）")
        st.caption("無料クラウドは一定時間アクセスがないとサーバー上のデータが初期化されるため、授業の終わりに保存してください。")

        backup_json_bytes = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        st.download_button(
            label="📥 今日のデータを保存 (JSON)",
            data=backup_json_bytes,
            file_name=f"stock_backup_{sanitize_account_id(data['display_name'])}_{date.today().isoformat()}.json",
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
                            st.session_state.current_account_id = acc_id
                            st.success("データを復元しました！")
                            st.rerun()
                        else:
                            st.error("有効なバックアップファイルではありません。")
                    except Exception as e:
                        st.error(f"読み込みに失敗しました: {e}")

        st.divider()
        st.subheader("📅 運用期間設定（3ヶ月）")
        start_d = st.date_input("開始日", value=date.fromisoformat(data["start_date"]))
        end_d = st.date_input("終了日", value=date.fromisoformat(data["end_date"]))
        if start_d.isoformat() != data["start_date"] or end_d.isoformat() != data["end_date"]:
            data["start_date"] = start_d.isoformat()
            data["end_date"] = end_d.isoformat()
            save_account_data(st.session_state.current_account_id, data)

        today_d = date.today()
        remaining_days = (end_d - today_d).days
        is_expired = remaining_days < 0

        if is_expired:
            st.error("⏰ シミュレーション期間が終了しました（売買ロック中）")
        else:
            st.info(f"⏳ 残り期間: **{remaining_days} 日**（終了日: {end_d.strftime('%Y/%m/%d')}）")

        st.divider()
        if st.button("🔄 株価キャッシュを強制更新", use_container_width=True, help="最新のYahoo!ファイナンスデータを再取得します"):
            st.cache_data.clear()
            st.toast("株価データを最新化しました！", icon="✅")
            st.rerun()

        with st.expander("⚠️ データ初期化・班の削除"):
            st.caption("初期資金500万円・取引履歴ゼロの状態に戻します。")
            if st.button("この班のデータをリセット", type="secondary", use_container_width=True):
                fresh = create_default_account_data(data["display_name"])
                save_account_data(st.session_state.current_account_id, fresh)
                st.rerun()

            st.markdown("---")
            st.caption("間違えて作成した班や不要になった班をリストから完全に削除します。")
            confirm_delete = st.checkbox(
                f"「{data['display_name']}」を完全に削除する",
                key=f"confirm_del_{st.session_state.current_account_id}",
            )
            if st.button(
                "🗑️ この班を削除する",
                type="primary",
                disabled=not confirm_delete,
                use_container_width=True,
            ):
                delete_account_data(st.session_state.current_account_id)
                remaining_accounts = list_existing_accounts()
                st.session_state.current_account_id = remaining_accounts[0]
                st.toast("班を削除しました。", icon="🗑️")
                st.rerun()

    # --------------------------------------------------------------------------
    # 保有銘柄の最新株価評価 ＆ 上部ダッシュボード
    # --------------------------------------------------------------------------
    portfolio = data.get("portfolio", {})
    owned_codes = [c for c, pos in portfolio.items() if pos.get("shares", 0) > 0]

    if owned_codes:
        latest_prices = fetch_multiple_prices(owned_codes)
        for c, new_p in latest_prices.items():
            portfolio[c]["last_price"] = new_p
        save_account_data(st.session_state.current_account_id, data)

    stock_value = sum(
        pos["shares"] * pos.get("last_price", int(pos["avg_price"]))
        for pos in portfolio.values()
        if pos.get("shares", 0) > 0
    )
    total_asset = int(data["cash"] + stock_value)
    profit_loss = total_asset - data["initial_cash"]
    profit_rate = (profit_loss / data["initial_cash"]) * 100

    update_asset_history(data, total_asset, stock_value)
    save_account_data(st.session_state.current_account_id, data)

    st.title(f"📈 株式投資シミュレーター（現実株価連動）｜ {data['display_name']}")
    st.caption("東証上場企業の実際の株価・チャート（Yahoo!ファイナンス連動・約15〜20分遅れ）を使って仮想資金500万円で売買できます。")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("総資産（現金＋株式）", f"¥{total_asset:,}", f"{profit_loss:+,}円 ({profit_rate:+.2f}%)")
    col2.metric("現金残高（買付余力）", f"¥{data['cash']:,}")
    col3.metric("保有株式 評価額", f"¥{stock_value:,}", f"保有銘柄数: {len(owned_codes)}社")
    col4.metric("初期資金", f"¥{data['initial_cash']:,}", f"残り {max(0, remaining_days)} 日")

    if is_expired:
        st.warning("シミュレーション期間（3ヶ月）が終了しているため、新規の売買はロックされています。「取引履歴・提出」タブからCSVをダウンロードしてください。")

    # --------------------------------------------------------------------------
    # メインタブ構成
    # --------------------------------------------------------------------------
    tab_trade, tab_portfolio, tab_history = st.tabs([
        "📊 現実チャート・株式売買",
        "💼 ポートフォリオ・資産推移",
        "📝 取引履歴・提出用CSV出力",
    ])

    # ==========================================================================
    # タブ1: 現実チャート・株式売買
    # ==========================================================================
    with tab_trade:
        left_col, right_col = st.columns([1.6, 1.0], gap="large")

        with left_col:
            st.subheader("1. 上場企業を選択（全上場企業対応）")
            sel_mode = st.radio(
                "銘柄の選び方",
                ["主要銘柄プリセットから選ぶ", "証券コード（4桁）を直接入力して全上場企業から検索"],
                horizontal=True,
                label_visibility="collapsed",
            )

            if sel_mode == "主要銘柄プリセットから選ぶ":
                preset_options = [f"{code}｜{info[0]}（{info[1]}）" for code, info in PRESET_STOCKS.items()]
                chosen_label = st.selectbox("東証プライム主要銘柄", preset_options)
                target_code = chosen_label.split("｜")[0]
            else:
                target_code = st.text_input(
                    "東証の証券コード（4桁）を入力してEnter（例: 3697 SHIFT, 6178 日本郵政, 9602 東宝）",
                    value="7203",
                    max_chars=5,
                ).strip()

            quote = fetch_stock_quote(target_code)

            if not quote.get("ok"):
                st.error(quote.get("error", "銘柄を取得できませんでした。"))
            else:
                diff = quote["price"] - quote["prev_close"]
                diff_pct = (diff / quote["prev_close"] * 100) if quote["prev_close"] > 0 else 0
                color_badge = "🟢" if diff >= 0 else "🔴"

                st.markdown(f"### {quote['code']}　{quote['name']} `{quote['sector']}`")
                q1, q2, q3, q4 = st.columns(4)
                q1.metric("現在株価", f"¥{quote['price']:,}", f"{diff:+,}円 ({diff_pct:+.2f}%)")
                q2.metric("始値", f"¥{quote['open']:,}")
                q3.metric("高値", f"¥{quote['high']:,}")
                q4.metric("安値", f"¥{quote['low']:,}")

                timeframe = st.selectbox(
                    "チャート時間足",
                    ["3ヶ月（日足）", "1ヶ月（日足）", "1年（日足）", "5日（15分足）", "1日（5分足）"],
                    index=0,
                )

                df_chart = fetch_stock_chart(quote["code"], timeframe)
                if df_chart.empty:
                    st.info("この時間足のチャートデータは現在取得できませんでした。")
                else:
                    if HAS_PLOTLY:
                        fig = go.Figure()
                        fig.add_trace(
                            go.Candlestick(
                                x=df_chart.index,
                                open=df_chart["Open"],
                                high=df_chart["High"],
                                low=df_chart["Low"],
                                close=df_chart["Close"],
                                name="株価（四本値）",
                                increasing_line_color="#059669",
                                decreasing_line_color="#e11d48",
                            )
                        )
                        if "MA5" in df_chart.columns:
                            fig.add_trace(
                                go.Scatter(
                                    x=df_chart.index,
                                    y=df_chart["MA5"],
                                    mode="lines",
                                    name="5日移動平均 (MA5)",
                                    line=dict(color="#f59e0b", width=1.5),
                                )
                            )
                        if "MA20" in df_chart.columns:
                            fig.add_trace(
                                go.Scatter(
                                    x=df_chart.index,
                                    y=df_chart["MA20"],
                                    mode="lines",
                                    name="20日移動平均 (MA20)",
                                    line=dict(color="#6366f1", width=1.5, dash="dot"),
                                )
                            )
                        fig.update_layout(
                            height=420,
                            margin=dict(l=10, r=10, t=20, b=10),
                            xaxis_rangeslider_visible=False,
                            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                            yaxis_title="株価 (円)",
                        )
                        st.plotly_chart(fig, use_container_width=True)
                    else:
                        st.line_chart(df_chart[["Close", "MA5", "MA20"]].dropna(how="all"))

                st.caption(f"{color_badge} データ基準日: {quote['last_date']}（Yahoo!ファイナンス連動）")

        with right_col:
            st.subheader("2. 売買注文パネル")
            if not quote.get("ok"):
                st.info("有効な銘柄を選択すると注文できます。")
            else:
                owned_shares = portfolio.get(quote["code"], {}).get("shares", 0)
                max_buy_shares = data["cash"] // quote["price"] if quote["price"] > 0 else 0

                st.write(f"**対象銘柄:** {quote['code']} {quote['name']}")
                st.write(f"**現在株価:** ¥{quote['price']:,} / 株")
                st.write(f"**現在の保有株数:** {owned_shares:,} 株　｜　**買付可能上限:** {max_buy_shares:,} 株")

                order_side = st.radio("注文種別", ["買い注文（BUY）", "売り注文（SELL）"], horizontal=True)
                is_buy = order_side.startswith("買い")

                default_qty = 100 if (is_buy and max_buy_shares >= 100) else (owned_shares if not is_buy and owned_shares > 0 else 1)
                shares = st.number_input("注文株数（1株単位で設定可能）", min_value=1, step=10, value=max(1, int(default_qty)))

                est_total = int(shares * quote["price"])
                st.metric("概算約定金額（手数料無料）", f"¥{est_total:,}")

                memo = st.text_input(
                    "投資理由メモ（振り返り・提出用）",
                    placeholder="例：業績が好調で今後の成長が期待できるため",
                )

                can_execute = True
                if is_expired:
                    st.error("期間終了のため売買できません。")
                    can_execute = False
                elif is_buy and est_total > data["cash"]:
                    st.error("現金残高が不足しています。")
                    can_execute = False
                elif not is_buy and shares > owned_shares:
                    st.error(f"保有株数（{owned_shares:,}株）を超えています。")
                    can_execute = False

                btn_label = f"{'購入' if is_buy else '売却'}を確定する（¥{est_total:,}）"
                if st.button(btn_label, type="primary", disabled=not can_execute, use_container_width=True):
                    if is_buy:
                        data["cash"] -= est_total
                        pos = portfolio.get(
                            quote["code"],
                            {"name": quote["name"], "sector": quote["sector"], "shares": 0, "avg_price": 0.0, "last_price": quote["price"]},
                        )
                        new_shares = pos["shares"] + int(shares)
                        new_avg = ((pos["shares"] * pos["avg_price"]) + est_total) / new_shares
                        pos["shares"] = new_shares
                        pos["avg_price"] = new_avg
                        pos["last_price"] = quote["price"]
                        portfolio[quote["code"]] = pos
                    else:
                        data["cash"] += est_total
                        pos = portfolio[quote["code"]]
                        pos["shares"] -= int(shares)
                        pos["last_price"] = quote["price"]
                        if pos["shares"] <= 0:
                            del portfolio[quote["code"]]

                    data["portfolio"] = portfolio
                    data["transactions"].append({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "date": date.today().isoformat(),
                        "type": "BUY" if is_buy else "SELL",
                        "code": quote["code"],
                        "name": quote["name"],
                        "shares": int(shares),
                        "price": quote["price"],
                        "total": est_total,
                        "memo": memo.strip(),
                    })

                    new_stock_val = sum(
                        p["shares"] * p.get("last_price", int(p["avg_price"]))
                        for p in portfolio.values()
                    )
                    update_asset_history(data, int(data["cash"] + new_stock_val), int(new_stock_val))
                    save_account_data(st.session_state.current_account_id, data)
                    st.success(f"{quote['name']} を {shares:,}株 {'購入' if is_buy else '売却'}しました！")
                    st.rerun()

    # ==========================================================================
    # タブ2: ポートフォリオ・資産推移
    # ==========================================================================
    with tab_portfolio:
        st.subheader("📈 総資産の推移グラフ")
        hist_list = data.get("history", [])
        if hist_list:
            df_hist = pd.DataFrame(hist_list).set_index("date")
            df_hist_disp = df_hist[["total_asset", "cash", "stock_value"]].rename(
                columns={
                    "total_asset": "総資産",
                    "cash": "現金残高",
                    "stock_value": "保有株式評価額",
                }
            )
            st.line_chart(df_hist_disp)

        st.divider()
        st.subheader("💼 保有銘柄一覧（最新株価でリアルタイム評価）")
        if not owned_codes:
            st.info("現在保有している銘柄はありません。「現実チャート・株式売買」タブから購入してみましょう。")
        else:
            rows = []
            for code, pos in portfolio.items():
                if pos.get("shares", 0) <= 0:
                    continue
                cur_p = pos.get("last_price", int(pos["avg_price"]))
                eval_val = cur_p * pos["shares"]
                cost_val = pos["avg_price"] * pos["shares"]
                pl = eval_val - cost_val
                pl_pct = (pl / cost_val * 100) if cost_val > 0 else 0
                rows.append({
                    "コード": code,
                    "企業名": pos["name"],
                    "業種": pos.get("sector", "-"),
                    "保有株数": f"{pos['shares']:,}株",
                    "平均取得単価": f"¥{pos['avg_price']:,.1f}",
                    "現在株価": f"¥{cur_p:,}",
                    "評価額": f"¥{eval_val:,}",
                    "含み損益": f"{pl:+,.0f}円 ({pl_pct:+.2f}%)",
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # ==========================================================================
    # タブ3: 取引履歴・提出用CSV出力
    # ==========================================================================
    with tab_history:
        st.subheader("📤 提出用レポート（CSV）のダウンロード")
        st.write("総資産・通算損益の成績サマリーと、すべての取引履歴・投資理由メモをExcel対応CSVで出力します。")

        csv_bytes = build_submission_csv(data, total_asset, stock_value)
        st.download_button(
            label="📥 提出用CSVをダウンロード",
            data=csv_bytes,
            file_name=f"投資シミュレーション提出_{data['display_name']}_{date.today().isoformat()}.csv",
            mime="text/csv",
            type="primary",
        )

        st.divider()
        st.subheader("📝 取引履歴一覧")
        txs = data.get("transactions", [])
        if not txs:
            st.info("まだ取引履歴がありません。")
        else:
            tx_rows = []
            for tx in reversed(txs):
                tx_rows.append({
                    "日時": tx.get("timestamp", tx.get("date", "")),
                    "売買": "購入" if tx.get("type") == "BUY" else "売却",
                    "コード": tx.get("code", ""),
                    "企業名": tx.get("name", ""),
                    "株数": f"{tx.get('shares', 0):,}株",
                    "約定単価": f"¥{tx.get('price', 0):,}",
                    "約定金額": f"¥{tx.get('total', 0):,}",
                    "投資理由メモ": tx.get("memo", ""),
                })
            st.dataframe(pd.DataFrame(tx_rows), use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
