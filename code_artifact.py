"""
授業用 株式投資シミュレーター（現実株価連動版 / Streamlit + yfinance）
- 共有URLアクセス時の「班未選択スタート画面」搭載（他の班への誤ログインを完全防止）
- アドレスバーへの認証トークン非表示化（URLをコピーして共有してもログイン状態が漏れない安全設計）
- Googleスプレッドシート（GAS）連携によるクラウド完全自動保存・自動復元対応
- 東証の全上場企業（約4,000社）＆ 米国株（NYSE・NASDAQ）の実際の株価とチャートに自動連動
- ドル円為替レート（USDJPY=X）自動取得による日本円換算売買対応
- 企業名（名称）検索 ＆ 証券コード・ティッカー検索 ＆ 主要銘柄プリセットに対応
- ワンクリック株数計算（100万円分・余力の半分・MAX・±10株）＆ お気に入り機能搭載
- チャート上の平均取得単価（買値）ライン表示 ＆ 2〜4社の値動き比較チャート搭載
- ポートフォリオ構成ドーナツ円グラフ ＆ 全30種類の投資スタイル・バッジ（称号）自動判定機能搭載
- 班の作成時の数字4桁暗証番号必須化 ＆ 専用ブックマークURL発行機能
- クラス内ランキング ＆ 教員用管理メニュー（運用期間の一括・個別設定、アカウント削除、一括ZIPバックアップ・復元、チーム名変更、暗証番号確認）搭載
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
CLOUD_CONFIG_PATH = DATA_DIR / "_cloud_config.json"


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

# プルダウンからすぐ選べる主要銘柄プリセット（日本株）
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
# 企業名取得・名称検索・クラウド自動保存（Google Apps Script連携）ヘルパー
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

    if market_filter in ("ALL", "US"):
        for code, name in US_STOCK_NAMES.items():
            if q_lower in name.lower() or q_lower == code.lower():
                results.append((code, name))
                seen_codes.add(code)

    if market_filter in ("ALL", "JP"):
        for code, name in JP_STOCK_NAMES.items():
            if q_lower in name.lower() or q_lower == code.lower():
                results.append((code, name))
                seen_codes.add(code)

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


def get_cloud_sync_url() -> str:
    """Streamlit Secrets またはローカル設定からクラウド自動保存URL（GAS WebアプリURL）を取得する"""
    try:
        secret_url = str(st.secrets.get("CLOUD_SYNC_URL", "")).strip()
        if secret_url.startswith("http"):
            return secret_url
    except Exception:
        pass

    ensure_data_dir()
    if CLOUD_CONFIG_PATH.exists():
        try:
            with open(CLOUD_CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            local_url = str(cfg.get("cloud_sync_url", "")).strip()
            if local_url.startswith("http"):
                return local_url
        except Exception:
            pass
    return ""


def save_local_cloud_sync_url(url: str) -> None:
    """教員メニューから入力されたクラウド同期URLをローカル設定にも保存する"""
    ensure_data_dir()
    with open(CLOUD_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"cloud_sync_url": url.strip()}, f, ensure_ascii=False, indent=2)


def _post_to_cloud_api(payload: dict, timeout: float = 8.0) -> dict | None:
    """Google Apps Script WebアプリにJSONデータを送信し、結果を受け取る"""
    url = get_cloud_sync_url()
    if not url:
        return None
    try:
        body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "User-Agent": "Mozilla/5.0",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_text = resp.read().decode("utf-8", errors="ignore").strip()
        if raw_text:
            return json.loads(raw_text)
    except Exception as e:
        st.session_state.last_cloud_error = str(e)
    return None


def sync_all_from_cloud(force: bool = False) -> bool:
    """クラウド（Googleスプレッドシート）から全班データ・教員設定を取得してローカルへ復元する"""
    url = get_cloud_sync_url()
    if not url:
        return False
    if not force and st.session_state.get("cloud_synced_once", False):
        return True

    res = _post_to_cloud_api({"action": "load_all"}, timeout=10.0)
    if not res or not res.get("ok"):
        return False

    ensure_data_dir()
    records = res.get("accounts", {})
    if isinstance(records, dict):
        for raw_id, acc_obj in records.items():
            if raw_id == "_teacher_config" and isinstance(acc_obj, dict):
                existing_tcfg = load_teacher_config()
                merged_tcfg = {**existing_tcfg, **acc_obj}
                with open(TEACHER_CONFIG_PATH, "w", encoding="utf-8") as f:
                    json.dump(merged_tcfg, f, ensure_ascii=False, indent=2)
                continue

            if isinstance(acc_obj, dict) and "cash" in acc_obj and "portfolio" in acc_obj:
                clean_id = sanitize_account_id(raw_id)
                if "favorites" not in acc_obj or not isinstance(acc_obj["favorites"], list):
                    acc_obj["favorites"] = []
                if "unlocked_badges" not in acc_obj or not isinstance(acc_obj["unlocked_badges"], list):
                    acc_obj["unlocked_badges"] = []
                path = DATA_DIR / f"{clean_id}.json"
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(acc_obj, f, ensure_ascii=False, indent=2)

    st.session_state.cloud_synced_once = True
    st.session_state.last_cloud_error = ""
    return True


def push_account_to_cloud(account_id: str, data: dict) -> bool:
    """特定の班データをクラウド（Googleスプレッドシート）に即時保存する"""
    if not get_cloud_sync_url():
        return False
    res = _post_to_cloud_api(
        {
            "action": "save_account",
            "account_id": account_id,
            "display_name": data.get("display_name", account_id),
            "updated_at": now_jst().strftime("%Y-%m-%d %H:%M:%S"),
            "data": data,
        },
        timeout=8.0,
    )
    ok = bool(res and res.get("ok"))
    if ok:
        st.session_state.last_cloud_error = ""
    return ok


def delete_account_from_cloud(account_id: str) -> None:
    """クラウド側から指定された班のデータを削除する"""
    if not get_cloud_sync_url():
        return
    _post_to_cloud_api({"action": "delete_account", "account_id": account_id}, timeout=6.0)


def sanitize_account_id(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return cleaned or "default_group"


def make_auth_token(identifier: str, secret: str) -> str:
    """ブックマークアクセス時にログイン状態を安全に検証するトークンを生成する"""
    raw = f"classroom_stock_sim_auth_v1:{identifier}:{secret}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def get_account_path(account_id: str) -> Path:
    ensure_data_dir()
    return DATA_DIR / f"{account_id}.json"


def list_existing_accounts() -> list[str]:
    ensure_data_dir()
    files = sorted(DATA_DIR.glob("*.json"))
    return [f.stem for f in files if not f.stem.startswith("_")]


def load_teacher_config() -> dict:
    """教員用設定（パスワード・デフォルト運用期間など）を読み込む"""
    ensure_data_dir()
    if TEACHER_CONFIG_PATH.exists():
        try:
            with open(TEACHER_CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if isinstance(cfg, dict):
                return cfg
        except Exception:
            pass
    return {}


def save_teacher_config(cfg: dict) -> None:
    """教員用設定をローカルおよびクラウドに保存する"""
    ensure_data_dir()
    with open(TEACHER_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    if get_cloud_sync_url():
        _post_to_cloud_api(
            {
                "action": "save_account",
                "account_id": "_teacher_config",
                "display_name": "教員設定",
                "updated_at": now_jst().strftime("%Y-%m-%d %H:%M:%S"),
                "data": cfg,
            },
            timeout=6.0,
        )


def load_teacher_password() -> str:
    """教員用管理メニューのパスワードを取得する（未設定時は空文字）"""
    return str(load_teacher_config().get("password", "")).strip()


def save_teacher_password(password: str) -> None:
    """教員用管理メニューのパスワードをローカルおよびクラウドに保存する"""
    cfg = load_teacher_config()
    cfg["password"] = password.strip()
    save_teacher_config(cfg)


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
    """ZIPファイル内の全班JSONデータを一括復元し、クラウドにも同期する"""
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
                save_account_data(acc_id, parsed, sync_cloud=True)
                restored_count += 1
    return restored_count


def create_default_account_data(display_name: str, pin: str = "") -> dict:
    today_d = today_jst()
    t_cfg = load_teacher_config()
    today_str = str(t_cfg.get("default_start_date") or today_d.isoformat())
    end_str = str(t_cfg.get("default_end_date") or (today_d + timedelta(days=DEFAULT_DAYS)).isoformat())
    return {
        "display_name": display_name,
        "pin": pin,
        "initial_cash": INITIAL_CASH,
        "cash": INITIAL_CASH,
        "start_date": today_str,
        "end_date": end_str,
        "favorites": [],
        "unlocked_badges": [],
        "portfolio": {},
        "transactions": [],
        "history": [
            {"date": today_d.isoformat(), "total_asset": INITIAL_CASH, "cash": INITIAL_CASH, "stock_value": 0}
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
                if "unlocked_badges" not in data or not isinstance(data["unlocked_badges"], list):
                    data["unlocked_badges"] = []
                return data
        except Exception:
            pass
    default_data = create_default_account_data(account_id, pin="")
    save_account_data(account_id, default_data, sync_cloud=False)
    return default_data


def save_account_data(account_id: str, data: dict, sync_cloud: bool = True) -> None:
    path = get_account_path(account_id)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    if sync_cloud:
        push_account_to_cloud(account_id, data)


def delete_account_data(account_id: str) -> None:
    path = get_account_path(account_id)
    if path.exists():
        path.unlink()
    delete_account_from_cloud(account_id)


def normalize_team_name(name: str) -> str:
    """比較用にチーム名を正規化する（空白・記号ゆれ除去・小文字化）"""
    return re.sub(r"[\s　_]+", "", name.strip()).lower()


def is_duplicate_team_name(candidate_name: str, exclude_account_id: str = "") -> bool:
    """既存の班とチーム名（またはID）が重複しているかチェックする（クラウド最新状態も反映）"""
    if get_cloud_sync_url():
        sync_all_from_cloud(force=True)

    cand_id = sanitize_account_id(candidate_name)
    cand_norm = normalize_team_name(candidate_name)

    for acc_id in list_existing_accounts():
        if exclude_account_id and acc_id == exclude_account_id:
            continue
        if acc_id.lower() == cand_id.lower():
            return True
        acc_data = load_account_data(acc_id)
        existing_disp = str(acc_data.get("display_name", acc_id))
        if existing_disp.strip() == candidate_name.strip():
            return True
        if cand_norm and normalize_team_name(existing_disp) == cand_norm:
            return True
    return False


def rename_account(old_id: str, new_display_name: str) -> tuple[bool, str, str]:
    """班のチーム名を変更し、必要に応じてファイルIDとクラウドデータも安全に移行する"""
    clean_display = new_display_name.strip()
    if not clean_display:
        return False, old_id, "新しいチーム名を入力してください。"

    if is_duplicate_team_name(clean_display, exclude_account_id=old_id):
        return False, old_id, f"「{clean_display}」はすでに他の班で使用されているため変更できません。"

    new_id = sanitize_account_id(clean_display)
    acc_data = load_account_data(old_id)
    acc_data["display_name"] = clean_display
    save_account_data(new_id, acc_data, sync_cloud=True)
    if new_id != old_id:
        delete_account_data(old_id)

    return True, new_id, f"チーム名を「{clean_display}」に変更しました！"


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
        "#94a3b8",
        "#2563eb",
        "#10b981",
        "#f59e0b",
        "#8b5cf6",
        "#ec4899",
        "#06b6d4",
        "#f97316",
        "#14b8a6",
        "#6366f1",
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


def build_comparison_chart(series_list: list[dict], period_label: str) -> go.Figure:
    """複数企業の株価変化率（%）を基準日=0%として重ねて比較する折れ線グラフを作成する"""
    all_dates: set[str] = set()
    for item in series_list:
        all_dates.update(item["pct_map"].keys())
    sorted_dates = sorted(all_dates)

    palette = ["#2563eb", "#10b981", "#f59e0b", "#ec4899"]
    fig = go.Figure()

    for idx, item in enumerate(series_list):
        pct_map = item["pct_map"]
        y_vals = [pct_map.get(d, None) for d in sorted_dates]
        latest_pct = item["latest_pct"]
        color = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=sorted_dates,
                y=y_vals,
                mode="lines",
                name=f"{item['name']} ({item['code']}) [{latest_pct:+.2f}%]",
                line=dict(color=color, width=2.6),
                connectgaps=True,
            )
        )

    fig.add_hline(
        y=0,
        line_dash="dash",
        line_color="#94a3b8",
        annotation_text="基準日 (0%)",
        annotation_position="top left",
    )

    fig.update_layout(
        title=dict(
            text=f"株価変化率（％）の比較チャート【{period_label}】",
            font=dict(size=15),
            x=0,
            xanchor="left",
            y=0.98,
            yanchor="top",
        ),
        height=430,
        margin=dict(l=10, r=10, t=85, b=35),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        yaxis=dict(ticksuffix="%", tickformat="+.1f", title="期間内の変化率 (%)"),
        hovermode="x unified",
    )
    return fig


def evaluate_investment_badges(
    data: dict,
    held_codes: tuple[str, ...],
    total_asset: float,
    initial_cash: float,
    latest_prices: dict[str, float] | None = None,
) -> list[dict]:
    """取引履歴・保有状況・お気に入り・総資産から投資スタイル・バッジ（称号）を判定する"""
    tx_list: list[dict] = data.get("transactions", [])
    favorites: list[str] = data.get("favorites", [])
    portfolio: dict = data.get("portfolio", {})
    cash_val = float(data.get("cash", INITIAL_CASH))
    price_map = latest_prices or {}

    buy_txs = [tx for tx in tx_list if tx.get("type") == "購入"]
    sell_txs = [tx for tx in tx_list if tx.get("type") == "売却"]

    held_jp_count = sum(1 for c in held_codes if not is_us_stock(c))
    held_us_count = sum(1 for c in held_codes if is_us_stock(c))

    avg_cost_tracker: dict[str, tuple[int, float]] = {}
    buy_count_by_code: dict[str, int] = {}
    realized_profit_total = 0.0
    has_dip_buy = False
    has_trend_buy = False
    has_rest_market = False
    had_any_position = False
    has_smart_stop_loss = False
    has_hit_stock = False
    has_super_hit_stock = False
    has_big_gain_300k = False
    win_sell_count = 0
    total_sell_count = 0
    trade_dates: set[str] = set()

    for tx in tx_list:
        c = str(tx.get("code", "")).strip()
        sh = int(tx.get("shares", 0))
        pr = float(tx.get("price", 0.0))
        dt_day = str(tx.get("datetime", ""))[:10]
        if len(dt_day) == 10:
            trade_dates.add(dt_day)

        raw_memo = str(tx.get("memo", ""))
        cleaned_memo = re.sub(r"\[米国株.*?\]", "", raw_memo).strip()

        if tx.get("type") == "購入" and sh > 0:
            buy_count_by_code[c] = buy_count_by_code.get(c, 0) + 1
            cur_sh, cur_avg = avg_cost_tracker.get(c, (0, 0.0))
            if cur_sh > 0 and cur_avg > 0:
                if pr < cur_avg:
                    has_dip_buy = True
                elif pr > cur_avg:
                    has_trend_buy = True
            new_sh = cur_sh + sh
            new_avg = ((cur_sh * cur_avg) + (sh * pr)) / new_sh
            avg_cost_tracker[c] = (new_sh, new_avg)
            had_any_position = True
        elif tx.get("type") == "売却" and sh > 0:
            cur_sh, cur_avg = avg_cost_tracker.get(c, (0, pr))
            total_sell_count += 1
            if cur_avg > 0:
                trade_profit = (pr - cur_avg) * sh
                realized_profit_total += trade_profit
                if trade_profit >= 300_000:
                    has_big_gain_300k = True
                if pr > cur_avg:
                    win_sell_count += 1
                if pr < cur_avg and cleaned_memo:
                    has_smart_stop_loss = True
                gain_rate = (pr - cur_avg) / cur_avg
                if gain_rate >= 0.15:
                    has_hit_stock = True
                if gain_rate >= 0.30:
                    has_super_hit_stock = True
            avg_cost_tracker[c] = (max(0, cur_sh - sh), cur_avg)
            if had_any_position and sum(v[0] for v in avg_cost_tracker.values()) == 0:
                has_rest_market = True

    if had_any_position and len(held_codes) == 0:
        has_rest_market = True

    has_dca_buy = any(cnt >= 3 for cnt in buy_count_by_code.values())

    max_single_ratio = 0.0
    for c in held_codes:
        pos = portfolio.get(c, {})
        sh = int(pos.get("shares", 0))
        avg_p = float(pos.get("avg_price", 0.0))
        cur_p = float(price_map.get(c, avg_p))
        if avg_p > 0:
            hold_gain_rate = (cur_p - avg_p) / avg_p
            if hold_gain_rate >= 0.15:
                has_hit_stock = True
            if hold_gain_rate >= 0.30:
                has_super_hit_stock = True
            if sh > 0 and (cur_p - avg_p) * sh >= 300_000:
                has_big_gain_300k = True
        if total_asset > 0 and sh > 0:
            ratio = (cur_p * sh) / total_asset
            if ratio > max_single_ratio:
                max_single_ratio = ratio

    is_even_diversified = len(held_codes) >= 4 and total_asset > 0 and max_single_ratio <= 0.25

    today_d = today_jst()
    has_long_hold = False
    has_diamond_hand = False
    if held_codes:
        first_buy_date_by_code: dict[str, date] = {}
        for tx in buy_txs:
            c = str(tx.get("code", "")).strip()
            dt_raw = str(tx.get("datetime", ""))[:10]
            try:
                d_obj = date.fromisoformat(dt_raw)
                if c not in first_buy_date_by_code or d_obj < first_buy_date_by_code[c]:
                    first_buy_date_by_code[c] = d_obj
            except Exception:
                pass
        for c in held_codes:
            if c in first_buy_date_by_code:
                held_days = (today_d - first_buy_date_by_code[c]).days
                if held_days >= 14:
                    has_long_hold = True
                if held_days >= 30:
                    pos = portfolio.get(c, {})
                    avg_p = float(pos.get("avg_price", 0.0))
                    cur_p = float(price_map.get(c, avg_p))
                    if avg_p > 0 and (cur_p - avg_p) / avg_p >= 0.10:
                        has_diamond_hand = True

    user_memo_count = 0
    for tx in tx_list:
        raw_memo = str(tx.get("memo", ""))
        cleaned_memo = re.sub(r"\[米国株.*?\]", "", raw_memo).strip()
        if cleaned_memo:
            user_memo_count += 1

    cash_ratio_pct = (cash_val / total_asset * 100.0) if total_asset > 0 else 100.0
    stock_ratio_pct = 100.0 - cash_ratio_pct
    is_balanced_cash = len(held_codes) >= 3 and (25.0 <= cash_ratio_pct <= 50.0)
    is_aggressive_invest = len(held_codes) >= 1 and stock_ratio_pct >= 75.0
    is_global_investor = held_jp_count >= 1 and held_us_count >= 1 and len(held_codes) >= 4
    is_global_master = held_jp_count >= 3 and held_us_count >= 3 and len(held_codes) >= 10
    is_high_win_rate = total_sell_count >= 5 and (win_sell_count / total_sell_count) >= 0.80

    growth_pct = ((total_asset - initial_cash) / initial_cash * 100.0) if initial_cash > 0 else 0.0

    raw_badges = [
        {
            "icon": "🌱",
            "title": "投資家デビュー",
            "desc": "初めての株式購入を達成！",
            "condition": "株を1回以上購入する",
            "unlocked": len(buy_txs) >= 1,
        },
        {
            "icon": "🌊",
            "title": "継続は力なり",
            "desc": "複数回の授業にわたって継続的に相場をチェックして売買！",
            "condition": "3日以上の異なる日に売買取引を行う",
            "unlocked": len(trade_dates) >= 3,
        },
        {
            "icon": "📝",
            "title": "リサーチの達人",
            "desc": "自分の考えや根拠を丁寧にメモして投資を継続！",
            "condition": "投資理由メモを累計5回以上記入する",
            "unlocked": user_memo_count >= 5,
        },
        {
            "icon": "⭐",
            "title": "銘柄ウォッチャー",
            "desc": "多くの企業をお気に入りに登録して比較観察！",
            "condition": "お気に入り（★）に5社以上登録する",
            "unlocked": len(favorites) >= 5,
        },
        {
            "icon": "📉",
            "title": "押し目買いチャレンジャー",
            "desc": "株価が下がったタイミングを狙って平均取得単価を下げる買い増しを実践！",
            "condition": "保有中の銘柄を、平均取得単価より安い株価で追加購入する",
            "unlocked": has_dip_buy,
        },
        {
            "icon": "✂️",
            "title": "損切り（ロスカット）の勇者",
            "desc": "損失拡大を防ぐ勇気ある撤退と振り返りメモを実践！",
            "condition": "買値より安い株価で売却（損切り）し、理由メモを記入する",
            "unlocked": has_smart_stop_loss,
        },
        {
            "icon": "⚖️",
            "title": "リスク分散の鉄人",
            "desc": "1社に偏らず、4社以上にバランスよく資産を配分！",
            "condition": "4銘柄以上保有し、1社あたりの保有額を総資産の25%以下に抑える",
            "unlocked": is_even_diversified,
        },
        {
            "icon": "🛡️",
            "title": "分散投資マスター",
            "desc": "6社以上に幅広く分散してリスクを徹底軽減！",
            "condition": "同時に6銘柄以上を保有する",
            "unlocked": len(held_codes) >= 6,
        },
        {
            "icon": "🎯",
            "title": "キャッシュ管理のプロ",
            "desc": "複数銘柄に投資しつつ現金余力も絶妙にコントロール！",
            "condition": "3銘柄以上保有しつつ、現金比率を25%〜50%に保つ",
            "unlocked": is_balanced_cash,
        },
        {
            "icon": "🔥",
            "title": "積極運用プレイヤー",
            "desc": "資金の75%以上を株式に投じて積極的にリターンを狙う！",
            "condition": "株式の保有割合が総資産の75%以上（現金比率25%以下）になる",
            "unlocked": is_aggressive_invest,
        },
        {
            "icon": "🌍",
            "title": "グローバル投資家",
            "desc": "日本株と米国株を組み合わせた国際分散ポートフォリオを構築！",
            "condition": "日本株・米国株の両方を同時に保有し、合計4銘柄以上保有する",
            "unlocked": is_global_investor,
        },
        {
            "icon": "🇯🇵",
            "title": "日本企業サポーター",
            "desc": "日本の優良企業を数多く応援・保有！",
            "condition": "日本株を同時に5銘柄以上保有する",
            "unlocked": held_jp_count >= 5,
        },
        {
            "icon": "🇺🇸",
            "title": "ウォール街チャレンジャー",
            "desc": "米国市場の複数の成長企業に本格投資！",
            "condition": "米国株を同時に4銘柄以上保有する",
            "unlocked": held_us_count >= 4,
        },
        {
            "icon": "🚀",
            "title": "ヒット銘柄ハンター",
            "desc": "買値から＋15%以上値上がりするお宝銘柄を見事に発掘！",
            "condition": "1銘柄で買値から＋15%以上の含み益または確定利益を出す",
            "unlocked": has_hit_stock,
        },
        {
            "icon": "💰",
            "title": "利益確定ハンター",
            "desc": "着実に利益確定を重ねて10万円以上の確定利益を達成！",
            "condition": "売却取引で累計＋10万円以上の確定利益を出す",
            "unlocked": realized_profit_total >= 100_000,
        },
        {
            "icon": "🔄",
            "title": "売買バランス職人",
            "desc": "買いだけでなく売り判断も重ねて資産を入れ替え！",
            "condition": "売却取引を累計5回以上行う（利確・損切り問わず）",
            "unlocked": len(sell_txs) >= 5,
        },
        {
            "icon": "💎",
            "title": "ガチホ（長期保有）職人",
            "desc": "短期の値動きに動じず2週間以上じっくり長期保有！",
            "condition": "購入した銘柄を14日（2週間）以上保有し続ける",
            "unlocked": has_long_hold,
        },
        {
            "icon": "⚡",
            "title": "アクティブトレーダー",
            "desc": "市場の変化を捉えて積極的に売買を実践！",
            "condition": "売買の合計回数が15回以上に達する",
            "unlocked": len(tx_list) >= 15,
        },
        {
            "icon": "🏆",
            "title": "資産増加チャンピオン",
            "desc": "初期資金500万円から＋5%（25万円増）を達成！",
            "condition": "総資産が525万円（+5.0%）以上になる",
            "unlocked": growth_pct >= 5.0,
        },
        {
            "icon": "👑",
            "title": "大台突破レジェンド",
            "desc": "初期資金500万円から＋15%（75万円増）を達成した伝説の投資家！",
            "condition": "総資産が575万円（+15.0%）以上になる",
            "unlocked": growth_pct >= 15.0,
        },
        {
            "icon": "💎",
            "title": "鉄の握力（ダイヤモンド・ハンド）",
            "desc": "企業の成長を信じて1ヶ月以上持ち続け、見事に大きな含み益を獲得！",
            "condition": "購入した銘柄を30日以上保有し、かつ＋10%以上の含み益を出している",
            "unlocked": has_diamond_hand,
        },
        {
            "icon": "☄️",
            "title": "大化け銘柄発掘マスター",
            "desc": "株価が＋30%以上急騰するお宝銘柄を見事に発掘！",
            "condition": "1銘柄で買値から＋30%以上の含み益または確定利益を出す",
            "unlocked": has_super_hit_stock,
        },
        {
            "icon": "🎯",
            "title": "勝率80%の凄腕トレーダー",
            "desc": "高い精度で利確を重ね、売り判断の8割以上でプラス収支を達成！",
            "condition": "売却取引を累計5回以上行い、そのうち利益確定（＋）の割合が80%以上ある",
            "unlocked": is_high_win_rate,
        },
        {
            "icon": "🌐",
            "title": "世界10社分散ポートフォリオ極",
            "desc": "日米の優良企業10社以上に分散投資する本格的なファンドマネージャー級構成！",
            "condition": "日本株を3社以上・米国株を3社以上保有し、合計10銘柄以上を同時保有する",
            "unlocked": is_global_master,
        },
        {
            "icon": "🏦",
            "title": "資産＋25%突破の覇者",
            "desc": "初期資金500万円から＋25%（125万円増・625万円）を達成した最高峰の称号！",
            "condition": "総資産が625万円（+25.0%）以上になる",
            "unlocked": growth_pct >= 25.0,
        },
        {
            "icon": "🏗️",
            "title": "コツコツ買い増し実践者（時間分散）",
            "desc": "タイミングを分けて少しずつ買い増す時間分散投資を実践！",
            "condition": "同じ銘柄を累計3回以上に分けて購入する",
            "unlocked": has_dca_buy,
        },
        {
            "icon": "📈",
            "title": "順張り（トレンドフォロー）マスター",
            "desc": "上昇トレンドに乗っている銘柄をさらに買い増して利益を伸ばす戦略を実践！",
            "condition": "保有中の銘柄を、自分の平均取得単価より高い株価で追加購入する",
            "unlocked": has_trend_buy,
        },
        {
            "icon": "🧭",
            "title": "「休むも相場」の冷静な判断者",
            "desc": "一度すべての保有株を精算して現金100%に戻し、次の好機を冷静に見極め！",
            "condition": "一度でも株を購入したあと、保有銘柄をすべて売却して現金100%に戻す",
            "unlocked": has_rest_market,
        },
        {
            "icon": "💎",
            "title": "1撃＋30万円のビッグゲイン",
            "desc": "1つの銘柄から＋30万円以上の大きな利益を生み出すことに成功！",
            "condition": "1つの銘柄で、＋30万円以上の含み益または確定利益を出す",
            "unlocked": has_big_gain_300k,
        },
    ]

    # 一度獲得したバッジは、その後条件を満たさなくなっても永久に保持する
    saved_unlocked: list[str] = list(data.get("unlocked_badges", []))
    saved_set = set(saved_unlocked)
    for b in raw_badges:
        if b["unlocked"] or b["title"] in saved_set:
            b["unlocked"] = True

    collector_title = "バッジコレクター（万能投資家）"
    other_unlocked_count = sum(1 for b in raw_badges if b["unlocked"])
    raw_badges.append(
        {
            "icon": "🎖️",
            "title": collector_title,
            "desc": "多彩な投資スタイルやリスク管理を幅広く実践して15個以上の称号を収集！",
            "condition": "他のバッジ（称号）を合計15個以上獲得する",
            "unlocked": (other_unlocked_count >= 15) or (collector_title in saved_set),
        }
    )

    for b in raw_badges:
        if b["unlocked"] and b["title"] not in saved_set:
            saved_unlocked.append(b["title"])
            saved_set.add(b["title"])
    data["unlocked_badges"] = saved_unlocked
    return raw_badges


def sync_account_badges(
    data: dict,
    held_codes: tuple[str, ...],
    total_asset: float,
    initial_cash: float,
    latest_prices: dict[str, float] | None = None,
) -> tuple[list[dict], list[dict]]:
    """バッジ判定を行い、全バッジ一覧と今回新たに獲得したバッジ一覧を返す"""
    before_set = set(data.get("unlocked_badges", []))
    all_badges = evaluate_investment_badges(data, held_codes, total_asset, initial_cash, latest_prices)
    newly_unlocked = [b for b in all_badges if b["unlocked"] and b["title"] not in before_set]
    return all_badges, newly_unlocked


def compute_all_teams_badge_stats() -> tuple[dict[str, int], int, dict[str, int]]:
    """全班の各種バッジ保有班数・総班数・各班の獲得バッジ数を集計して返す"""
    account_ids = list_existing_accounts()
    accounts_data: list[tuple[str, dict]] = []
    all_codes: set[str] = set()

    for acc_id in account_ids:
        acc_data = load_account_data(acc_id)
        accounts_data.append((acc_id, acc_data))
        for code, pos in acc_data.get("portfolio", {}).items():
            if int(pos.get("shares", 0)) > 0:
                all_codes.add(code)

    latest_prices = fetch_latest_prices_batch(tuple(sorted(all_codes))) if all_codes else {}

    badge_holder_counts: dict[str, int] = {}
    team_badge_counts: dict[str, int] = {}

    for acc_id, acc_data in accounts_data:
        cash_val = float(acc_data.get("cash", INITIAL_CASH))
        init_val = float(acc_data.get("initial_cash", INITIAL_CASH))
        port = acc_data.get("portfolio", {})
        held_c = tuple(sorted([c for c, p in port.items() if int(p.get("shares", 0)) > 0]))

        stock_val = 0.0
        for code in held_c:
            pos = port[code]
            cur_p = float(latest_prices.get(code, pos.get("avg_price", 0.0)))
            stock_val += cur_p * int(pos.get("shares", 0))

        tot_asset = cash_val + stock_val
        badges, newly = sync_account_badges(acc_data, held_c, tot_asset, init_val, latest_prices)
        if newly:
            save_account_data(acc_id, acc_data, sync_cloud=False)

        unlocked_cnt = 0
        for b in badges:
            b_title = b["title"]
            if b_title not in badge_holder_counts:
                badge_holder_counts[b_title] = 0
            if b["unlocked"]:
                badge_holder_counts[b_title] += 1
                unlocked_cnt += 1

        disp_name = str(acc_data.get("display_name", "名称未設定"))
        team_badge_counts[disp_name] = unlocked_cnt

    return badge_holder_counts, len(accounts_data), team_badge_counts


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
            sync_all_from_cloud(force=True)
            fetch_stock_data.clear()
            fetch_latest_prices_batch.clear()
            fetch_usdjpy_rate.clear()
            st.toast("最新株価・クラウドデータでランキングを再集計しました！", icon="🏆")
            st.rerun()

    with st.spinner("全班の最新資産を集計中..."):
        rank_df = compute_class_ranking()
        badge_holder_counts, total_teams_cnt, team_badge_counts = compute_all_teams_badge_stats()

    if rank_df.empty:
        st.info("まだ班のデータがありません。左のサイドバーまたは下のフォームから最初の班を作成してください。")
        return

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
                "獲得バッジ": f"{team_badge_counts.get(row['display_name'], 0)}個",
                "保有銘柄数": f"{int(row['holdings_count'])}銘柄",
                "取引回数": f"{int(row['tx_count'])}回",
            }
        )

    st.dataframe(pd.DataFrame(display_rows), use_container_width=True, hide_index=True)

    if len(rank_df) >= 2:
        st.plotly_chart(build_ranking_bar_chart(rank_df), use_container_width=True, config=PLOTLY_CONFIG)

    st.divider()
    st.subheader("🏅 各種バッジ（称号）のクラス内保有班数")
    st.caption(f"全 {total_teams_cnt} 班のうち、各バッジを何班が獲得しているかの集計一覧です。")

    sample_badges = evaluate_investment_badges(
        create_default_account_data("sample"), (), float(INITIAL_CASH), float(INITIAL_CASH), {}
    )
    badge_summary_rows = []
    for b in sample_badges:
        cnt = badge_holder_counts.get(b["title"], 0)
        rate = (cnt / total_teams_cnt * 100.0) if total_teams_cnt > 0 else 0.0
        badge_summary_rows.append(
            {
                "バッジ（称号）": f"{b['icon']} {b['title']}",
                "保有班数": f"{cnt} / {total_teams_cnt} 班",
                "獲得率": f"{rate:.0f}%",
                "獲得条件": b["condition"],
            }
        )
    st.dataframe(pd.DataFrame(badge_summary_rows), use_container_width=True, hide_index=True)


# ==============================================================================
# メインアプリケーション
# ==============================================================================
def main() -> None:
    if "unlocked_accounts" not in st.session_state:
        st.session_state.unlocked_accounts = set()
    if "teacher_unlocked" not in st.session_state:
        st.session_state.teacher_unlocked = False
    # 共有URLを開いた直後は「未選択（""）」からスタートし、勝手な班へのログインを防ぐ
    if "current_account_id" not in st.session_state:
        st.session_state.current_account_id = ""

    # 初回アクセス時にクラウド（Googleスプレッドシート）から全班データを自動復元
    cloud_url = get_cloud_sync_url()
    if cloud_url and not st.session_state.get("cloud_synced_once", False):
        with st.spinner("☁️ クラウドから全班の保存データを読み込み中..."):
            sync_all_from_cloud(force=True)

    accounts = list_existing_accounts()
    if st.session_state.current_account_id and st.session_state.current_account_id not in accounts:
        st.session_state.current_account_id = ""

    # URLクエリパラメータから明示的な班指定やブックマークトークンのみを復元
    try:
        qp_acc = str(st.query_params.get("acc", "")).strip()
        qp_token = str(st.query_params.get("token", "")).strip()
        qp_t_token = str(st.query_params.get("t_token", "")).strip()

        if qp_acc and qp_acc in accounts:
            st.session_state.current_account_id = qp_acc
            acc_check = load_account_data(qp_acc)
            acc_pin = str(acc_check.get("pin", "")).strip()
            if acc_pin and qp_token == make_auth_token(qp_acc, acc_pin):
                st.session_state.unlocked_accounts.add(qp_acc)

        t_pass_saved = load_teacher_password()
        if t_pass_saved and qp_t_token == make_auth_token("teacher_admin", t_pass_saved):
            st.session_state.teacher_unlocked = True
    except Exception:
        pass

    usdjpy_rate = fetch_usdjpy_rate()

    account_display_map: dict[str, str] = {}
    for acc_id in accounts:
        d_obj = load_account_data(acc_id)
        account_display_map[acc_id] = str(d_obj.get("display_name", acc_id))

    # ==========================================================================
    # 左サイドバー：班アカウント管理・チーム検索・教員用メニュー
    # ==========================================================================
    with st.sidebar:
        st.markdown("## 📈 株式投資シミュレーター")
        st.caption(f"🕒 現在時刻 (JST): {now_jst().strftime('%Y/%m/%d %H:%M')} ｜ 💵 1ドル = {usdjpy_rate:.2f}円")

        if cloud_url:
            if st.session_state.get("last_cloud_error"):
                st.warning("⚠️ クラウド同期で通信エラーが発生しました。下のボタンで再同期できます。")
            else:
                st.success("☁️ クラウド自動保存：ON（データ保護中）")
        else:
            st.warning("⚠️ 一時保存モード：数時間アクセスがないとサーバー再起動でリセットされます（下の教員メニューからGoogleスプレッドシート連携を設定すると永久保存されます）。")

        if st.button("🔄 最新株価・クラウド同期を更新", use_container_width=True):
            if cloud_url:
                sync_all_from_cloud(force=True)
            fetch_stock_data.clear()
            fetch_latest_prices_batch.clear()
            fetch_usdjpy_rate.clear()
            st.toast("最新株価・クラウド保存データを同期しました！", icon="🔄")
            st.rerun()

        st.divider()
        st.markdown("### 👥 生徒・班アカウント")

        if not accounts:
            st.info("まだ班が登録されていません。下の「➕ 新しい生徒・班を追加する」から最初の班を作成してください。")
        else:
            team_filter_q = st.text_input(
                "🔍 チーム名・クラス名で絞り込み",
                placeholder="例: 1年A組、3班、佐藤",
                key="sidebar_team_search",
            ).strip().lower()

            filtered_accounts = [
                acc_id
                for acc_id in accounts
                if not team_filter_q
                or team_filter_q in acc_id.lower()
                or team_filter_q in account_display_map[acc_id].lower()
            ]
            if not filtered_accounts:
                st.caption("一致するチームが見つからないため全件表示しています。")
                filtered_accounts = accounts

            select_options = [""] + filtered_accounts
            cur_sel = st.session_state.current_account_id if st.session_state.current_account_id in select_options else ""
            cur_idx = select_options.index(cur_sel)

            selected_acc_id = st.selectbox(
                "生徒・班を選択",
                options=select_options,
                index=cur_idx,
                format_func=lambda x: "（班を選択してください）" if x == "" else f"{account_display_map.get(x, x)}",
                key="sidebar_account_selector",
            )

            if selected_acc_id != st.session_state.current_account_id:
                st.session_state.current_account_id = selected_acc_id
                try:
                    # アドレスバーにはtokenを載せない（URLコピー時の誤ログイン防止）
                    if selected_acc_id:
                        st.query_params["acc"] = selected_acc_id
                    elif "acc" in st.query_params:
                        del st.query_params["acc"]
                    if "token" in st.query_params:
                        del st.query_params["token"]
                except Exception:
                    pass
                st.rerun()

        current_id = st.session_state.current_account_id
        data = load_account_data(current_id) if current_id else None
        saved_pin = str(data.get("pin", "")).strip() if data else ""
        is_unlocked = bool(data) and ((not saved_pin) or (current_id in st.session_state.unlocked_accounts))

        if data and not is_unlocked:
            st.warning("🔒 この班は4桁の暗証番号でロックされています。")
            pin_try = st.text_input("4桁の暗証番号を入力", type="password", max_chars=4, key=f"pin_input_{current_id}")
            if st.button("🔓 ロックを解除してログイン", type="primary", use_container_width=True):
                if pin_try == saved_pin:
                    st.session_state.unlocked_accounts.add(current_id)
                    try:
                        # アドレスバーにはaccのみを残し、tokenは載せない
                        st.query_params["acc"] = current_id
                        if "token" in st.query_params:
                            del st.query_params["token"]
                    except Exception:
                        pass
                    st.toast(f"「{data['display_name']}」にログインしました！", icon="🔓")
                    st.rerun()
                else:
                    st.error("暗証番号が正しくありません。")
        elif data and is_unlocked:
            if saved_pin:
                st.success(f"🔓 ログイン中：{data['display_name']}")
                with st.expander("🔖 次回から暗証番号なしで開く（個人用リンク）"):
                    st.caption("※このリンクは**自分のChromebookのブックマーク専用**です。他の班の生徒には教えないでください。")
                    bm_token = make_auth_token(current_id, saved_pin)
                    bm_query = f"?acc={urllib.parse.quote(current_id)}&token={bm_token}"
                    st.code(bm_query, language="text")
                    if st.button("現在のURLを個人ブックマーク用に切り替える", use_container_width=True):
                        try:
                            st.query_params["acc"] = current_id
                            st.query_params["token"] = bm_token
                        except Exception:
                            pass
                        st.info("アドレスバーが切り替わりました！ブラウザ右上の「☆」からブックマークしてください。")
                if st.button("🔒 ログアウト（班選択に戻る）", use_container_width=True):
                    st.session_state.unlocked_accounts.discard(current_id)
                    st.session_state.current_account_id = ""
                    try:
                        if "acc" in st.query_params:
                            del st.query_params["acc"]
                        if "token" in st.query_params:
                            del st.query_params["token"]
                    except Exception:
                        pass
                    st.rerun()
            else:
                st.warning("⚠️ この班には4桁の暗証番号が未設定です（他の人が誤って開くのを防ぐため設定をおすすめします）。")
                new_set_pin = st.text_input("新しい4桁の暗証番号", max_chars=4, placeholder="例: 1234", key=f"set_missing_pin_{current_id}")
                if st.button("4桁の暗証番号を設定する", key=f"btn_set_missing_pin_{current_id}", use_container_width=True):
                    if re.fullmatch(r"\d{4}", new_set_pin.strip()):
                        data["pin"] = new_set_pin.strip()
                        save_account_data(current_id, data, sync_cloud=True)
                        st.session_state.unlocked_accounts.add(current_id)
                        st.success("4桁の暗証番号を設定しました！")
                        st.rerun()
                    else:
                        st.error("数字4桁で入力してください。")

            with st.expander("✏️ チーム名（班名）を変更する"):
                new_team_name = st.text_input(
                    "新しいチーム名",
                    value=data["display_name"],
                    key=f"rename_team_input_{current_id}",
                )
                if st.button("チーム名を変更する", key=f"rename_team_btn_{current_id}", use_container_width=True):
                    ok_ren, updated_id, msg_ren = rename_account(current_id, new_team_name)
                    if ok_ren:
                        if current_id in st.session_state.unlocked_accounts:
                            st.session_state.unlocked_accounts.discard(current_id)
                            st.session_state.unlocked_accounts.add(updated_id)
                        st.session_state.current_account_id = updated_id
                        try:
                            st.query_params["acc"] = updated_id
                            if "token" in st.query_params:
                                del st.query_params["token"]
                        except Exception:
                            pass
                        st.success(msg_ren)
                        st.rerun()
                    else:
                        st.error(msg_ren)

        with st.expander("➕ 新しい生徒・班を追加する"):
            new_acc_name = st.text_input("クラス・班名", placeholder="例: 1年A組 2班", key="new_acc_name_input")
            new_acc_pin = st.text_input("暗証番号（数字4桁・必須）", max_chars=4, placeholder="例: 1234", key="new_acc_pin_input")
            if st.button("新規作成してログイン", use_container_width=True):
                clean_new_name = new_acc_name.strip()
                clean_pin = new_acc_pin.strip()
                if not clean_new_name:
                    st.error("クラス・班名を入力してください。")
                elif not re.fullmatch(r"\d{4}", clean_pin):
                    st.error("他の班への誤ログインを防ぐため、暗証番号は数字4桁で必ず入力してください。")
                elif is_duplicate_team_name(clean_new_name):
                    st.error(f"「{clean_new_name}」はすでに使われているチーム名です。別の名前を入力してください。")
                else:
                    new_id = sanitize_account_id(clean_new_name)
                    new_data = create_default_account_data(clean_new_name, pin=clean_pin)
                    save_account_data(new_id, new_data, sync_cloud=True)
                    st.session_state.current_account_id = new_id
                    st.session_state.unlocked_accounts.add(new_id)
                    try:
                        st.query_params["acc"] = new_id
                        if "token" in st.query_params:
                            del st.query_params["token"]
                    except Exception:
                        pass
                    st.success(f"「{clean_new_name}」を作成しました！")
                    st.rerun()

        if data and is_unlocked:
            with st.expander("💾 手動バックアップ・復元 (JSON)"):
                st.caption("万が一のための手元バックアップです。保存したJSONからいつでも復元できます。")
                json_bytes = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
                st.download_button(
                    label="📥 今日のデータを保存 (JSON)",
                    data=json_bytes,
                    file_name=f"stock_sim_{current_id}_{today_jst().isoformat()}.json",
                    mime="application/json",
                    use_container_width=True,
                )
                uploaded_json = st.file_uploader("📂 保存したJSONから復元する", type=["json"], key="sidebar_json_restore")
                if uploaded_json is not None:
                    try:
                        restored = json.loads(uploaded_json.read().decode("utf-8"))
                        if isinstance(restored, dict) and "cash" in restored and "portfolio" in restored:
                            save_account_data(current_id, restored, sync_cloud=True)
                            st.success("データを復元しました！")
                            st.rerun()
                        else:
                            st.error("有効なシミュレーターデータではありません。")
                    except Exception as e:
                        st.error(f"読み込みエラー: {e}")

        st.divider()
        # 👩‍🏫 教員用管理メニュー
        with st.expander("👩‍🏫 教員用管理メニュー"):
            teacher_pw = load_teacher_password()
            if not teacher_pw:
                st.info("初回設定：教員用管理パスワードを設定してください。")
                set_tpw = st.text_input("新しい教員パスワード", type="password", key="set_teacher_pw_input")
                if st.button("教員パスワードを設定", use_container_width=True):
                    if len(set_tpw.strip()) >= 4:
                        save_teacher_password(set_tpw.strip())
                        st.session_state.teacher_unlocked = True
                        st.success("教員パスワードを設定しました！")
                        st.rerun()
                    else:
                        st.error("4文字以上で設定してください。")
            elif not st.session_state.teacher_unlocked:
                in_tpw = st.text_input("教員パスワードを入力", type="password", key="login_teacher_pw_input")
                if st.button("教員メニューを開く", use_container_width=True):
                    if in_tpw.strip() == teacher_pw:
                        st.session_state.teacher_unlocked = True
                        st.rerun()
                    else:
                        st.error("パスワードが違います。")
            else:
                st.success("👩‍🏫 教員モード認証済み")
                if st.button("教員メニューを閉じる（ログアウト）", use_container_width=True):
                    st.session_state.teacher_unlocked = False
                    try:
                        if "t_token" in st.query_params:
                            del st.query_params["t_token"]
                    except Exception:
                        pass
                    st.rerun()

                st.info("📢 **生徒へ共有するURLについて**：必ず `?acc=...` や `?token=...` が付いていない**トップページのURL**（`https://〇〇.streamlit.app/`）をGoogle Classroom等で共有してください。")

                st.divider()
                st.markdown("**📅 運用期間設定（3ヶ月・教員専用）**")
                st.caption("生徒側からは期間を変更できません。全班一括設定（今後の新規班にも自動適用）または個別の班ごとに期間を設定できます。")

                t_cfg = load_teacher_config()
                all_accs_period = list_existing_accounts()

                default_s_str = str(t_cfg.get("default_start_date") or today_jst().isoformat())
                default_e_str = str(t_cfg.get("default_end_date") or (today_jst() + timedelta(days=DEFAULT_DAYS)).isoformat())
                if all_accs_period and not t_cfg.get("default_start_date"):
                    first_acc_d = load_account_data(all_accs_period[0])
                    default_s_str = str(first_acc_d.get("start_date", default_s_str))
                    default_e_str = str(first_acc_d.get("end_date", default_e_str))

                t_start_date = st.date_input(
                    "開始日",
                    value=date.fromisoformat(default_s_str),
                    key="teacher_period_start_date",
                )
                t_end_date = st.date_input(
                    "終了日",
                    value=date.fromisoformat(default_e_str),
                    key="teacher_period_end_date",
                )

                if st.button("📅 全班（＆今後の新規班）に運用期間を一括適用", use_container_width=True, key="teacher_apply_period_all"):
                    if t_end_date < t_start_date:
                        st.error("終了日は開始日以降にしてください。")
                    else:
                        updated_cfg = load_teacher_config()
                        updated_cfg["default_start_date"] = t_start_date.isoformat()
                        updated_cfg["default_end_date"] = t_end_date.isoformat()
                        save_teacher_config(updated_cfg)

                        for a_id in all_accs_period:
                            a_data = load_account_data(a_id)
                            a_data["start_date"] = t_start_date.isoformat()
                            a_data["end_date"] = t_end_date.isoformat()
                            save_account_data(a_id, a_data, sync_cloud=True)

                        st.success(f"全 {len(all_accs_period)} 班および今後の新規班に運用期間（{t_start_date.isoformat()} ～ {t_end_date.isoformat()}）を適用しました！")
                        st.rerun()

                if all_accs_period:
                    target_period_id = st.selectbox(
                        "個別に期間を変更する班",
                        options=all_accs_period,
                        format_func=lambda x: f"{account_display_map.get(x, x)}",
                        key="teacher_period_single_select",
                    )
                    if st.button("選択した班のみに適用", use_container_width=True, key="teacher_apply_period_single"):
                        if t_end_date < t_start_date:
                            st.error("終了日は開始日以降にしてください。")
                        else:
                            s_acc_data = load_account_data(target_period_id)
                            s_acc_data["start_date"] = t_start_date.isoformat()
                            s_acc_data["end_date"] = t_end_date.isoformat()
                            save_account_data(target_period_id, s_acc_data, sync_cloud=True)
                            st.success(f"「{s_acc_data['display_name']}」の運用期間を更新しました。")
                            st.rerun()

                st.divider()
                st.markdown("**☁️ クラウド自動保存（永久保存）設定**")
                if cloud_url:
                    st.caption("✅ Googleスプレッドシートと連携中です。サーバーが再起動しても全班のデータが自動復元されます。")
                    if st.button("📤 現在の全班データをクラウドへ強制送信", use_container_width=True):
                        pushed_cnt = 0
                        for a_id in list_existing_accounts():
                            if push_account_to_cloud(a_id, load_account_data(a_id)):
                                pushed_cnt += 1
                        save_teacher_config(load_teacher_config())
                        st.success(f"{pushed_cnt}班のデータをクラウドへ保存しました！")
                else:
                    st.caption("Streamlit CloudのSecretsに `CLOUD_SYNC_URL` を設定すると、再起動後もデータが消えなくなります。")
                    input_gas_url = st.text_input(
                        "GAS WebアプリURL（お試し接続用）",
                        placeholder="https://script.google.com/macros/s/.../exec",
                        key="teacher_gas_url_input",
                    )
                    if st.button("URLを接続してクラウド同期テスト", use_container_width=True):
                        if input_gas_url.strip().startswith("https://script.google.com/"):
                            save_local_cloud_sync_url(input_gas_url.strip())
                            if sync_all_from_cloud(force=True):
                                st.success("クラウド接続に成功しました！StreamlitのSecretsにも設定しておくと完全に永久化されます。")
                                st.rerun()
                            else:
                                st.error("接続できませんでした。GASのデプロイ設定（全員/Anyone）を確認してください。")
                        else:
                            st.error("正しいGoogle Apps ScriptのURLを入力してください。")

                st.divider()
                st.markdown("**📦 全班データ一括バックアップ**")
                zip_data, zip_cnt = build_all_accounts_zip()
                st.download_button(
                    label=f"📥 全班データを一括ダウンロード ({zip_cnt}班)",
                    data=zip_data,
                    file_name=f"all_teams_backup_{today_jst().isoformat()}.zip",
                    mime="application/zip",
                    use_container_width=True,
                )
                uploaded_zip = st.file_uploader("📂 ZIPから全班一括復元", type=["zip"], key="teacher_zip_restore")
                if uploaded_zip is not None:
                    try:
                        cnt = restore_all_accounts_from_zip(uploaded_zip.read())
                        st.success(f"{cnt}班のデータを一括復元しました！")
                        st.rerun()
                    except Exception as e:
                        st.error(f"ZIP復元エラー: {e}")

                all_accs_teacher = list_existing_accounts()
                if all_accs_teacher:
                    st.divider()
                    st.markdown("**✏️ 各班のチーム名（班名）変更**")
                    target_rename_id = st.selectbox(
                        "名前を変更する班",
                        options=all_accs_teacher,
                        format_func=lambda x: f"{account_display_map.get(x, x)}",
                        key="teacher_rename_select",
                    )
                    teacher_new_name = st.text_input(
                        "新しいチーム名",
                        value=account_display_map.get(target_rename_id, target_rename_id),
                        key="teacher_rename_input",
                    )
                    if st.button("チーム名を変更する", key="teacher_rename_btn", use_container_width=True):
                        ok_t, new_t_id, msg_t = rename_account(target_rename_id, teacher_new_name)
                        if ok_t:
                            if st.session_state.current_account_id == target_rename_id:
                                st.session_state.current_account_id = new_t_id
                            st.success(msg_t)
                            st.rerun()
                        else:
                            st.error(msg_t)

                    st.divider()
                    st.markdown("**🔑 各班の暗証番号確認・管理**")
                    target_manage_id = st.selectbox(
                        "暗証番号を確認・変更する班",
                        options=all_accs_teacher,
                        format_func=lambda x: f"{account_display_map.get(x, x)}",
                        key="teacher_manage_select",
                    )
                    m_data = load_account_data(target_manage_id)
                    st.caption(f"現在の暗証番号: **{m_data.get('pin') or '未設定'}**")
                    reset_pin_val = st.text_input("新しい暗証番号（4桁）", max_chars=4, key="teacher_reset_pin")
                    if st.button("暗証番号を更新", key="teacher_update_pin_btn", use_container_width=True):
                        rp = reset_pin_val.strip()
                        if rp and not re.fullmatch(r"\d{4}", rp):
                            st.error("数字4桁で入力してください。")
                        else:
                            m_data["pin"] = rp
                            save_account_data(target_manage_id, m_data, sync_cloud=True)
                            st.success("暗証番号を更新しました。")
                            st.rerun()

                    st.divider()
                    st.markdown("**🗑️ アカウント（班）の削除**")
                    st.caption("不要になった班やテスト作成アカウントを完全に削除します（クラウドからも削除されます）。")
                    target_delete_id = st.selectbox(
                        "削除するアカウント（班）を選択",
                        options=all_accs_teacher,
                        format_func=lambda x: f"{account_display_map.get(x, x)}",
                        key="teacher_delete_select",
                    )
                    confirm_del = st.checkbox(
                        f"「{account_display_map.get(target_delete_id, target_delete_id)}」を完全に削除する",
                        key="teacher_delete_confirm_chk",
                    )
                    if st.button(
                        "🗑️ 選択したアカウントを削除する",
                        key="teacher_delete_acc_btn",
                        type="primary",
                        disabled=not confirm_del,
                        use_container_width=True,
                    ):
                        deleted_label = account_display_map.get(target_delete_id, target_delete_id)
                        delete_account_data(target_delete_id)
                        st.session_state.unlocked_accounts.discard(target_delete_id)
                        if st.session_state.current_account_id == target_delete_id:
                            st.session_state.current_account_id = ""
                            try:
                                if "acc" in st.query_params:
                                    del st.query_params["acc"]
                                if "token" in st.query_params:
                                    del st.query_params["token"]
                            except Exception:
                                pass
                        st.toast(f"アカウント「{deleted_label}」を削除しました。", icon="🗑️")
                        st.rerun()

    # ==========================================================================
    # 未選択時（スタート画面）：自分の班を選択してログイン、または新規作成
    # ==========================================================================
    if not data:
        st.title("📈 授業用 株式投資シミュレーター")
        st.markdown("はじめに、**自分の班を選択して暗証番号でログイン**するか、**新しく自分の班を作成**してください。")

        welcome_c1, welcome_c2 = st.columns(2, gap="large")
        with welcome_c1:
            with st.container(border=True):
                st.subheader("🔓 1. 登録済みの班でログイン")
                if not accounts:
                    st.info("まだ登録されている班がありません。右側の「2. 新しく班を作成する」から作成してください。")
                else:
                    login_acc_id = st.selectbox(
                        "自分のクラス・班を選択",
                        options=accounts,
                        format_func=lambda x: f"{account_display_map.get(x, x)}",
                        key="welcome_login_select",
                    )
                    login_acc_data = load_account_data(login_acc_id)
                    login_acc_pin = str(login_acc_data.get("pin", "")).strip()

                    if login_acc_pin:
                        welcome_pin = st.text_input(
                            "4桁の暗証番号を入力",
                            type="password",
                            max_chars=4,
                            key="welcome_login_pin",
                        )
                        if st.button("ログインする", type="primary", use_container_width=True, key="welcome_login_btn"):
                            if welcome_pin == login_acc_pin:
                                st.session_state.current_account_id = login_acc_id
                                st.session_state.unlocked_accounts.add(login_acc_id)
                                try:
                                    st.query_params["acc"] = login_acc_id
                                    if "token" in st.query_params:
                                        del st.query_params["token"]
                                except Exception:
                                    pass
                                st.rerun()
                            else:
                                st.error("暗証番号が正しくありません。")
                    else:
                        st.caption("※この班は暗証番号が未設定です。ログイン後に設定してください。")
                        if st.button("この班を開く", type="primary", use_container_width=True, key="welcome_open_nopin_btn"):
                            st.session_state.current_account_id = login_acc_id
                            try:
                                st.query_params["acc"] = login_acc_id
                                if "token" in st.query_params:
                                    del st.query_params["token"]
                            except Exception:
                                pass
                            st.rerun()

        with welcome_c2:
            with st.container(border=True):
                st.subheader("➕ 2. 新しく班を作成する（初回のみ）")
                w_new_name = st.text_input(
                    "クラス・班名",
                    placeholder="例: 1年A組 1班",
                    key="welcome_create_name",
                )
                w_new_pin = st.text_input(
                    "暗証番号（数字4桁・必須）",
                    max_chars=4,
                    placeholder="例: 1234",
                    key="welcome_create_pin",
                )
                if st.button("新規作成してスタート", type="primary", use_container_width=True, key="welcome_create_btn"):
                    c_name = w_new_name.strip()
                    c_pin = w_new_pin.strip()
                    if not c_name:
                        st.error("クラス・班名を入力してください。")
                    elif not re.fullmatch(r"\d{4}", c_pin):
                        st.error("暗証番号は数字4桁で入力してください。")
                    elif is_duplicate_team_name(c_name):
                        st.error(f"「{c_name}」はすでに使われているチーム名です。自分の班なら左側のログインから選択し、新しく作る場合は別の名前を入力してください。")
                    else:
                        n_id = sanitize_account_id(c_name)
                        n_data = create_default_account_data(c_name, pin=c_pin)
                        save_account_data(n_id, n_data, sync_cloud=True)
                        st.session_state.current_account_id = n_id
                        st.session_state.unlocked_accounts.add(n_id)
                        try:
                            st.query_params["acc"] = n_id
                            if "token" in st.query_params:
                                del st.query_params["token"]
                        except Exception:
                            pass
                        st.rerun()

        st.divider()
        render_ranking_section(current_display_name="")
        return

    # ==========================================================================
    # ロック未解除時の保護画面（ランキングのみ閲覧可能）
    # ==========================================================================
    if not is_unlocked:
        st.title(f"🔒 {data['display_name']}（ロック中）")
        st.info("この班の資産や取引履歴は4桁の暗証番号で保護されています。暗証番号を入力してログインするか、別の班に切り替えてください。")
        lock_c1, lock_c2 = st.columns([1.2, 2.0])
        with lock_c1:
            main_pin_try = st.text_input("4桁の暗証番号", type="password", max_chars=4, key=f"main_pin_{current_id}")
            b_l1, b_l2 = st.columns(2)
            with b_l1:
                if st.button("🔓 ロック解除", type="primary", use_container_width=True, key=f"main_unlock_btn_{current_id}"):
                    if main_pin_try == saved_pin:
                        st.session_state.unlocked_accounts.add(current_id)
                        try:
                            st.query_params["acc"] = current_id
                            if "token" in st.query_params:
                                del st.query_params["token"]
                        except Exception:
                            pass
                        st.rerun()
                    else:
                        st.error("暗証番号が違います。")
            with b_l2:
                if st.button("← 班選択に戻る", use_container_width=True, key=f"main_back_select_{current_id}"):
                    st.session_state.current_account_id = ""
                    try:
                        if "acc" in st.query_params:
                            del st.query_params["acc"]
                        if "token" in st.query_params:
                            del st.query_params["token"]
                    except Exception:
                        pass
                    st.rerun()
        st.divider()
        render_ranking_section(current_display_name=data["display_name"])
        return

    # ==========================================================================
    # ロック解除済み：資産メトリクス計算・履歴更新・ヘッダー表示
    # ==========================================================================
    cash = float(data.get("cash", INITIAL_CASH))
    initial_cash = float(data.get("initial_cash", INITIAL_CASH))
    portfolio: dict = data.get("portfolio", {})
    held_codes = tuple(sorted([c for c, p in portfolio.items() if int(p.get("shares", 0)) > 0]))

    latest_prices = fetch_latest_prices_batch(held_codes) if held_codes else {}
    stock_value = 0.0
    for code in held_codes:
        pos = portfolio[code]
        cur_p = float(latest_prices.get(code, pos.get("avg_price", 0.0)))
        stock_value += cur_p * int(pos["shares"])

    total_asset = cash + stock_value
    profit_loss = total_asset - initial_cash
    profit_rate = (profit_loss / initial_cash * 100.0) if initial_cash > 0 else 0.0

    today_str = today_jst().isoformat()
    start_date_str = data.get("start_date", today_str)
    end_date_str = data.get("end_date", (today_jst() + timedelta(days=DEFAULT_DAYS)).isoformat())
    remaining_days = (date.fromisoformat(end_date_str) - today_jst()).days
    is_expired = remaining_days < 0

    # 本日の総資産推移を自動記録（日次更新時のみクラウドにも同期）
    hist_list: list[dict] = data.get("history", [])
    today_entry = {
        "date": today_str,
        "total_asset": round(total_asset),
        "cash": round(cash),
        "stock_value": round(stock_value),
    }
    if hist_list and hist_list[-1].get("date") == today_str:
        if hist_list[-1] != today_entry:
            hist_list[-1] = today_entry
            data["history"] = hist_list
            save_account_data(current_id, data, sync_cloud=False)
    else:
        hist_list.append(today_entry)
        data["history"] = hist_list
        save_account_data(current_id, data, sync_cloud=True)

    # バッジ獲得状況を判定し、新規獲得があればデータ（およびクラウド）へ永久保存
    all_badges, newly_unlocked_badges = sync_account_badges(
        data, held_codes, total_asset, initial_cash, latest_prices
    )
    if newly_unlocked_badges:
        save_account_data(current_id, data, sync_cloud=True)
        for nb in newly_unlocked_badges:
            st.toast(f"🏅 新しい称号「{nb['icon']} {nb['title']}」を獲得しました！（永久保存）", icon="🎉")

    # 上部サマリーバー
    st.markdown(f"### 🏫 {data['display_name']} の運用ダッシュボード")
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("総資産（現金＋株式）", f"¥{round(total_asset):,}", f"{profit_loss:+,.0f}円 ({profit_rate:+.2f}%)")
    m2.metric("現金残高（買付余力）", f"¥{round(cash):,}")
    m3.metric("保有株式 評価額", f"¥{round(stock_value):,}", f"{len(held_codes)}銘柄保有中")
    m4.metric("通算損益", f"{profit_loss:+,.0f}円", f"{profit_rate:+.2f}%")
    m5.metric(
        "残り運用期間",
        "期間終了" if is_expired else f"残り {remaining_days} 日",
        f"{start_date_str.replace('-', '/')} 〜 {end_date_str.replace('-', '/')}",
    )

    if is_expired:
        st.warning("⏰ シミュレーション運用期間が終了しました。新規の売買はロックされています。「📝 取引履歴・提出用CSV」タブからCSVをダウンロードして先生に提出しましょう。")

    # --------------------------------------------------------------------------
    # メイン5タブ
    # --------------------------------------------------------------------------
    tab_trade, tab_compare, tab_portfolio, tab_history, tab_ranking = st.tabs(
        [
            "📊 現実チャート・株式売買",
            "🆚 企業比較チャート",
            "💼 ポートフォリオ・資産推移",
            "📝 取引履歴・提出用CSV",
            "🏆 クラス内ランキング",
        ]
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
                            save_account_data(st.session_state.current_account_id, data, sync_cloud=True)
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
                            save_account_data(st.session_state.current_account_id, data, sync_cloud=True)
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
                            save_account_data(st.session_state.current_account_id, data, sync_cloud=True)
                            st.success(f"{disp_name} を {shares_input:,}株 売却しました！")
                            st.rerun()

    # ==========================================================================
    # タブ2：企業比較チャート（2〜4社の値動き比較）
    # ==========================================================================
    with tab_compare:
        st.subheader("🆚 2〜4社の値動き比較チャート（変化率％比較）")
        st.caption(
            "気になる企業を2〜4社選ぶと、基準日の株価を **0%** として「どの企業がどれだけ伸びたか（％）」を1つのグラフに重ねて比較できます。"
        )

        if "compare_selected_codes" not in st.session_state:
            st.session_state.compare_selected_codes = ["7203", "7267"]

        def _build_compare_option_label(c_code: str) -> str:
            return f"{c_code} : {resolve_japanese_company_name(c_code)}"

        st.markdown("**🔍 企業名・コードで検索して比較対象に追加（東証 約4,000社 ＆ 米国株対応）**")
        s_col1, s_col2, s_col3 = st.columns([1.4, 1.6, 0.8], gap="small")
        with s_col1:
            comp_search_q = st.text_input(
                "検索キーワード",
                placeholder="例: サンリオ、村田製作所、ディズニー、NVDA",
                key="compare_search_query",
                label_visibility="collapsed",
            ).strip()

        comp_search_matches: list[tuple[str, str]] = []
        if comp_search_q:
            if re.fullmatch(r"[0-9A-Za-z]{4}", comp_search_q) and not is_us_stock(comp_search_q):
                c_up = comp_search_q.upper()
                comp_search_matches = [(c_up, resolve_japanese_company_name(c_up))]
            elif is_us_stock(comp_search_q) and comp_search_q.upper() not in {
                "SONY", "HONDA", "CANON", "RICOH", "NIKON", "SECOM", "ASICS", "AEON", "ENEOS", "INPEX"
            }:
                c_up = comp_search_q.upper()
                comp_search_matches = [(c_up, resolve_japanese_company_name(c_up))]
            else:
                with st.spinner(f"「{comp_search_q}」で検索中..."):
                    comp_search_matches = search_japanese_stocks(comp_search_q, market_filter="ALL")

        with s_col2:
            if not comp_search_q:
                st.caption("← 企業名の一部やコードを入力すると候補が表示されます")
                selected_add_opt = ""
            elif not comp_search_matches:
                st.warning(f"「{comp_search_q}」に一致する企業が見つかりませんでした。")
                selected_add_opt = ""
            else:
                match_opts = [f"{c} : {n}" for c, n in comp_search_matches]
                selected_add_opt = st.selectbox(
                    "検索結果から選択",
                    options=match_opts,
                    key="compare_search_result_select",
                    label_visibility="collapsed",
                )

        def _add_searched_stock_to_compare(opt_str: str) -> None:
            if not opt_str or ":" not in opt_str:
                return
            add_c = opt_str.split(":")[0].strip().upper()
            cur_list = list(st.session_state.get("compare_selected_codes", []))
            if add_c in cur_list:
                st.toast(f"{opt_str} はすでに比較リストに入っています。", icon="ℹ️")
                return
            if len(cur_list) >= 4:
                st.toast("比較できる企業は最大4社までです。先に1社外してから追加してください。", icon="⚠️")
                return
            cur_list.append(add_c)
            st.session_state.compare_selected_codes = cur_list
            st.session_state.compare_stocks_multiselect = [_build_compare_option_label(x) for x in cur_list]

        with s_col3:
            add_btn_disabled = (not selected_add_opt) or (len(st.session_state.compare_selected_codes) >= 4)
            st.button(
                "➕ 比較に追加",
                key="btn_add_compare_stock",
                disabled=add_btn_disabled,
                use_container_width=True,
                on_click=_add_searched_stock_to_compare,
                args=(selected_add_opt,),
            )

        candidate_codes: list[str] = []
        seen_cand: set[str] = set()
        for c in (
            list(st.session_state.compare_selected_codes)
            + list(held_codes)
            + data.get("favorites", [])
            + list(JP_STOCK_NAMES.keys())
            + list(US_STOCK_NAMES.keys())
        ):
            if c not in seen_cand:
                seen_cand.add(c)
                candidate_codes.append(c)

        candidate_options = [_build_compare_option_label(c) for c in candidate_codes]
        current_selected_options = [
            _build_compare_option_label(c) for c in st.session_state.compare_selected_codes
        ]

        if "compare_stocks_multiselect" not in st.session_state:
            st.session_state.compare_stocks_multiselect = current_selected_options

        def _on_compare_multiselect_change() -> None:
            picked = st.session_state.get("compare_stocks_multiselect", [])
            new_codes: list[str] = []
            for item in picked:
                c_part = item.split(":")[0].strip().upper()
                if c_part and c_part not in new_codes:
                    new_codes.append(c_part)
            st.session_state.compare_selected_codes = new_codes

        st.multiselect(
            "比較中の企業（2〜4社・一覧から直接検索して追加や「×」で解除もできます）",
            options=candidate_options,
            max_selections=4,
            key="compare_stocks_multiselect",
            on_change=_on_compare_multiselect_change,
        )

        compare_period_map = {
            "1ヶ月": "1mo",
            "3ヶ月": "3mo",
            "6ヶ月": "6mo",
            "1年": "1y",
            "3年": "3y",
        }
        comp_period_label = st.radio(
            "比較する期間",
            options=list(compare_period_map.keys()),
            index=1,
            horizontal=True,
            key="compare_period_radio",
        )
        comp_period_val = compare_period_map[comp_period_label]

        target_compare_codes = list(st.session_state.compare_selected_codes)

        if len(target_compare_codes) < 2:
            st.info("比較する企業を **2社以上** 選択すると、値動き比較グラフが表示されます。")
        else:
            series_list: list[dict] = []
            error_messages: list[str] = []

            with st.spinner("選択された企業の株価データを取得・比較計算中..."):
                for c_code in target_compare_codes:
                    res = fetch_stock_data(c_code, period=comp_period_val, interval="1d")
                    if not res.get("ok"):
                        error_messages.append(res.get("error", f"{c_code} のデータ取得に失敗しました。"))
                        continue
                    df_hist = res["df"]
                    base_close = float(df_hist["Close"].iloc[0])
                    if base_close <= 0:
                        continue

                    pct_map: dict[str, float] = {}
                    for idx_dt, row_val in df_hist.iterrows():
                        d_label = idx_dt.strftime("%Y/%m/%d")
                        pct_map[d_label] = ((float(row_val["Close"]) / base_close) - 1.0) * 100.0

                    latest_close = float(df_hist["Close"].iloc[-1])
                    latest_pct = ((latest_close / base_close) - 1.0) * 100.0
                    series_list.append(
                        {
                            "code": res["code"],
                            "name": res["name"],
                            "is_us": res.get("is_us", False),
                            "base_close": base_close,
                            "latest_close": latest_close,
                            "latest_pct": latest_pct,
                            "pct_map": pct_map,
                        }
                    )

            for err_m in error_messages:
                st.warning(err_m)

            if len(series_list) >= 2:
                comp_cols = st.columns(len(series_list))
                for idx, item in enumerate(series_list):
                    unit_sym = "$" if item["is_us"] else "¥"
                    price_fmt = f"{unit_sym}{item['latest_close']:,.2f}" if item["is_us"] else f"{unit_sym}{item['latest_close']:,.1f}"
                    with comp_cols[idx]:
                        st.metric(
                            label=f"{item['name']} ({item['code']})",
                            value=price_fmt,
                            delta=f"{comp_period_label}比 {item['latest_pct']:+.2f}%",
                        )

                comp_fig = build_comparison_chart(series_list, comp_period_label)
                st.plotly_chart(comp_fig, use_container_width=True, config=PLOTLY_CONFIG)

    # ==========================================================================
    # タブ3：ポートフォリオ・資産推移
    # ==========================================================================
    with tab_portfolio:
        st.subheader("🏅 獲得した投資スタイル・バッジ（称号）")
        badge_holder_counts, total_teams_cnt, _ = compute_all_teams_badge_stats()
        unlocked_badges = [b for b in all_badges if b["unlocked"]]

        if not unlocked_badges:
            st.info("まだバッジを獲得していません。まずは「現実チャート・株式売買」タブから1社購入して **🌱 投資家デビュー** を目指しましょう！")
        else:
            st.caption(f"現在 **{len(unlocked_badges)} / {len(all_badges)} 個** のバッジを獲得しています！")
            for b_start in range(0, len(unlocked_badges), 3):
                b_chunk = unlocked_badges[b_start : b_start + 3]
                b_cols = st.columns(3)
                for b_idx, badge in enumerate(b_chunk):
                    holder_cnt = badge_holder_counts.get(badge["title"], 1)
                    with b_cols[b_idx]:
                        st.success(
                            f"**{badge['icon']} {badge['title']}**\n\n"
                            f"{badge['desc']}\n\n"
                            f"👥 クラス内保有班数：**{holder_cnt} / {total_teams_cnt} 班**"
                        )

        with st.expander(f"📋 全{len(all_badges)}種類のバッジ一覧と獲得条件・保有班数を見る"):
            badge_filter = st.radio(
                "表示フィルター",
                options=["すべて表示", "🔒 未獲得のみ", "✅ 獲得済みのみ"],
                horizontal=True,
                key="badge_list_filter_radio",
            )
            if badge_filter == "🔒 未獲得のみ":
                filtered_badges = [b for b in all_badges if not b["unlocked"]]
            elif badge_filter == "✅ 獲得済みのみ":
                filtered_badges = [b for b in all_badges if b["unlocked"]]
            else:
                filtered_badges = all_badges

            if not filtered_badges:
                st.info("該当するバッジはありません。")
            else:
                for idx_b in range(0, len(filtered_badges), 2):
                    pair = filtered_badges[idx_b : idx_b + 2]
                    pair_cols = st.columns(2)
                    for col_i, b in enumerate(pair):
                        holder_cnt = badge_holder_counts.get(b["title"], 0)
                        holder_rate = (holder_cnt / total_teams_cnt * 100.0) if total_teams_cnt > 0 else 0.0
                        holder_text = (
                            f"{holder_cnt} / {total_teams_cnt} 班（{holder_rate:.0f}%）"
                            if holder_cnt > 0
                            else f"0 / {total_teams_cnt} 班（まだ獲得班なし！）"
                        )
                        with pair_cols[col_i]:
                            with st.container(border=True):
                                status_tag = "✅ 獲得済み" if b["unlocked"] else "🔒 未獲得"
                                st.markdown(f"**{b['icon']} {b['title']}**　`{status_tag}`")
                                st.markdown(f"👥 **保有している班数**：{holder_text}")
                                st.markdown(f"🎯 **獲得条件**：{b['condition']}")
                                st.caption(b["desc"])

        st.divider()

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
                    save_account_data(st.session_state.current_account_id, data, sync_cloud=True)
                    st.success(f"{sell_info['name']} を {quick_sell_shares:,}株 売却しました！")
                    st.rerun()

    # ==========================================================================
    # タブ4：取引履歴・提出用CSV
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
    # タブ5：クラス内ランキング
    # ==========================================================================
    with tab_ranking:
        render_ranking_section(current_display_name=data["display_name"])


if __name__ == "__main__":
    main()
