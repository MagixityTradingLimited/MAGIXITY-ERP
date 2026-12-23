import streamlit as st
import pandas as pd
import json
import tempfile
import os
import re
import secrets
import hmac
import hashlib
import uuid
import base64
import copy
from pathlib import Path
import urllib.parse
import requests
from datetime import datetime, date
from zoneinfo import ZoneInfo
from fpdf import FPDF
from openai import OpenAI
from supabase import create_client, Client

# ================= 页面基础配置 =================
st.set_page_config(page_title="Magixity 业务智能中台", page_icon="🏢", layout="wide")


# V2.0 metallic brand header
LOGO_PATH = Path(__file__).resolve().parent / "LOGO.jpg"
st.markdown("""<style>
.stApp, [data-testid="stHeader"], [data-testid="stSidebar"] {background:#181b20;color:#edf0f3;}
[data-testid="stSidebar"] {border-right:1px solid #555b62;}
[data-testid="stMainBlockContainer"] {padding-top:2rem;}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,[data-testid="stWidgetLabel"] p {color:#edf0f3;}
[data-testid="stMetric"], [data-testid="stExpander"] {border:1px solid #62676e;border-radius:6px;padding:8px;background:#22262b;}
.stButton button,.stDownloadButton button,.stFormSubmitButton button {background:repeating-linear-gradient(0deg,#bfc4ca,#e2e5e8 2px,#c9ced3 4px);color:#172027;border:1px solid #727a82;}
.stButton button p,.stDownloadButton button p,.stFormSubmitButton button p {color:#172027 !important;}
[data-testid="stAlert"] {border:1px solid #88949f;border-radius:6px;overflow-wrap:anywhere;}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] * {color:#202830 !important;}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] {color:#202830 !important;}
[data-testid="stMetricDelta"] {color:#d7b976 !important;}
[data-testid="stImage"] img {object-fit:contain;max-width:100%;height:auto;border-radius:0;box-shadow:none;}
[data-testid="stRadio"] [role="radio"][aria-checked="true"] {border-color:#b49a60;}

/* V2.1.1: scoped contrast fixes; keep light controls separate. */
[data-testid="stRadio"] [data-testid="stMarkdownContainer"],
[data-testid="stRadio"] [data-testid="stMarkdownContainer"] *,
[data-testid="stRadio"] label, [data-testid="stRadio"] label p,
[data-testid="stCheckbox"] label p, [data-testid="stToggle"] label p,
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p,
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary p {
 color:#edf0f3 !important;
}
[data-testid="stRadio"] label:has(input:checked) [data-testid="stMarkdownContainer"] *,
[data-testid="stRadio"] label:has([aria-checked="true"]) [data-testid="stMarkdownContainer"] * {color:#e3c98d !important;}
[data-testid="stMetric"] [data-testid="stMetricLabel"],
[data-testid="stMetric"] [data-testid="stMetricLabel"] *,
[data-testid="stMetric"] [data-testid="stMetricValue"],
[data-testid="stMetric"] [data-testid="stMetricValue"] * {color:#f4f6f8 !important;}
[data-testid="stMetric"] [data-testid="stMetricDelta"],
[data-testid="stMetric"] [data-testid="stMetricDelta"] * {color:#e3c98d !important;background:transparent !important;}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"],
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] * {color:#202830 !important;}
[data-testid="stSegmentedControl"] button {background:#d8dce0 !important;color:#182027 !important;border-color:#858b91 !important;}
[data-testid="stSegmentedControl"] button * {color:inherit !important;}
[data-testid="stSegmentedControl"] button[aria-pressed="true"] {background:#e3c98d !important;color:#181b20 !important;border-color:#e3c98d !important;}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea {color:#182027 !important;background:#f5f6f7 !important;}
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div {color:#182027 !important;background:#f5f6f7 !important;}
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder {color:#606872 !important;opacity:1;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] > p {color:#edf0f3;}
[data-testid="stSidebar"] [data-testid="stAlert"] [data-testid="stMarkdownContainer"] > p {color:#202830 !important;}
</style>""", unsafe_allow_html=True)
head_l, head_m, head_r = st.columns([2,3,2], vertical_alignment="center")
with head_l:
    if LOGO_PATH.is_file():
        st.image(str(LOGO_PATH), width=200)
    else:
        st.title("MAGIXITY")
with head_r:
    if hasattr(st, "segmented_control"):
        language = st.segmented_control("Language / 语言", ["中文", "English"], default="中文", key="ui_language", selection_mode="single") or "中文"
    else:
        language = st.radio("Language / 语言", ["中文", "English"], horizontal=True, key="ui_language")
    if st.session_state.get("logged_in"):
        account_col, logout_col = st.columns(2)
        with account_col:
            st.caption(st.session_state.get("username", ""))
        with logout_col:
            if st.button("退出登录" if language == "中文" else "Logout", key="header_logout"):
                for key in list(st.session_state.keys()):
                    if key != "ui_language":
                        del st.session_state[key]
                st.query_params.clear()
                st.rerun()
def tr(zh, en):
    return zh if language == "中文" else en

nz_now = datetime.now(ZoneInfo("Pacific/Auckland"))
date_code = nz_now.strftime("%Y%m%d")

# ================= Existing catalog; Excel 202612 verification pending =================
STANDARD_CABIN_CATALOG = {
    "4m x 3m Standard Edition Cabin": {"size": "4m x 3m", "cost_usd": 1600.0, "price_nzd": 4799.0},
    "6m x 3m Standard Edition Cabin": {"size": "6m x 3m", "cost_usd": 2000.0, "price_nzd": 5999.0},
    "6m x 4m Standard Edition Cabin": {"size": "6m x 4m", "cost_usd": 2400.0, "price_nzd": 6999.0},
}

INSTALL_PRICES = {"4m x 3m": 1799, "6m x 3m": 1899, "6m x 4m": 2099}

CURTAIN_WALL_CATALOG = {
    "1m Curtain Wall (Includes 1 Window) - Black": 999,
    "1m Curtain Wall (Includes 1 Window) - White": 999,
    "3m Curtain Wall (Includes 1 Window) - Black": 1899,
    "3m Curtain Wall (Includes 1 Window) - White": 1899,
    "4m Curtain Wall (Includes 1 Opening Glass Double Door) - Black": 2899,
    "4m Curtain Wall (Includes 1 Opening Glass Double Door) - White": 2899,
    "6m Curtain Wall (Includes 1 Double Door & 2 Windows) - Black": 4899,
    "6m Curtain Wall (Includes 1 Double Door & 2 Windows) - White": 4899,
    "6m Curtain Wall (Frameless Glass) - Black": 3499,
    "6m Curtain Wall (Frameless Glass) - White": 3499,
}


DOOR_WINDOW_CATALOG = {
    "Steel Single Door (Single Opening)": 450,
    "Glass Door (Single Opening)": 999,
    "Glass Door (Double Opening)": 1499,
    "Glass Door (Sliding Door)": 1499,
    "Double Sliding Windows White": 250,
    "Double Sliding Windows Black": 250,
}

LINING_FLOORING_CATALOG = {
    "Interior Ceiling Lining (sqm)": 30,
    "Interior Wall Lining - Wainscoting (sqm)": 30,
    "Exterior Wall Lining - Wainscoting (sqm)": 30,
    "Exterior Wall Lining - Black & White Marble Promo (sqm)": 28,
    "SPC Flooring - Stone Plastic Composite (sqm)": 35,
}

ROOFING_CATALOG = {
    "Single-Slope Roof (4m x 3m)": 2499,
    "Single-Slope Roof (6m x 3m)": 2999,
    "Single-Slope Roof (6m x 4m)": 3499,
    "Single-Slope Roof (8m x 3m)": 5499,
    "Single-Slope Roof (8m x 4m)": 6499,
    "Double-Slope Roof (4m x 3m)": 4499,
    "Double-Slope Roof (6m x 3m)": 6499,
    "Double-Slope Roof (6m x 4m)": 7499,
    "Double-Slope Roof (8m x 3m)": 8999,
    "Double-Slope Roof (8m x 4m)": 10999,
    "Double-Slope Roof (12m x 4m)": 12999,
}

KIT_CATALOG = {
    "Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points)": 2800,
    "Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector)": 1999,
    "Rainwater Gutter System - Black": 240,
    "Rainwater Gutter System - White": 240,
}

CABIN_STOCK_ITEMS = [
    f"{m} - {c}"
    for m in STANDARD_CABIN_CATALOG.keys()
    for c in ["Black", "White"]
]

LINING_STOCK_ITEMS = [
    "Interior Ceiling Lining - Gloss White (sqm)",
    "Interior Wall Lining - White (sqm)",
    "Interior Wall Lining - Yellow (sqm)",
    "Interior Wall Lining - Blue (sqm)",
    "Exterior Wall Lining - Light Grey Brick Pattern (sqm)",
    "Exterior Wall Lining - Oak Woodgrain (sqm)",
    "Exterior Wall Lining - Black & White Marble Pattern (sqm)",
    "SPC Flooring - Light Grey Woodgrain (sqm)",
    "SPC Flooring - Oak Woodgrain (sqm)",
]

ELECTRICAL_ADDON_STOCK_ITEMS = [
    "Electrical Upgrade - Extra Light",
    "Electrical Upgrade - Extra Power Point",
]

ALL_INVENTORY_SYNC_ITEMS = (
    CABIN_STOCK_ITEMS
    + list(CURTAIN_WALL_CATALOG.keys())
    + list(DOOR_WINDOW_CATALOG.keys())
    + LINING_STOCK_ITEMS
    + list(ROOFING_CATALOG.keys())
    + list(KIT_CATALOG.keys())
    + ELECTRICAL_ADDON_STOCK_ITEMS
)

# ================= Xero OAuth 2.0 完整接口地址拼接（防截断） =================
XERO_AUTH_BASE = "https://" + "lo" + "gin." + "xe" + "ro.com" + "/identity/connect/authorize?"
XERO_TOKEN_URL = "https://" + "iden" + "tity." + "xe" + "ro.com" + "/connect/token"
XERO_CONN_URL = "https://" + "a" + "pi." + "xe" + "ro.com" + "/connections"
XERO_INV_URL = "https://" + "a" + "pi." + "xe" + "ro.com" + "/api.xro/2.0/Invoices"

# ================= 1. 初始化云端数据库连接 =================
def clean_ascii(val: str) -> str:
    return "".join(ch for ch in str(val).strip() if 32 <= ord(ch) <= 126)

@st.cache_resource
def init_supabase() -> Client:
    raw_url = str(st.secrets["SUPABASE_URL"]).strip().rstrip("/")
    raw_key = clean_ascii(st.secrets["SUPABASE_KEY"])
    return create_client(raw_url, raw_key)

supabase = None
cloud_connected = False
try:
    supabase = init_supabase()
    cloud_connected = True
except Exception:
    pass

# ================= 2. 捕获 Xero OAuth 2.0 首次授权回调 (?code=...) =================
xero_cid = clean_ascii(st.secrets.get("XERO_CLIENT_ID", ""))
xero_csec = clean_ascii(st.secrets.get("XERO_CLIENT_SECRET", ""))
xero_redirect = clean_ascii(st.secrets.get("XERO_REDIRECT_URI", "")).rstrip("/")
xero_configured = bool(xero_cid and xero_csec and xero_redirect)

# --- 第 1 段结束 ---
# --- 第 2 段开始 ---
# ================= 3. 安全登录门禁与角色权限隔离 =================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.role = None
    st.session_state.username = ""

if not st.session_state.logged_in:
    required = ("ADMIN_USER", "ADMIN_PASS", "STAFF_USER", "STAFF_PASS")
    if any(not str(st.secrets.get(k, "")).strip() for k in required):
        st.error("Configure all four login Secrets before using the system.")
        st.stop()
    col_l, col_m, col_r = st.columns([1, 1.5, 1])
    with col_m:
        st.title("Magixity ERP V2.0")
        st.subheader(tr("请登录系统", "System Login"))
        u_input = st.text_input(tr("账号", "Username"), key="login_username")
        p_input = st.text_input(tr("密码", "Password"), type="password", key="login_password")
        if st.button(tr("登录", "Sign In"), type="primary", use_container_width=True):
            if u_input == str(st.secrets["ADMIN_USER"]).strip() and hmac.compare_digest(p_input.encode(), str(st.secrets["ADMIN_PASS"]).encode()):
                st.session_state.logged_in = True
                st.session_state.role = "admin"
                st.session_state.username = u_input
                st.rerun()
            elif u_input == str(st.secrets["STAFF_USER"]).strip() and hmac.compare_digest(p_input.encode(), str(st.secrets["STAFF_PASS"]).encode()):
                st.session_state.logged_in = True
                st.session_state.role = "staff"
                st.session_state.username = u_input
                st.rerun()
            else:
                st.error(tr("❌ 账号或密码错误，请重试。", 'Invalid username or password. Please try again.'))
    st.stop()

is_admin = (st.session_state.role == "admin")

if "code" in st.query_params and xero_configured:
    expected = st.session_state.pop("oauth_state", "")
    if not is_admin or not expected or not hmac.compare_digest(expected, str(st.query_params.get("state", ""))):
        st.query_params.clear()
        st.error("Invalid or expired Xero authorization. Please reconnect as administrator.")
        st.stop()
    auth_code = st.query_params["code"]
    try:
        token_resp = requests.post(
            XERO_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": xero_redirect,
            },
            auth=(xero_cid, xero_csec),
            timeout=15,
        )
        if token_resp.status_code == 200:
            t_data = token_resp.json()
            acc_tok = t_data.get("access_token", "")
            ref_tok = t_data.get("refresh_token", "")
            conn_resp = requests.get(
                XERO_CONN_URL,
                headers={"Authorization": f"Bearer {acc_tok}", "Accept": "application/json"},
                timeout=15,
            )
            ten_id = conn_resp.json()[0]["tenantId"] if (conn_resp.status_code == 200 and conn_resp.json()) else ""
            st.session_state["xero_refresh_token"] = ref_tok
            st.session_state["xero_tenant_id"] = ten_id
            if cloud_connected:
                supabase.table("xero_auth").upsert({
                    "id": 1,
                    "refresh_token": ref_tok,
                    "tenant_id": ten_id,
                    "updated_at": nz_now.isoformat(),
                }).execute()
            st.query_params.clear()
            st.rerun()
        else:
            st.error(f"Xero 授权换取令牌失败: {token_resp.text}")
            st.query_params.clear()
    except Exception as e:
        st.error(f"Xero 回调处理异常: {e}")
        st.query_params.clear()


# ================= 4. 动态主题换肤 CSS 引擎 =================
if "custom_css" not in st.session_state:
    st.session_state.custom_css = ""


# ================= 5. Xero OAuth 2.0 自动续期与发票读取引擎 =================
def parse_xero_date(xero_date_str: str) -> str:
    if not xero_date_str:
        return ""
    match = re.search(r"/Date\((\d+)", str(xero_date_str))
    if match:
        ts_ms = int(match.group(1))
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=ZoneInfo("Pacific/Auckland")).strftime("%Y-%m-%d")
    return str(xero_date_str)[:10]

def get_xero_auth_url() -> str:
    params = {
        "response_type": "code",
        "client_id": xero_cid,
        "redirect_uri": xero_redirect,
        "scope": "offline_access accounting.invoices.read accounting.payments.read accounting.contacts.read",
        "state": st.session_state.setdefault("oauth_state", secrets.token_urlsafe(32)),
    }
    return XERO_AUTH_BASE + urllib.parse.urlencode(params)

@st.cache_data(ttl=180)
def fetch_xero_invoices_oauth(client_id: str, client_secret: str, refresh_token: str, tenant_id: str):
    if not refresh_token or not tenant_id:
        return None, "NEED_AUTH"
    try:
        ref_resp = requests.post(
            XERO_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            auth=(client_id, client_secret),
            timeout=15,
        )
        if ref_resp.status_code != 200:
            return None, "NEED_AUTH"

        t_json = ref_resp.json()
        new_access_token = t_json.get("access_token", "")
        new_refresh_token = t_json.get("refresh_token", "")

        if new_refresh_token:
            st.session_state["xero_refresh_token"] = new_refresh_token
            if cloud_connected:
                try:
                    supabase.table("xero_auth").upsert({
                        "id": 1,
                        "refresh_token": new_refresh_token,
                        "tenant_id": tenant_id,
                        "updated_at": nz_now.isoformat(),
                    }).execute()
                except Exception:
                    pass

        headers = {
            "Authorization": f"Bearer {new_access_token}",
            "Xero-tenant-id": tenant_id,
            "Accept": "application/json",
        }
        inv_resp = requests.get(
            XERO_INV_URL,
            headers=headers,
            params={"where": 'Type=="ACCREC" AND Status!="DELETED" AND Status!="VOIDED"'},
            timeout=20,
        )
        if inv_resp.status_code != 200:
            return None, f"读取 Xero 发票失败 ({inv_resp.status_code}): {inv_resp.text}"

        return inv_resp.json().get("Invoices", []), None
    except Exception as e:
        return None, f"连接 Xero 异常: {e}"


# ================= 6. 加载业务数据表 =================
def get_fallback_data():
    df_inv = pd.DataFrame(columns=["id", "型号 Model", "现货数量 In Stock", "在途数量 In Transit", "货柜号 Container", "预计到港 ETA"])
    df_crm = pd.DataFrame(columns=["id", "客户姓名 Name", "电话 Phone", "来源 Source", "意向型号 Model", "送货地 Location", "状态 Status", "备注 Notes"])
    df_ads = pd.DataFrame(columns=["id", "平台 Platform", "本月花费 Spend(NZD)", "带来询盘 Leads", "已成交 Deals"])
    df_proj = pd.DataFrame(columns=[
        "id", "delivery_date", "warranty_end_date", "xero_invoice", "customer_name",
        "phone", "email", "service_type", "model", "quantity", "site_address", "notes"
    ])
    return df_inv, df_crm, df_ads, df_proj

try:
    if not cloud_connected:
        raise RuntimeError("Supabase 未连接")

    inv_res = supabase.table("inventory").select("*").order("id").execute()
    if inv_res.data:
        df_inv = pd.DataFrame(inv_res.data).rename(columns={
            "model": "型号 Model",
            "in_stock": "现货数量 In Stock",
            "in_transit": "在途数量 In Transit",
            "container": "货柜号 Container",
            "eta": "预计到港 ETA",
        })
        for col in ["id", "型号 Model", "现货数量 In Stock", "在途数量 In Transit", "货柜号 Container", "预计到港 ETA"]:
            if col not in df_inv.columns:
                df_inv[col] = 0 if "数量" in col else ""
    else:
        df_inv = pd.DataFrame(columns=["id", "型号 Model", "现货数量 In Stock", "在途数量 In Transit", "货柜号 Container", "预计到港 ETA"])

    crm_res = supabase.table("crm").select("*").order("id").execute()
    if crm_res.data:
        df_crm = pd.DataFrame(crm_res.data).rename(columns={
            "name": "客户姓名 Name", "phone": "电话 Phone", "source": "来源 Source",
            "model": "意向型号 Model", "location": "送货地 Location", "status": "状态 Status", "notes": "备注 Notes"
        })
    else:
        df_crm = pd.DataFrame(columns=["id", "客户姓名 Name", "电话 Phone", "来源 Source", "意向型号 Model", "送货地 Location", "状态 Status", "备注 Notes"])

    ads_res = supabase.table("ads").select("*").order("id").execute()
    if ads_res.data:
        df_ads = pd.DataFrame(ads_res.data).rename(columns={
            "platform": "平台 Platform", "spend_nzd": "本月花费 Spend(NZD)", "leads": "带来询盘 Leads", "deals": "已成交 Deals"
        })
    else:
        df_ads = pd.DataFrame(columns=["id", "平台 Platform", "本月花费 Spend(NZD)", "带来询盘 Leads", "已成交 Deals"])

    proj_res = supabase.table("delivered_projects").select("*").order("delivery_date", desc=True).execute()
    if proj_res.data:
        df_proj = pd.DataFrame(proj_res.data)
    else:
        df_proj = pd.DataFrame(columns=[
            "id", "delivery_date", "warranty_end_date", "xero_invoice", "customer_name",
            "phone", "email", "service_type", "model", "quantity", "site_address", "notes"
        ])
except Exception as db_err:
    df_inv, df_crm, df_ads, df_proj = get_fallback_data()
    cloud_connected = False
    st.warning(tr("云端业务数据读取失败。为防止错误库存或客户记录被写入，已暂停云端写入。请管理员检查 Supabase 配置及数据表。", "Cloud data could not be loaded. Cloud writes are disabled to protect stock and customer records. Ask an administrator to check Supabase configuration and tables."))
    if is_admin:
        with st.expander(tr("数据库诊断", "Database diagnostics")):
            st.code(type(db_err).__name__ + ": " + str(getattr(db_err, "code", "")))

# ================= 侧边栏：账号状态、Xero连接状态、公司抬头、Logo与收款账号 =================
nav_labels = [tr("销售与报价", "Sales & Quotes"), tr("财务管理", "Finance"), tr("库存管理", "Inventory"), tr("项目与质保", "Projects & Warranty"), tr("客户管理", "CRM"), tr("广告管理", "Advertising"), tr("官网联动", "Website")]
if not is_admin:
    nav_labels = [nav_labels[i] for i in (0,2,3,4)]
nav_index = st.sidebar.radio(tr("业务导航", "Navigation"), list(range(len(nav_labels))), format_func=lambda i: nav_labels[i], key="nav_index")

with st.sidebar:
    st.title(tr("🏢 Magixity 控制台", 'Magixity Console'))
    role_label = "👑 老板管理员 (全权限)" if is_admin else "👤 员工账号 (标准权限)"

    saved_ref_tok = st.session_state.get("xero_refresh_token", "")
    saved_ten_id = st.session_state.get("xero_tenant_id", "")
    if is_admin and not saved_ref_tok and cloud_connected and xero_configured:
        try:
            xa_res = supabase.table("xero_auth").select("*").eq("id", 1).execute()
            if xa_res.data:
                saved_ref_tok = xa_res.data[0].get("refresh_token", "")
                saved_ten_id = xa_res.data[0].get("tenant_id", "")
                st.session_state["xero_refresh_token"] = saved_ref_tok
                st.session_state["xero_tenant_id"] = saved_ten_id
        except Exception:
            pass

    xero_raw_list, xero_err_msg = (None, "未配置密钥")
    xero_status_lookup = {}
    if is_admin and xero_configured:
        xero_raw_list, xero_err_msg = fetch_xero_invoices_oauth(xero_cid, xero_csec, saved_ref_tok, saved_ten_id)
        if xero_raw_list:
            for xinv in xero_raw_list:
                inv_no = str(xinv.get("InvoiceNumber", "")).strip()
                st_code = xinv.get("Status", "")
                amt_due = float(xinv.get("AmountDue", 0) or 0)
                amt_paid = float(xinv.get("AmountPaid", 0) or 0)
                if inv_no:
                    if st_code == "PAID":
                        xero_status_lookup[inv_no] = f"✅ 已付清 (${amt_paid:,.2f})"
                    elif amt_paid > 0:
                        xero_status_lookup[inv_no] = f"🟡 已付 ${amt_paid:,.2f} / 欠 ${amt_due:,.2f}"
                    elif st_code == "AUTHORISED":
                        xero_status_lookup[inv_no] = f"⏳ 待收款 (${amt_due:,.2f})"
                    else:
                        xero_status_lookup[inv_no] = f"📝 {st_code}"

    if not xero_configured:
        xero_badge = "🟡 待填 Secrets 密钥"
    elif xero_err_msg == "NEED_AUTH":
        xero_badge = "🟠 待点击授权登录"
    elif xero_err_msg:
        xero_badge = "🔴 连接异常"
    else:
        xero_badge = "🟢 已连通"

    st.success(f"当前登录：`{st.session_state.username}`\n\n角色：**{role_label}**\n\n云端数据库：{'🟢 已连接' if cloud_connected else '🟡 备用'}\n\nXero 实时对账：{xero_badge}")

    st.divider()
    secret_key = clean_ascii(st.secrets.get("OPENAI_API_KEY", ""))
    if secret_key.startswith("sk-"):
        api_key = secret_key
        st.caption(tr("✅ AI 语音/指令密钥已从后台安全加载", 'AI credentials loaded securely'))
    else:
        api_key = st.text_input(tr("🔑 输入 OpenAI API Key (开启AI语音/指令)", 'OpenAI API key'), type="password", key="v2_widget_463")
    
    st.divider()
    st.subheader(tr("💱 三币种实时参考汇率", 'Reference exchange rates'))
    usd_to_nzd = st.number_input("1 USD = ? NZD", value=1.68, step=0.01)
    usd_to_cny = st.number_input("1 USD = ? CNY", value=7.25, step=0.01)
    nzd_to_cny = round(usd_to_cny / usd_to_nzd, 4)
    st.info(f"当前换算：**1 NZD ≈ {nzd_to_cny} CNY**")
    
    st.divider()
    st.subheader(tr("🧾 正式发票/报价单抬头信息", 'Invoice / quotation company details'))
    uploaded_logo = None  # Single company brand asset
    comp_name = st.text_input(tr("公司名称 (Company Name)", 'Company Name'), "MAGIXITY TRADING LIMITED", key="v2_widget_475")
    comp_addr = st.text_input(tr("公司地址 (Address)", 'Address'), "69 Foundry Road, Silverdale, Auckland 0932", key="v2_widget_476")
    comp_phone = st.text_input(tr("联系电话 (Phone)", 'Phone'), "+64 22 038 0120", key="v2_widget_477")
    comp_email = st.text_input(tr("公司邮箱 (Email)", 'Email'), "info@magixity.co.nz", key="v2_widget_478")
    comp_gst = st.text_input(tr("GST 税号 (GST Number)", 'GST Number'), "141-838-644", key="v2_widget_479")
    
    st.markdown(tr("**🏦 银行收款账号 (印在单据底部)**", '**Bank payment details**'))
    bank_name = st.text_input(tr("开户银行 (Bank)", 'Bank'), "ANZ Bank New Zealand", key="v2_widget_482")
    bank_acc_name = st.text_input(tr("账户名称 (Account Name)", 'Account Name'), "Magixity Trading Limited", key="v2_widget_483")
    bank_acc_num = st.text_input(tr("银行账号 (Account Number)", 'Account Number'), "06-0489-0835870-01", key="v2_widget_484")

# ================= 顶部：中英文语音 & 文字 AI 指挥官 =================
st.header(tr("🎙️ AI 智能指挥官 (支持中英文语音/文字录入、查数、口头换肤)", 'AI assistant (voice and text)'))
col_voice, col_text = st.columns([1, 2])

with col_voice:
    audio_value = st.audio_input(tr("按住说话 (支持中英混合指令)", 'Record a voice command'), key="v2_widget_491")

with col_text:
    text_command = st.text_input(tr("输入指令（如：新增客户 Mike 电话 021555666 来源 Facebook 想要 6m x 4m 送到 Albany / 把网页背景改成深蓝色商务风）", 'Enter a command, e.g. add a customer or check stock'), key="v2_widget_494")
    run_cmd = st.button(tr("🚀 执行指令", 'Run command'), type="primary")

final_prompt = ""
if audio_value and api_key and api_key.startswith("sk-"):
    client = OpenAI(api_key=api_key)
    transcript = client.audio.transcriptions.create(model="whisper-1", file=audio_value)
    final_prompt = transcript.text
    st.success(f"🗣️ 语音识别结果：{final_prompt}")
elif run_cmd and text_command:
    final_prompt = text_command

if final_prompt:
    if not api_key or not api_key.startswith("sk-"):
        st.warning(tr("⚠️ 请先在 Streamlit Secrets 或左侧边栏填入有效的 OpenAI API Key（以 sk- 开头）。", 'Configure OPENAI_API_KEY in Secrets.'))
    else:
        client = OpenAI(api_key=api_key)
        inv_context = df_inv.drop(columns=["id"], errors="ignore").to_dict(orient="records")
        sys_prompt = (
            f"你是 Magixity Trading Limited 的智能业务助手。当前用户角色：{'管理员' if is_admin else '普通员工'}。"
            f"当前库存数据：{inv_context}。当前客户数据：{df_crm.to_dict(orient='records')}。"
            '1. 如果用户要求【新增客户】，严格返回 JSON：{"action": "add_crm", "data": {"name": "", "phone": "", "source": "", "model": "", "location": "", "status": "新询盘 New", "notes": ""}} '
            '2. 如果用户要求【美化网页/换肤/改颜色/改字体】，严格返回 JSON：{"action": "update_css", "css": "有效的Streamlit CSS代码", "msg": "已为您切换界面风格"} '
            "3. 如果用户要求【查询数据或汇报情况】，直接用简明清晰的中文回答。"
        )
        res = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": final_prompt}]
        )
        reply = res.choices[0].message.content
        if '"action": "add_crm"' in reply:
            try:
                clean_json = reply[reply.find("{"):reply.rfind("}")+1]
                parsed = json.loads(clean_json)
                if cloud_connected:
                    supabase.table("crm").insert(parsed["data"]).execute()
                st.success(f"✅ AI 已自动将客户 **{parsed['data']['name']}** 录入 CRM 系统！")
                st.rerun()
            except Exception as e:
                st.error(f"录入异常：{e}")
        elif '"action": "update_css"' in reply:
            if is_admin:
                parsed = json.loads(reply[reply.find("{"):reply.rfind("}")+1])
                st.info("V2.0 uses a fixed company theme; arbitrary CSS is disabled.")
            else:
                st.warning(tr("⚠️ 仅老板管理员账号支持修改网页视觉主题。", 'Only administrators can change the theme.'))
        else:
            st.info(f"🤖 **AI 回复：**\n\n{reply}")

st.divider()

# ================= 主功能区（按角色动态分配标签页） =================
# --- 第 2 段结束 ---
# --- 第 3 段开始 ---
# --- 模块 1：正式税务发票/报价单 + Xero CSV + 国际企业级PDF排版 ---
if nav_index == 0:
    st.subheader(tr("一键生成国际商务风 PDF 税务发票/报价单 & Xero 导入表", 'PDF quotations / tax invoices and Xero CSV'))
    c1, c2 = st.columns([1.25, 1])
    
    with c1:
        st.markdown(tr("#### 1. 单据类型与客户信息", '#### 1. Document and customer details'))
        col_doc1, col_doc2 = st.columns(2)
        with col_doc1:
            doc_type = st.selectbox(tr("单据抬头类型 (Document Type)", 'Document Type'), ["FORMAL QUOTATION", "TAX INVOICE", "TAX INVOICE / QUOTE"], key="v2_widget_557")
        with col_doc2:
            auto_prefix = "QU" if "QUOTATION" in doc_type else "INV"
            default_doc_no = f"{auto_prefix}-{date_code}-{nz_now:%H%M%S}-{uuid.uuid4().hex[:6]}"
            if "last_doc_type" not in st.session_state or st.session_state.last_doc_type != doc_type:
                st.session_state.last_doc_type = doc_type
                st.session_state.doc_number_val = default_doc_no
            doc_number = st.text_input(tr("单据编号 (自动匹配前缀，可手动改)", 'Document number (editable)'), key="doc_number_val")

        cust_name = st.text_input(tr("客户名称 (Customer Name)", 'Customer Name'), value="", placeholder="请输入客户姓名 (如: Dave Johnson)", key="v2_widget_566")
        cust_email = st.text_input(tr("客户邮箱/电话 (Customer Contact - 选填)", 'Customer Contact (optional)'), value="", placeholder="请输入电话或邮箱", key="v2_widget_567")
        cust_addr = st.text_input(tr("送货地址 (Delivery Address)", 'Delivery Address'), value="", placeholder="请输入送货或安装地址", key="v2_widget_568")
        
        st.markdown(tr("#### 2. 选择箱房型号与颜色 (Standard Cabin Models)", '#### 2. Standard cabin models and colours'))
        cabin_models_list = list(STANDARD_CABIN_CATALOG.keys())
        cabin_colors_list = ["Black (黑色)", "White (白色)"]

        if "quote_cabins" not in st.session_state or not st.session_state.quote_cabins:
            st.session_state.quote_cabins = [
                {"model": "6m x 3m Standard Edition Cabin", "color": "Black (黑色)", "qty": 1}
            ]

        cabins_to_remove = []
        for idx, c_item in enumerate(st.session_state.quote_cabins):
            col_m, col_col, col_q, col_del = st.columns([2.4, 1.3, 0.9, 0.45])
            with col_m:
                m_idx = cabin_models_list.index(c_item["model"]) if c_item["model"] in cabin_models_list else 1
                sel_m = st.selectbox(
                    tr(f"箱房型号 #{idx + 1}", f"Cabin model #{idx + 1}"),
                    cabin_models_list,
                    index=m_idx,
                    key=f"cabin_model_{idx}"
                )
            with col_col:
                c_idx = cabin_colors_list.index(c_item["color"]) if c_item["color"] in cabin_colors_list else 0
                sel_c = st.selectbox(
                    tr("框架颜色", 'Frame colour'),
                    cabin_colors_list,
                    index=c_idx,
                    key=f"cabin_color_{idx}"
                )
            with col_q:
                sel_q = st.number_input(
                    tr("数量 (Qty)", 'Quantity'),
                    min_value=0,
                    value=int(c_item.get("qty", 1)),
                    step=1,
                    key=f"cabin_qty_{idx}"
                )
            with col_del:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                if len(st.session_state.quote_cabins) > 1:
                    if st.button("🗑️", key=f"del_cabin_{idx}", help="删除此房型"):
                        cabins_to_remove.append(idx)

            st.session_state.quote_cabins[idx] = {"model": sel_m, "color": sel_c, "qty": sel_q}

        if cabins_to_remove:
            for r_idx in sorted(cabins_to_remove, reverse=True):
                st.session_state.quote_cabins.pop(r_idx)
            st.rerun()

        if st.button(tr("➕ 添加其他房型 (+ Add Another Cabin)", 'Add another cabin'), key="btn_add_cabin"):
            st.session_state.quote_cabins.append(
                {"model": "4m x 3m Standard Edition Cabin", "color": "White (白色)", "qty": 1}
            )
            st.rerun()

        primary_cabin = st.session_state.quote_cabins[0]
        size_prefix = STANDARD_CABIN_CATALOG[primary_cabin["model"]]["size"]

        st.markdown(tr("#### 3. 玻璃幕墙升级 (Curtain Wall Options)", '#### 3. Curtain wall options'))
        cw_base_prices = {"None (无玻璃幕墙)": 0, **{name.rsplit(" - ",1)[0]: price for name,price in CURTAIN_WALL_CATALOG.items() if name.endswith(" - Black")}}
        col_cw1, col_cw2, col_cw3 = st.columns([2.4, 1.3, 0.9])
        with col_cw1:
            sel_cw_base = st.selectbox(
                tr("选择玻璃幕墙款式", 'Curtain wall style'),
                list(cw_base_prices.keys()),
                format_func=lambda x: x if cw_base_prices[x] == 0 else f"{x} - ${cw_base_prices[x]:,}"
            , key="v2_widget_632")
        with col_cw2:
            sel_cw_color = st.selectbox(tr("幕墙框架颜色", 'Curtain wall frame colour'), ["Black (黑色)", "White (白色)"], key="cw_frame_color")
        with col_cw3:
            qty_cw = st.number_input(tr("幕墙数量", 'Curtain wall quantity'), min_value=1, value=1, step=1, key="cw_qty_input")

        cw_price = CURTAIN_WALL_CATALOG[f"{sel_cw_base} - {sel_cw_color.split(' (')[0]}"] if cw_base_prices[sel_cw_base] else 0
        cw_clean_name = f"{sel_cw_base} - {sel_cw_color.split(' (')[0]}" if cw_price > 0 else ""

        st.markdown(tr("#### 4. 门窗升级 (Doors & Windows - 全系门窗均分黑白两色)", '#### 4. Doors and windows'))
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            qty_steel_door_b = st.number_input("Steel Single Door - Black ($450)", min_value=0, value=0, key="quote_qty_steel_door_b")
            qty_single_door_b = st.number_input("Glass Door (Single Opening) - Black ($999)", min_value=0, value=0, key="quote_qty_single_door_b")
            qty_double_door_b = st.number_input("Glass Door (Double Opening) - Black ($1,499)", min_value=0, value=0, key="quote_qty_double_door_b")
            qty_sliding_door_b = st.number_input("Glass Door (Sliding Door) - Black ($1,499)", min_value=0, value=0, key="quote_qty_sliding_door_b")
            qty_win_black = st.number_input("Double Sliding Windows - Black ($250)", min_value=0, value=0, key="quote_qty_win_black")
        with col_d2:
            qty_steel_door_w = st.number_input("Steel Single Door - White ($450)", min_value=0, value=0, key="quote_qty_steel_door_w")
            qty_single_door_w = st.number_input("Glass Door (Single Opening) - White ($999)", min_value=0, value=0, key="quote_qty_single_door_w")
            qty_double_door_w = st.number_input("Glass Door (Double Opening) - White ($1,499)", min_value=0, value=0, key="quote_qty_double_door_w")
            qty_sliding_door_w = st.number_input("Glass Door (Sliding Door) - White ($1,499)", min_value=0, value=0, key="quote_qty_sliding_door_w")
            qty_win_white = st.number_input("Double Sliding Windows - White ($250)", min_value=0, value=0, key="quote_qty_win_white")


        st.markdown(tr("#### 5. 内外装饰板与地板 (按平米计价 + 颜色选择)", '#### 5. Decorative panels and flooring'))
        col_cl1, col_cl2 = st.columns([1, 1.3])
        with col_cl1:
            sqm_ceiling = st.number_input(tr("升级天花板 Ceiling Lining ($30/m²)", 'Ceiling lining ($30/m²)'), min_value=0.0, value=0.0, step=1.0, key="v2_widget_664")
        with col_cl2:
            color_ceiling = st.selectbox(tr("天花板颜色 (Ceiling Colour)", 'Ceiling colour'), ["Gloss White (亮白)"], key="v2_widget_666")

        col_iw1, col_iw2 = st.columns([1, 1.3])
        with col_iw1:
            sqm_int_wall = st.number_input(tr("内墙装饰板 Interior Wall ($30/m²)", 'Interior wall ($30/m²)'), min_value=0.0, value=0.0, step=1.0, key="v2_widget_670")
        with col_iw2:
            color_int_wall = st.selectbox(tr("内墙板颜色 (Interior Wall Colour)", 'Interior wall colour'), ["White (白色)", "Yellow (黄色)", "Blue (蓝色)"], key="v2_widget_672")

        col_ew1, col_ew2 = st.columns([1, 1.3])
        with col_ew1:
            sqm_ext_wall = st.number_input(tr("外墙装饰板 Exterior Wall ($28 marble / $30 other per m²)", 'Exterior wall ($28 marble / $30 other per m²)'), min_value=0.0, value=0.0, step=1.0, key="v2_widget_676")
        with col_ew2:
            color_ext_wall = st.selectbox(tr("外墙板颜色 (Exterior Wall Colour)", 'Exterior wall colour'), ["Light Grey Brick Pattern (浅灰砖纹)", "Oak Woodgrain (Oak木纹)", "Black & White Marble Pattern (黑白大理石斑点)"], key="v2_widget_678")

        col_fl1, col_fl2 = st.columns([1, 1.3])
        with col_fl1:
            sqm_spc = st.number_input(tr("石塑地板 SPC Flooring ($35/m²)", 'SPC flooring ($35/m²)'), min_value=0.0, value=0.0, step=1.0, key="v2_widget_682")
        with col_fl2:
            color_spc = st.selectbox(tr("地板颜色 (SPC Flooring Colour)", 'Flooring colour'), ["Light Grey Woodgrain (浅灰木纹)", "Oak Woodgrain (Oak木纹)"], key="v2_widget_684")

        st.markdown(tr("#### 6. 屋顶升级与安装水电服务 (Roofing & Services)", '#### 6. Roofing and services'))
        install_prices = INSTALL_PRICES
        inst_fee = install_prices.get(size_prefix, 1899)

        roof_display_options = {"Standard Flat Roof - Included ($0)": ("", 0)}
        for r_name, r_val in ROOFING_CATALOG.items():
            roof_display_options[f"{r_name} - +${r_val:,}"] = (r_name, r_val)
        selected_roof_label = st.selectbox(tr("屋顶类型 (Roofing Upgrade)", 'Roofing upgrade'), list(roof_display_options.keys()), key="v2_widget_693")
        roof_clean_name, roof_price = roof_display_options[selected_roof_label]

        st.markdown(tr("**现场专业安装费 (Professional Installation Fee — 可多选并填安装套数)：**", '**Professional installation — select sizes and quantities**'))
        col_i1, col_i2, col_i3 = st.columns(3)
        with col_i1:
            inst_4x3_on = st.checkbox(tr(f"4m x 3m 安装 (${INSTALL_PRICES['4m x 3m']:,}/套)", f"4m x 3m installation (${INSTALL_PRICES['4m x 3m']:,}/unit)"), value=False, key="v2_widget_699")
            qty_inst_4x3 = st.number_input(tr("4x3 安装数量", '4x3 installation quantity'), min_value=1, value=1, step=1, key="q_inst_4x3") if inst_4x3_on else 0
        with col_i2:
            inst_6x3_on = st.checkbox(tr(f"6m x 3m 安装 (${INSTALL_PRICES['6m x 3m']:,}/套)", f"6m x 3m installation (${INSTALL_PRICES['6m x 3m']:,}/unit)"), value=False, key="v2_widget_702")
            qty_inst_6x3 = st.number_input(tr("6x3 安装数量", '6x3 installation quantity'), min_value=1, value=1, step=1, key="q_inst_6x3") if inst_6x3_on else 0
        with col_i3:
            inst_6x4_on = st.checkbox(tr(f"6m x 4m 安装 (${INSTALL_PRICES['6m x 4m']:,}/套)", f"6m x 4m installation (${INSTALL_PRICES['6m x 4m']:,}/unit)"), value=False, key="v2_widget_705")
            qty_inst_6x4 = st.number_input(tr("6x4 安装数量", '6x4 installation quantity'), min_value=1, value=1, step=1, key="q_inst_6x4") if inst_6x4_on else 0

        add_bath = st.checkbox(tr("卫浴套件 Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points: +$2,800 NZD)", 'Bathroom setup (+$2,800 NZD)'), value=False, key="v2_widget_708")
        add_elec = st.checkbox(tr("电路套件 Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector: +$1,999 NZD)", 'Electrical kit (+$1,999 NZD)'), value=False, key="v2_widget_709")

        extra_lights_qty = 0
        extra_sockets_qty = 0
        if add_elec:
            col_el1, col_el2 = st.columns(2)
            with col_el1:
                extra_lights_qty = st.number_input(tr("额外增加灯具 Extra Lights (+$150/个)", 'Extra lights (+$150/unit)'), min_value=0, value=0, step=1, key="v2_widget_716")
            with col_el2:
                extra_sockets_qty = st.number_input(tr("额外增加插座 Extra Power Points (+$120/个)", 'Extra power points (+$120/unit)'), min_value=0, value=0, step=1, key="v2_widget_718")
        col_gt1, col_gt2 = st.columns(2)
        with col_gt1:
            qty_gutter_b = st.number_input(tr("雨水槽 Rainwater Gutter - Black ($240/套)", 'Additional rainwater gutter - Black ($240/unit)'), min_value=0, value=0, step=1, key="v2_widget_721")
        with col_gt2:
            qty_gutter_w = st.number_input(tr("雨水槽 Rainwater Gutter - White ($240/套)", 'Additional rainwater gutter - White ($240/unit)'), min_value=0, value=0, step=1, key="v2_widget_723")
        
        st.markdown(tr("#### 7. 运费、自定义附加项与折扣", '#### 7. Delivery, custom items and discounts'))
        if "custom_addons" not in st.session_state:
            st.session_state.custom_addons = []

        addons_to_remove = []
        for idx, ad_item in enumerate(st.session_state.custom_addons):
            col_ca1, col_ca2, col_ca3, col_ca4 = st.columns([2.2, 1.1, 0.85, 0.45])
            with col_ca1:
                ad_name = st.text_input(
                    tr(f"自定义附加项 #{idx + 1} 名称", f"Custom item #{idx + 1} name"),
                    value=ad_item.get("name", ""),
                    placeholder="如: Rainwater Gutter / Extra Install",
                    key=f"addon_name_{idx}"
                )
            with col_ca2:
                ad_price = st.number_input(
                    tr("单价 (NZD)", 'Unit price (NZD)'),
                    min_value=0.0,
                    value=max(0.0, float(ad_item.get("price", 0.0))),
                    step=10.0,
                    key=f"addon_price_{idx}"
                )
            with col_ca3:
                ad_qty = st.number_input(
                    tr("数量", 'Quantity'),
                    min_value=1,
                    value=int(ad_item.get("qty", 1)),
                    step=1,
                    key=f"addon_qty_{idx}"
                )
            with col_ca4:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                if st.button("🗑️", key=f"del_addon_{idx}", help="删除此附加项"):
                    addons_to_remove.append(idx)

            st.session_state.custom_addons[idx] = {"name": ad_name, "price": ad_price, "qty": ad_qty}

        if addons_to_remove:
            for r_idx in sorted(addons_to_remove, reverse=True):
                st.session_state.custom_addons.pop(r_idx)
            st.rerun()

        if st.button(tr("➕ 添加自定义附加项 (+ Add Custom Item)", 'Add custom item'), key="btn_add_custom_item"):
            st.session_state.custom_addons.append({"name": "", "price": 0.0, "qty": 1})
            st.rerun()

        delivery_fee = st.number_input(tr("吊车/卡车运费 Delivery Fee (NZD, 不含税)", 'Delivery fee (NZD, excl. GST)'), min_value=0.0, value=0.0, step=50.0, key="v2_widget_771")
    
        col_d_pct, col_dep = st.columns(2)
        with col_d_pct:
            max_disc = 20 if is_admin else 5
            discount_pct = st.slider(tr("整单折扣比例 Discount (员工上限5%, 管理员20%)", 'Order discount (staff max 5%, admin max 20%)'), 0, max_disc, 0, key="v2_widget_776")
            st.caption(tr("超过5%须管理层批准。", "Discounts above 5% require management approval."))
        with col_dep:
            deposit_pct = 50 if any(c["qty"] > 0 for c in st.session_state.quote_cabins) and (qty_inst_4x3 + qty_inst_6x3 + qty_inst_6x4 > 0) else 100
            st.info(tr("50% 定金，安装完成后付清尾款", "50% deposit; balance on installation completion") if deposit_pct == 50 else tr("发货或提货前付清100%", "100% upfront before dispatch or collection"))

    with c2:
        en_int_wall = color_int_wall.split(" (")[0]
        en_ext_wall = color_ext_wall.split(" (")[0]
        en_ceiling = color_ceiling.split(" (")[0]
        en_spc = color_spc.split(" (")[0]

        line_items = []
        total_cabin_cost_usd = 0.0
        total_cabin_rev_nzd = 0.0

        for c_item in st.session_state.quote_cabins:
            m_name = c_item["model"]
            c_en = c_item["color"].split(" (")[0]
            c_qty = int(c_item["qty"])
            if c_qty <= 0:
                continue
            c_info = STANDARD_CABIN_CATALOG.get(m_name, {"cost_usd": 0.0, "price_nzd": 0.0})
            u_price = float(c_info["price_nzd"])
            u_cost = float(c_info["cost_usd"])
            line_total = u_price * c_qty
            total_cabin_cost_usd += u_cost * c_qty
            total_cabin_rev_nzd += line_total
            line_items.append({
                "desc": f"{m_name} - {c_en} Frame (Standard Flat Roof)",
                "qty": c_qty,
                "unit": u_price,
                "total": line_total
            })

        if cw_price > 0:
            line_items.append({"desc": cw_clean_name, "qty": qty_cw, "unit": cw_price, "total": cw_price * qty_cw})
        if qty_steel_door_b > 0:
            line_items.append({"desc": "Steel Single Door (Single Opening) - Black", "qty": qty_steel_door_b, "unit": DOOR_WINDOW_CATALOG["Steel Single Door (Single Opening)"], "total": DOOR_WINDOW_CATALOG["Steel Single Door (Single Opening)"] * qty_steel_door_b})
        if qty_steel_door_w > 0:
            line_items.append({"desc": "Steel Single Door (Single Opening) - White", "qty": qty_steel_door_w, "unit": DOOR_WINDOW_CATALOG["Steel Single Door (Single Opening)"], "total": DOOR_WINDOW_CATALOG["Steel Single Door (Single Opening)"] * qty_steel_door_w})
        if qty_single_door_b > 0:
            line_items.append({"desc": "Glass Door (Single Opening) - Black", "qty": qty_single_door_b, "unit": DOOR_WINDOW_CATALOG["Glass Door (Single Opening)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Single Opening)"] * qty_single_door_b})
        if qty_single_door_w > 0:
            line_items.append({"desc": "Glass Door (Single Opening) - White", "qty": qty_single_door_w, "unit": DOOR_WINDOW_CATALOG["Glass Door (Single Opening)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Single Opening)"] * qty_single_door_w})
        if qty_double_door_b > 0:
            line_items.append({"desc": "Glass Door (Double Opening) - Black", "qty": qty_double_door_b, "unit": DOOR_WINDOW_CATALOG["Glass Door (Double Opening)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Double Opening)"] * qty_double_door_b})
        if qty_double_door_w > 0:
            line_items.append({"desc": "Glass Door (Double Opening) - White", "qty": qty_double_door_w, "unit": DOOR_WINDOW_CATALOG["Glass Door (Double Opening)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Double Opening)"] * qty_double_door_w})
        if qty_sliding_door_b > 0:
            line_items.append({"desc": "Glass Door (Sliding Door) - Black", "qty": qty_sliding_door_b, "unit": DOOR_WINDOW_CATALOG["Glass Door (Sliding Door)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Sliding Door)"] * qty_sliding_door_b})
        if qty_sliding_door_w > 0:
            line_items.append({"desc": "Glass Door (Sliding Door) - White", "qty": qty_sliding_door_w, "unit": DOOR_WINDOW_CATALOG["Glass Door (Sliding Door)"], "total": DOOR_WINDOW_CATALOG["Glass Door (Sliding Door)"] * qty_sliding_door_w})
        if qty_win_black > 0:
            line_items.append({"desc": "Double Sliding Windows - Black", "qty": qty_win_black, "unit": DOOR_WINDOW_CATALOG["Double Sliding Windows Black"], "total": DOOR_WINDOW_CATALOG["Double Sliding Windows Black"] * qty_win_black})
        if qty_win_white > 0:
            line_items.append({"desc": "Double Sliding Windows - White", "qty": qty_win_white, "unit": DOOR_WINDOW_CATALOG["Double Sliding Windows White"], "total": DOOR_WINDOW_CATALOG["Double Sliding Windows White"] * qty_win_white})

        if sqm_ceiling > 0:
            line_items.append({"desc": f"Interior Ceiling Lining - {en_ceiling} ({sqm_ceiling:g} sqm)", "qty": sqm_ceiling, "unit": LINING_FLOORING_CATALOG["Interior Ceiling Lining (sqm)"], "total": LINING_FLOORING_CATALOG["Interior Ceiling Lining (sqm)"] * sqm_ceiling})
        if sqm_int_wall > 0:
            line_items.append({"desc": f"Interior Wall Lining (Wainscoting) - {en_int_wall} ({sqm_int_wall:g} sqm)", "qty": sqm_int_wall, "unit": LINING_FLOORING_CATALOG["Interior Wall Lining - Wainscoting (sqm)"], "total": LINING_FLOORING_CATALOG["Interior Wall Lining - Wainscoting (sqm)"] * sqm_int_wall})
        exterior_price = LINING_FLOORING_CATALOG["Exterior Wall Lining - Black & White Marble Promo (sqm)" if "Marble" in en_ext_wall else "Exterior Wall Lining - Wainscoting (sqm)"]
        if sqm_ext_wall > 0:
            line_items.append({"desc": f"Exterior Wall Lining (Wainscoting) - {en_ext_wall} ({sqm_ext_wall:g} sqm)", "qty": sqm_ext_wall, "unit": exterior_price, "total": exterior_price * sqm_ext_wall})
        if sqm_spc > 0:
            line_items.append({"desc": f"SPC Flooring - {en_spc} ({sqm_spc:g} sqm)", "qty": sqm_spc, "unit": LINING_FLOORING_CATALOG["SPC Flooring - Stone Plastic Composite (sqm)"], "total": LINING_FLOORING_CATALOG["SPC Flooring - Stone Plastic Composite (sqm)"] * sqm_spc})
        if roof_price > 0:
            line_items.append({"desc": roof_clean_name, "qty": 1, "unit": roof_price, "total": roof_price})
        if inst_4x3_on and qty_inst_4x3 > 0:
            line_items.append({"desc": "Professional Installation Fee (4m x 3m)", "qty": qty_inst_4x3, "unit": INSTALL_PRICES["4m x 3m"], "total": INSTALL_PRICES["4m x 3m"] * qty_inst_4x3})
        if inst_6x3_on and qty_inst_6x3 > 0:
            line_items.append({"desc": "Professional Installation Fee (6m x 3m)", "qty": qty_inst_6x3, "unit": INSTALL_PRICES["6m x 3m"], "total": INSTALL_PRICES["6m x 3m"] * qty_inst_6x3})
        if inst_6x4_on and qty_inst_6x4 > 0:
            line_items.append({"desc": "Professional Installation Fee (6m x 4m)", "qty": qty_inst_6x4, "unit": INSTALL_PRICES["6m x 4m"], "total": INSTALL_PRICES["6m x 4m"] * qty_inst_6x4})
        if add_bath:
            line_items.append({"desc": "Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points)", "qty": 1, "unit": KIT_CATALOG["Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points)"], "total": KIT_CATALOG["Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points)"]})
        if add_elec:
            line_items.append({"desc": "Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector)", "qty": 1, "unit": KIT_CATALOG["Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector)"], "total": KIT_CATALOG["Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector)"]})
            if extra_lights_qty > 0:
                line_items.append({"desc": "Electrical Upgrade - Extra Light", "qty": extra_lights_qty, "unit": 150, "total": 150 * extra_lights_qty})
            if extra_sockets_qty > 0:
                line_items.append({"desc": "Electrical Upgrade - Extra Power Point", "qty": extra_sockets_qty, "unit": 120, "total": 120 * extra_sockets_qty})

        for color, qty in [("Black", qty_gutter_b), ("White", qty_gutter_w)]:
            if qty > 0:
                name = f"Rainwater Gutter System - {color}"
                price = KIT_CATALOG[name]
                line_items.append({"desc": name, "qty": qty, "unit": price, "total": price * qty})
        for ad_item in st.session_state.custom_addons:
            a_name = str(ad_item.get("name", "")).strip()
            a_price = float(ad_item.get("price", 0.0))
            a_qty = int(ad_item.get("qty", 1))
            if a_name and a_price > 0:
                line_items.append({"desc": a_name, "qty": a_qty, "unit": a_price, "total": a_price * a_qty})

        if delivery_fee > 0:
            line_items.append({"desc": "Freight / Hiab Delivery Fee", "qty": 1, "unit": delivery_fee, "total": delivery_fee})

        subtotal = sum(item["total"] for item in line_items)
        discount_amt = subtotal * (discount_pct / 100.0)
        if discount_pct > 0:
            line_items.append({"desc": f"Package Discount ({discount_pct}%)", "qty": 1, "unit": -discount_amt, "total": -discount_amt})

        net_total = subtotal - discount_amt
        gst_amt = net_total * 0.15
        grand_total = net_total + gst_amt
        deposit_amt = grand_total * (deposit_pct / 100.0)

        m_col1, m_col2 = st.columns(2)
        with m_col1:
            st.metric(tr("税前合计 Subtotal (Excl. GST)", 'Subtotal (Excl. GST)'), f"${net_total:,.2f} NZD", f"GST (15%): ${gst_amt:,.2f} NZD")
        with m_col2:
            st.metric(tr("含税总价 Grand Total (Incl. GST)", 'Grand total (Incl. GST)'), f"${grand_total:,.2f} NZD", f"{deposit_pct}% 应付金额: ${deposit_amt:,.2f} NZD")

        if is_admin and total_cabin_cost_usd > 0:
            est_cost_nzd = (total_cabin_cost_usd * usd_to_nzd) + ((subtotal - total_cabin_rev_nzd) * 0.55)
            est_profit_nzd = net_total - est_cost_nzd
            margin_pct = (est_profit_nzd / net_total) * 100 if net_total > 0 else 0
            st.success(f"🔒 **老板内部利润预估**：不含税实收 `${net_total:,.2f}` | 预估成本 `${est_cost_nzd:,.2f}` | **预计毛利 `${est_profit_nzd:,.2f} NZD` ({margin_pct:.1f}%)**")

        st.markdown(tr("**📋 当前单据明细预览 (不含税 NZD)：**", '**Current document items (NZD excl. GST)**'))
        preview_df = pd.DataFrame([{"项目 Description": i["desc"], "数量 Qty": i["qty"], "金额 Amount": f"${i['total']:,.2f}"} for i in line_items])
        st.dataframe(preview_df, use_container_width=True, hide_index=True)

        def get_logo_path():
            if LOGO_PATH.is_file():
                return str(LOGO_PATH)
            if uploaded_logo is not None:
                ext = uploaded_logo.name.split(".")[-1]
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
                tmp.write(uploaded_logo.getvalue())
                tmp.close()
                return tmp.name
            for local_name in ["LOGO.jpg", "LOGO.png", "logo.jpg", "logo.png", "Logo.jpg", "Logo.png"]:
                if os.path.exists(local_name):
                    return local_name
            return None

        class CorporatePDF(FPDF):
            def footer(self):
                self.set_y(-14)
                self.set_draw_color(218, 224, 232)
                self.set_line_width(0.3)
                self.line(14, self.get_y(), 196, self.get_y())
                self.set_font("Helvetica", "", 7.5)
                self.set_text_color(100, 110, 125)
                self.cell(0, 6, f"Thank you for choosing {comp_name}  |  69 Foundry Road, Silverdale, Auckland  |  www.magixity.co.nz", align="C")

        def create_corporate_pdf():
            pdf = CorporatePDF()
            pdf.set_auto_page_break(auto=True, margin=18)
            pdf.add_page()

            NAVY = (27, 54, 93)
            SLATE = (90, 100, 115)
            LIGHT_BG = (245, 247, 250)
            BORDER_GRAY = (218, 224, 232)

            pdf.set_fill_color(*NAVY)
            pdf.rect(0, 0, 210, 4.5, style="F")

            logo_file = get_logo_path()
            header_y = 11
            if logo_file and os.path.exists(logo_file):
                try:
                    pdf.image(logo_file, x=14, y=header_y, w=35)
                except Exception:
                    pass
            else:
                pdf.set_xy(14, header_y + 4)
                pdf.set_font("Helvetica", "B", 20)
                pdf.set_text_color(*NAVY)
                pdf.cell(80, 10, "MAGIXITY", ln=False)

            pdf.set_xy(90, header_y + 2)
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(*NAVY)
            pdf.cell(106, 6, comp_name, ln=True, align="R")

            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(*SLATE)
            pdf.cell(182, 4.5, comp_addr, ln=True, align="R")
            pdf.cell(182, 4.5, f"Tel: {comp_phone}  |  Email: {comp_email}", ln=True, align="R")
            pdf.cell(182, 4.5, "Web: www.magixity.co.nz", ln=True, align="R")

            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*NAVY)
            pdf.cell(182, 6, f"GST Registration No: {comp_gst}", ln=True, align="R")

            pdf.set_draw_color(*BORDER_GRAY)
            pdf.set_line_width(0.4)
            pdf.line(14, 50, 196, 50)

            pdf.set_xy(14, 54)
            pdf.set_font("Helvetica", "B", 17)
            pdf.set_text_color(*NAVY)
            pdf.cell(182, 8, doc_type, ln=True, align="L")

            card_y = 65
            pdf.set_fill_color(*LIGHT_BG)
            pdf.rect(14, card_y, 105, 27, style="F")
            pdf.set_xy(18, card_y + 3)
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*SLATE)
            pdf.cell(95, 4, "PREPARED FOR / BILL TO", ln=True)

            pdf.set_x(18)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(20, 20, 20)
            pdf.cell(95, 5.5, cust_name, ln=True)

            pdf.set_x(18)
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(60, 60, 60)
            if cust_email.strip():
                pdf.cell(95, 4.5, f"Contact: {cust_email.strip()}", ln=True)
                pdf.set_x(18)
            pdf.multi_cell(97, 4.2, f"Delivery / Site: {cust_addr}")

            pdf.set_fill_color(*LIGHT_BG)
            pdf.rect(123, card_y, 73, 27, style="F")
            pdf.set_xy(127, card_y + 3)
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*SLATE)
            pdf.cell(65, 4, "DOCUMENT DETAILS", ln=True)

            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(40, 40, 40)
            pdf.cell(28, 5.5, "Reference No:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, doc_number, ln=True, align="R")

            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(28, 5.5, "Issue Date:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, nz_now.strftime("%d %b %Y"), ln=True, align="R")

            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(28, 5.5, "Currency:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, "NZD (New Zealand Dollar)", ln=True, align="R")

            pdf.set_xy(14, 98)
            pdf.set_fill_color(*NAVY)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(104, 8.5, "  ITEM & SPECIFICATION", border=0, fill=True)
            pdf.cell(18, 8.5, "QTY", border=0, align="C", fill=True)
            pdf.cell(28, 8.5, "UNIT PRICE", border=0, align="R", fill=True)
            pdf.cell(32, 8.5, "TOTAL (EXCL.)", border=0, ln=True, align="R", fill=True)

            pdf.set_font("Helvetica", "", 9)
            for idx, item in enumerate(line_items):
                row_start_y = pdf.get_y()
                safe_desc = f"{idx + 1}. {item['desc']}".encode("latin-1", "replace").decode("latin-1")

                pdf.set_xy(16, row_start_y + 2)
                lines = pdf.multi_cell(100, 4.8, safe_desc, split_only=True)
                row_height = max(8.5, len(lines) * 4.8 + 4)

                if idx % 2 == 1:
                    pdf.set_fill_color(*LIGHT_BG)
                else:
                    pdf.set_fill_color(255, 255, 255)
                pdf.rect(14, row_start_y, 182, row_height, style="F")

                pdf.set_xy(16, row_start_y + 2)
                pdf.set_text_color(30, 30, 30)
                pdf.multi_cell(100, 4.8, safe_desc)

                pdf.set_xy(118, row_start_y + 2)
                pdf.cell(18, 5, f"{item['qty']:g}", align="C")
                pdf.cell(28, 5, f"${item['unit']:,.2f}", align="R")
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(32, 5, f"${item['total']:,.2f}  ", align="R")
                pdf.set_font("Helvetica", "", 9)

                next_y = row_start_y + row_height
                pdf.set_draw_color(*BORDER_GRAY)
                pdf.set_line_width(0.2)
                pdf.line(14, next_y, 196, next_y)
                pdf.set_y(next_y)

            pdf.ln(4)
            sum_x = 118
            pdf.set_x(sum_x)
            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(*SLATE)
            pdf.cell(44, 6.5, "Subtotal (Excl. GST):", align="R")
            pdf.set_text_color(20, 20, 20)
            pdf.cell(34, 6.5, f"${net_total:,.2f}  ", ln=True, align="R")

            pdf.set_x(sum_x)
            pdf.set_text_color(*SLATE)
            pdf.cell(44, 6.5, "GST (15%):", align="R")
            pdf.set_text_color(20, 20, 20)
            pdf.cell(34, 6.5, f"${gst_amt:,.2f}  ", ln=True, align="R")

            pdf.ln(1)
            pdf.set_x(sum_x)
            pdf.set_fill_color(*NAVY)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.cell(44, 9.5, "TOTAL (INCL. GST):", align="R", fill=True)
            pdf.cell(34, 9.5, f"${grand_total:,.2f}  ", ln=True, align="R", fill=True)

            pdf.ln(7)
            bank_y = pdf.get_y()
            pdf.set_fill_color(*LIGHT_BG)
            pdf.rect(14, bank_y, 182, 21, style="F")
            pdf.set_fill_color(*NAVY)
            pdf.rect(14, bank_y, 2.5, 21, style="F")

            pdf.set_xy(20, bank_y + 2)
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(*NAVY)
            pdf.cell(170, 4.5, "REMITTANCE & BANK TRANSFER DETAILS", ln=True)

            pdf.set_x(20)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(40, 40, 40)
            pdf.cell(170, 4.8, f"Bank: {bank_name}   |   Account Name: {bank_acc_name}", ln=True)

            pdf.set_x(20)
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(20, 20, 20)
            pdf.cell(170, 5, f"Account Number: {bank_acc_num}     |     Payment Reference: {doc_number} ({cust_name})", ln=True)

            pdf.ln(4)
            pdf.set_x(14)
            pdf.set_font("Helvetica", "I", 8.5)
            pdf.set_text_color(*SLATE)
            if deposit_pct == 100:
                terms_text = f"Terms & Conditions: 100% full payment (${deposit_amt:,.2f} NZD incl. GST) is required to lock in the order and schedule freight dispatch."
            else:
                terms_text = f"Terms & Conditions: A 50% deposit (${deposit_amt:,.2f} NZD incl. GST) is required to lock in the order. Remaining 50% balance payable immediately upon installation completion."
            pdf.multi_cell(182, 4.2, terms_text)

            return bytes(pdf.output())

        today_str = nz_now.strftime("%Y-%m-%d")
        xero_rows = []
        for item in line_items:
            xero_rows.append({
                "ContactName": cust_name,
                "InvoiceNumber": doc_number,
                "InvoiceDate": today_str,
                "DueDate": today_str,
                "Description": item["desc"],
                "Quantity": item["qty"],
                "UnitAmount": round(item["unit"], 2),
                "AccountCode": "200",
                "TaxType": "15% GST on Income"
            })
        xero_df = pd.DataFrame(xero_rows)
        clean_cust_upper = (cust_name.strip() or "CUSTOMER").upper()
        prefix_code = "QU" if "QUOTATION" in doc_type else "INV"
        quote_fingerprint = hashlib.sha256(json.dumps([date_code, st.session_state.username, doc_number, doc_type, cust_name, cust_email, cust_addr, line_items, deposit_pct], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if st.session_state.get("quote_fingerprint") != quote_fingerprint:
            st.session_state.quote_fingerprint = quote_fingerprint
            st.session_state.quote_archive_suffix = f"{nz_now:%H%M%S}-{uuid.uuid4().hex[:10]}"
        archive_filename = f"{prefix_code}{date_code}-{clean_cust_upper}-{size_prefix}-{st.session_state.quote_archive_suffix}"
        safe_file_slug = re.sub(r'[\\/*?:"<>|]', "", archive_filename)

        QUOTE_WIDGET_KEYS = ['cw_frame_color', 'cw_qty_input', 'q_inst_4x3', 'q_inst_6x3', 'q_inst_6x4', 'quote_qty_double_door_b', 'quote_qty_double_door_w', 'quote_qty_single_door_b', 'quote_qty_single_door_w', 'quote_qty_sliding_door_b', 'quote_qty_sliding_door_w', 'quote_qty_steel_door_b', 'quote_qty_steel_door_w', 'quote_qty_win_black', 'quote_qty_win_white', 'v2_widget_557', 'v2_widget_566', 'v2_widget_567', 'v2_widget_568', 'v2_widget_632', 'v2_widget_664', 'v2_widget_666', 'v2_widget_670', 'v2_widget_672', 'v2_widget_676', 'v2_widget_678', 'v2_widget_682', 'v2_widget_684', 'v2_widget_693', 'v2_widget_699', 'v2_widget_702', 'v2_widget_705', 'v2_widget_708', 'v2_widget_709', 'v2_widget_716', 'v2_widget_718', 'v2_widget_721', 'v2_widget_723', 'v2_widget_771', 'v2_widget_776']
        def quote_snapshot():
            return {"widgets": {k: copy.deepcopy(st.session_state[k]) for k in QUOTE_WIDGET_KEYS if k in st.session_state},
                    "cabins": copy.deepcopy(st.session_state.quote_cabins),
                    "addons": copy.deepcopy(st.session_state.custom_addons)}

        def unpack_archive(row):
            items = row.get("line_items_json") or []
            if isinstance(items, str):
                items = json.loads(items)
            if not isinstance(items, list):
                raise ValueError("Invalid archive")
            meta = items[0].get("_magixity_v21", {}) if items else {}
            return items, meta

        def save_quote_to_cloud():
            if not cloud_connected or not line_items or not cust_name.strip():
                st.error(tr("请填写客户名称并确认数据库连接及报价明细。", "Enter a customer and ensure database and items are available."))
                return
            try:
                pdf_bytes = create_corporate_pdf()
                csv_bytes = xero_df.to_csv(index=False).encode("utf-8")
                items = copy.deepcopy(line_items)
                items[0]["_magixity_v21"] = {"owner": st.session_state.username, "snapshot": quote_snapshot(),
                    "parent": st.session_state.get("quote_parent"), "pdf": base64.b64encode(pdf_bytes).decode("ascii"),
                    "csv": base64.b64encode(csv_bytes).decode("ascii"), "issued_at": datetime.now(ZoneInfo("Pacific/Auckland")).isoformat()}
                record = {"archive_title": archive_filename, "doc_number": doc_number.strip(), "doc_type": doc_type,
                    "customer_name": cust_name.strip(), "customer_contact": cust_email.strip(), "delivery_address": cust_addr.strip(),
                    "primary_size": size_prefix, "subtotal_nzd": round(float(net_total),2), "grand_total_nzd": round(float(grand_total),2),
                    "deposit_pct": int(deposit_pct), "line_items_json": json.dumps(items, ensure_ascii=False)}
                existing = supabase.table("saved_quotes").select("*").eq("archive_title", archive_filename).execute().data
                if not existing:
                    supabase.table("saved_quotes").insert(record).execute()
                else:
                    _, meta = unpack_archive(existing[0])
                    if meta.get("owner") != st.session_state.username:
                        raise ValueError("Archive collision")
                    pdf_bytes = base64.b64decode(meta["pdf"])
                    csv_bytes = base64.b64decode(meta["csv"])
                st.session_state["issued_quote"] = {"fingerprint": quote_fingerprint, "pdf": pdf_bytes, "csv": csv_bytes, "name": safe_file_slug}
                st.success(tr("正式报价已归档。", "Quotation archived."))
            except Exception:
                st.error(tr("归档失败，未开放下载。请检查数据库后重试。", "Archive failed. Check database and retry."))

        if st.button(tr("生成正式报价并自动归档", "Issue and archive quotation"), type="primary", key="issue_quote_v21"):
            save_quote_to_cloud()
        issued = st.session_state.get("issued_quote", {})
        if issued.get("fingerprint") == quote_fingerprint:
            col_b1, col_b2 = st.columns(2)
            col_b1.download_button(tr("下载正式 PDF", "Download PDF"), issued["pdf"], file_name=issued["name"]+".pdf", mime="application/pdf")
            col_b2.download_button(tr("导出 Xero CSV", "Export Xero CSV"), issued["csv"], file_name="Xero_"+issued["name"]+".csv", mime="text/csv")

        def build_archived_pdf(q_rec, items_list):
            pdf = CorporatePDF()
            pdf.set_auto_page_break(auto=True, margin=18)
            pdf.add_page()
            NAVY, SLATE, LIGHT_BG, BORDER_GRAY = (27, 54, 93), (90, 100, 115), (245, 247, 250), (218, 224, 232)
            pdf.set_fill_color(*NAVY)
            pdf.rect(0, 0, 210, 4.5, style="F")
            logo_file = get_logo_path()
            if logo_file and os.path.exists(logo_file):
                try:
                    pdf.image(logo_file, x=14, y=11, w=35)
                except Exception:
                    pass
            pdf.set_xy(90, 13)
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(*NAVY)
            pdf.cell(106, 6, comp_name, ln=True, align="R")
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(*SLATE)
            pdf.cell(182, 4.5, comp_addr, ln=True, align="R")
            pdf.cell(182, 4.5, f"Tel: {comp_phone}  |  Email: {comp_email}", ln=True, align="R")
            pdf.cell(182, 4.5, "Web: www.magixity.co.nz", ln=True, align="R")
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_text_color(*NAVY)
            pdf.cell(182, 6, f"GST Registration No: {comp_gst}", ln=True, align="R")
            pdf.set_draw_color(*BORDER_GRAY)
            pdf.line(14, 50, 196, 50)
            pdf.set_xy(14, 54)
            pdf.set_font("Helvetica", "B", 17)
            pdf.cell(182, 8, str(q_rec.get("doc_type") or "FORMAL QUOTATION"), ln=True)

            pdf.set_fill_color(*LIGHT_BG)
            pdf.rect(14, 65, 105, 27, style="F")
            pdf.set_xy(18, 68)
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*SLATE)
            pdf.cell(95, 4, "PREPARED FOR / BILL TO", ln=True)
            pdf.set_x(18)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.set_text_color(20, 20, 20)
            pdf.cell(95, 5.5, str(q_rec.get("customer_name") or ""), ln=True)
            pdf.set_x(18)
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(60, 60, 60)
            if q_rec.get("customer_contact"):
                pdf.cell(95, 4.5, f"Contact: {q_rec['customer_contact']}", ln=True)
                pdf.set_x(18)
            pdf.multi_cell(97, 4.2, f"Delivery / Site: {q_rec.get('delivery_address') or ''}")

            pdf.set_fill_color(*LIGHT_BG)
            pdf.rect(123, 65, 73, 27, style="F")
            pdf.set_xy(127, 68)
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(*SLATE)
            pdf.cell(65, 4, "DOCUMENT DETAILS", ln=True)
            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(40, 40, 40)
            pdf.cell(28, 5.5, "Reference No:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, str(q_rec.get("doc_number") or ""), ln=True, align="R")
            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(28, 5.5, "Archive Date:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, str(q_rec.get("created_at") or "")[:10], ln=True, align="R")
            pdf.set_x(127)
            pdf.set_font("Helvetica", "", 9)
            pdf.cell(28, 5.5, "Currency:", ln=False)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(37, 5.5, "NZD (New Zealand Dollar)", ln=True, align="R")

            pdf.set_xy(14, 98)
            pdf.set_fill_color(*NAVY)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(104, 8.5, "  ITEM & SPECIFICATION", fill=True)
            pdf.cell(18, 8.5, "QTY", align="C", fill=True)
            pdf.cell(28, 8.5, "UNIT PRICE", align="R", fill=True)
            pdf.cell(32, 8.5, "TOTAL (EXCL.)", ln=True, align="R", fill=True)

            pdf.set_font("Helvetica", "", 9)
            for i_idx, it in enumerate(items_list):
                ry = pdf.get_y()
                s_desc = f"{i_idx + 1}. {it['desc']}".encode("latin-1", "replace").decode("latin-1")
                pdf.set_xy(16, ry + 2)
                lns = pdf.multi_cell(100, 4.8, s_desc, split_only=True)
                rh = max(8.5, len(lns) * 4.8 + 4)
                pdf.set_fill_color(*(LIGHT_BG if i_idx % 2 == 1 else (255, 255, 255)))
                pdf.rect(14, ry, 182, rh, style="F")
                pdf.set_xy(16, ry + 2)
                pdf.set_text_color(30, 30, 30)
                pdf.multi_cell(100, 4.8, s_desc)
                pdf.set_xy(118, ry + 2)
                pdf.cell(18, 5, f"{it['qty']:g}", align="C")
                pdf.cell(28, 5, f"${it['unit']:,.2f}", align="R")
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(32, 5, f"${it['total']:,.2f}  ", align="R")
                pdf.set_font("Helvetica", "", 9)
                pdf.set_draw_color(*BORDER_GRAY)
                pdf.line(14, ry + rh, 196, ry + rh)
                pdf.set_y(ry + rh)

            h_sub = float(q_rec.get("subtotal_nzd") or 0)
            h_grand = float(q_rec.get("grand_total_nzd") or 0)
            h_gst = round(h_grand - h_sub, 2)
            pdf.ln(4)
            pdf.set_x(118)
            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(*SLATE)
            pdf.cell(44, 6.5, "Subtotal (Excl. GST):", align="R")
            pdf.set_text_color(20, 20, 20)
            pdf.cell(34, 6.5, f"${h_sub:,.2f}  ", ln=True, align="R")
            pdf.set_x(118)
            pdf.set_text_color(*SLATE)
            pdf.cell(44, 6.5, "GST (15%):", align="R")
            pdf.set_text_color(20, 20, 20)
            pdf.cell(34, 6.5, f"${h_gst:,.2f}  ", ln=True, align="R")
            pdf.ln(1)
            pdf.set_x(118)
            pdf.set_fill_color(*NAVY)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 10.5)
            pdf.cell(44, 9.5, "TOTAL (INCL. GST):", align="R", fill=True)
            pdf.cell(34, 9.5, f"${h_grand:,.2f}  ", ln=True, align="R", fill=True)
            return bytes(pdf.output())

        def restore_quote(row, meta):
            snap = meta.get("snapshot")
            if not snap:
                return
            for k in list(st.session_state):
                if k.startswith(("cabin_model_", "cabin_color_", "cabin_qty_", "addon_name_", "addon_price_", "addon_qty_")) or k in QUOTE_WIDGET_KEYS:
                    del st.session_state[k]
            for k, v in snap["widgets"].items():
                if k in QUOTE_WIDGET_KEYS:
                    st.session_state[k] = v
            st.session_state.quote_cabins = copy.deepcopy(snap["cabins"])
            st.session_state.custom_addons = copy.deepcopy(snap["addons"])
            if not is_admin:
                st.session_state["v2_widget_776"] = min(5, int(st.session_state.get("v2_widget_776",0)))
            st.session_state["last_doc_type"] = row.get("doc_type")
            prefix = "QU" if "QUOTATION" in str(row.get("doc_type")) else "INV"
            st.session_state["doc_number_val"] = f"{prefix}-{datetime.now(ZoneInfo('Pacific/Auckland')):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
            st.session_state["quote_parent"] = row.get("archive_title")
            st.session_state.pop("issued_quote", None)
            st.session_state.pop("quote_fingerprint", None)

        def history_panel(key):
            if not cloud_connected:
                st.warning(tr("数据库未连接。", "Database unavailable.")); return
            try:
                rows = []
                offset = 0
                while True:
                    batch = supabase.table("saved_quotes").select("*").order("created_at", desc=True).order("id", desc=True).range(offset, offset+49).execute().data or []
                    for row in batch:
                        try:
                            items, meta = unpack_archive(row)
                        except Exception:
                            continue
                        if is_admin or meta.get("owner") == st.session_state.username:
                            rows.append((row, items, meta))
                    if len(batch) < 50: break
                    offset += len(batch)
            except Exception:
                st.error(tr("历史报价读取失败。", "Could not load quote history.")); return
            search = st.text_input(tr("搜索客户、规格、编号", "Search customer, size or reference"), key=key+"_search").strip().lower()
            order = st.radio(tr("排序", "Sort"), ["new", "old"], format_func=lambda x: tr("最新优先", "Newest first") if x=="new" else tr("最早优先", "Oldest first"), horizontal=True, key=key+"_sort")
            rows = [x for x in rows if search in " ".join(str(x[0].get(k,"")) for k in ("customer_name","primary_size","archive_title","doc_number")).lower()]
            if order == "old": rows.reverse()
            if not rows:
                st.info(tr("暂无符合条件的历史报价。", "No matching quotations.")); return
            def label(x):
                r=x[0]
                try: dt=pd.Timestamp(r["created_at"]).tz_convert("Pacific/Auckland").strftime("%Y-%m-%d %H:%M:%S")
                except Exception: dt=str(r.get("created_at",""))
                return f"{dt} | {r.get('customer_name','')} | {r.get('primary_size','')} | ${float(r.get('grand_total_nzd') or 0):,.2f} | {r.get('doc_number','')}"
            idx=st.selectbox(tr("选择历史报价", "Select quotation"), range(len(rows)), format_func=lambda i: label(rows[i]), key=key+"_select")
            r, items, meta = rows[idx]
            st.caption(f"{r.get('archive_title','')} | {meta.get('owner','—')}")
            st.dataframe(pd.DataFrame([{k:i.get(k) for k in ("desc","qty","unit","total")} for i in items]), hide_index=True, use_container_width=True)
            st.metric(tr("历史含税总价", "Archived total incl. GST"), f"${float(r.get('grand_total_nzd') or 0):,.2f}")
            st.caption(tr("原始付款比例", "Original upfront payment")+f": {r.get('deposit_pct',100)}%")
            try:
                pdf_data=base64.b64decode(meta["pdf"]) if meta.get("pdf") else build_archived_pdf(r,items)
                st.download_button(tr("沿用历史价格 · 下载 PDF", "Original prices · Download PDF"), pdf_data, file_name=str(r.get("archive_title","quote"))+".pdf", mime="application/pdf", key=key+"_pdf")
            except Exception:
                st.warning(tr("此旧档案无法生成 PDF。", "PDF unavailable for this legacy record."))
            if meta.get("csv"):
                st.download_button(tr("下载原始 Xero CSV", "Download original Xero CSV"), base64.b64decode(meta["csv"]), file_name="Xero_"+str(r.get("archive_title","quote"))+".csv", mime="text/csv", key=key+"_csv")
            else:
                legacy_csv = pd.DataFrame([{"ContactName": r.get("customer_name", ""), "InvoiceNumber": r.get("doc_number", ""), "InvoiceDate": str(r.get("created_at", ""))[:10], "DueDate": str(r.get("created_at", ""))[:10], "Description": i["desc"], "Quantity": i["qty"], "UnitAmount": round(i["unit"], 2), "AccountCode": "200", "TaxType": "15% GST on Income"} for i in items]).to_csv(index=False).encode("utf-8")
                st.download_button(tr("导出历史 Xero CSV", "Export archived Xero CSV"), legacy_csv, file_name="Xero_"+str(r.get("archive_title","quote"))+".csv", mime="text/csv", key=key+"_legacy_csv")
            if meta.get("snapshot"):
                st.button(tr("调用配置 · 按最新价格重新报价", "Restore configuration · Reprice"), key=key+"_restore", on_click=restore_quote, args=(r,meta))
            else:
                st.caption(tr("旧档案没有完整配置快照，仅可查看历史价格。", "Legacy archive: original prices only; no configuration snapshot."))

        st.divider()
        history_switch = getattr(st, "toggle", st.checkbox)
        if history_switch(tr("历史报价档案", "Quotation history"), value=False, key="quote_history_toggle"):
            history_panel("quick_history")

    with st.expander(tr("完整历史报价档案库", "Full quotation archive"), expanded=False):
        if st.checkbox(tr("读取档案库", "Load archive"), key="full_history_load"):
            history_panel("full_history")

# --- 第 3 段结束 ---
# --- 第 4 段开始 ---
# --- 新增模块：Xero 发票与收款实时看板（免费 Standard OAuth 2.0，仅管理员可见） ---
if is_admin:
    if nav_index == 1:
        st.subheader(tr("💰 Xero 销售发票与收款状态实时看板", 'Xero invoices and payment dashboard'))

        if not xero_configured:
            st.info(
                tr("尚未配置 Xero OAuth 2.0 密钥：请在 Streamlit Cloud 后台 Settings -> Secrets 中添加 "
                "XERO_CLIENT_ID、XERO_CLIENT_SECRET 和 XERO_REDIRECT_URI 后保存。", 'Configure XERO_CLIENT_ID, XERO_CLIENT_SECRET and XERO_REDIRECT_URI in Secrets.')
            )
        elif xero_err_msg == "NEED_AUTH":
            st.warning(tr("🔐 密钥已就绪！请点击下方按钮登录 Xero 完成一次授权（授权后系统将自动永久续期）：", 'Connect your Xero organisation to authorise access.'))
            st.link_button(tr("🔗 点击连接并授权 Xero 账套", 'Connect Xero'), get_xero_auth_url(), type="primary")
        elif xero_err_msg:
            st.error(f"❌ {xero_err_msg}")
            st.link_button(tr("🔄 重新授权 Xero 账套", 'Reconnect Xero'), get_xero_auth_url())
        elif xero_raw_list is not None:
            col_xr1, col_xr2 = st.columns([1, 4])
            with col_xr1:
                if st.button(tr("🔄 立即刷新 Xero 最新数据", 'Refresh Xero data'), type="primary"):
                    fetch_xero_invoices_oauth.clear()
                    st.rerun()
            with col_xr2:
                st.caption(tr("数据直接从 Xero 云端账套实时拉取，包含所有已开具发票的含税总额、已收款金额、未收尾款及每笔收款日期。", 'Invoice totals, payments and balances from Xero.'))

            if len(xero_raw_list) == 0:
                st.info(tr("当前 Xero 账套中暂无有效销售发票。", 'No sales invoices found.'))
            else:
                xero_table_rows = []
                today_nz = nz_now.date()
                for inv in xero_raw_list:
                    inv_no = str(inv.get("InvoiceNumber", ""))
                    contact_name = inv.get("Contact", {}).get("Name", "")
                    ref_str = str(inv.get("Reference", ""))
                    status_raw = inv.get("Status", "")
                    inv_date = parse_xero_date(inv.get("DateString") or inv.get("Date"))
                    due_date = parse_xero_date(inv.get("DueDateString") or inv.get("DueDate"))
                    total_amt = float(inv.get("Total", 0) or 0)
                    paid_amt = float(inv.get("AmountPaid", 0) or 0)
                    due_amt = float(inv.get("AmountDue", 0) or 0)

                    is_overdue = False
                    if status_raw == "PAID":
                        status_cn = "✅ 已全额付清"
                    elif status_raw == "AUTHORISED":
                        if due_date and due_date < today_nz.isoformat() and due_amt > 0:
                            status_cn = "🔴 逾期未付清"
                            is_overdue = True
                        elif paid_amt > 0:
                            status_cn = "🟡 部分已付"
                        else:
                            status_cn = "⏳ 待收款"
                    elif status_raw == "SUBMITTED":
                        status_cn = "📋 待审批"
                    else:
                        status_cn = "📝 草稿 (Draft)"

                    payments_list = inv.get("Payments", []) or []
                    pay_details = []
                    for p in payments_list:
                        p_date = parse_xero_date(p.get("Date"))
                        p_val = float(p.get("Amount", 0) or 0)
                        pay_details.append(f"{p_date}: ${p_val:,.2f}")
                    pay_history_str = " | ".join(pay_details) if pay_details else "暂无付款记录"

                    xero_table_rows.append({
                        "发票号 Invoice #": inv_no,
                        "客户名称 Contact": contact_name,
                        "参考备注 Ref": ref_str,
                        "开票日期": inv_date,
                        "到期日 Due": due_date,
                        "收款状态": status_cn,
                        "含税总额 Total": total_amt,
                        "已收款 Paid": paid_amt,
                        "待收尾款 Due": due_amt,
                        "收款流水明细": pay_history_str,
                        "_raw_status": status_raw,
                        "_overdue": is_overdue,
                    })

                df_xero_live = pd.DataFrame(xero_table_rows).sort_values(by="开票日期", ascending=False)

                m1, m2, m3, m4 = st.columns(4)
                total_invoiced = df_xero_live[df_xero_live["_raw_status"].isin(["AUTHORISED", "PAID"])]["含税总额 Total"].sum()
                total_collected = df_xero_live["已收款 Paid"].sum()
                total_receivable = df_xero_live[df_xero_live["_raw_status"] == "AUTHORISED"]["待收尾款 Due"].sum()
                overdue_count = int(df_xero_live["_overdue"].sum())

                m1.metric("已审批发票总额 (incl. GST)", f"${total_invoiced:,.2f} NZD")
                m2.metric("累计已收款 (Paid)", f"${total_collected:,.2f} NZD")
                m3.metric("当前应收尾款 (Amount Due)", f"${total_receivable:,.2f} NZD")
                m4.metric("逾期未付清发票", f"{overdue_count} 张")

                xf1, xf2 = st.columns([1, 2])
                with xf1:
                    x_filter = st.selectbox(tr("筛选发票状态", 'Filter invoice status'), ["全部", "待收款 / 部分已付 (AUTHORISED)", "已全额付清 (PAID)", "草稿 (DRAFT)"], key="v2_widget_1506")
                with xf2:
                    x_search = st.text_input(tr("🔍 搜索客户名称 / 发票号 / 备注", 'Search customer / invoice / reference'), "", key="v2_widget_1508")

                filtered_xero = df_xero_live.copy()
                if x_filter == "待收款 / 部分已付 (AUTHORISED)":
                    filtered_xero = filtered_xero[filtered_xero["_raw_status"] == "AUTHORISED"]
                elif x_filter == "已全额付清 (PAID)":
                    filtered_xero = filtered_xero[filtered_xero["_raw_status"] == "PAID"]
                elif x_filter == "草稿 (DRAFT)":
                    filtered_xero = filtered_xero[filtered_xero["_raw_status"] == "DRAFT"]

                if x_search.strip():
                    kw = x_search.strip().lower()
                    filtered_xero = filtered_xero[
                        filtered_xero["客户名称 Contact"].str.lower().str.contains(kw) |
                        filtered_xero["发票号 Invoice #"].str.lower().str.contains(kw) |
                        filtered_xero["参考备注 Ref"].str.lower().str.contains(kw)
                    ]

                show_x_cols = [
                    "发票号 Invoice #", "客户名称 Contact", "收款状态",
                    "含税总额 Total", "已收款 Paid", "待收尾款 Due",
                    "开票日期", "到期日 Due", "收款流水明细"
                ]
                st.dataframe(
                    filtered_xero[show_x_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "含税总额 Total": st.column_config.NumberColumn(format="$%.2f"),
                        "已收款 Paid": st.column_config.NumberColumn(format="$%.2f"),
                        "待收尾款 Due": st.column_config.NumberColumn(format="$%.2f"),
                    }
                )
                st.divider()
                st.subheader(tr("🔗 Xero 发票关联产品清单（勾选消耗产品 -> 锁定库存 或 Close 完结扣减）", 'Link Xero invoices to stock'))
                st.caption(tr("选择任意一张 Xero 发票后，下方会列出全部标准产品清单，勾选/填写该订单消耗的产品数量：选【付款锁定】可预留库存；点击【✅ Close 完结项目并扣减库存】即正式扣除现货。", 'Select products and quantities, then reserve stock or close the project.'))

                existing_links = []
                if cloud_connected:
                    try:
                        xl_res = supabase.table("xero_stock_links").select("*").order("updated_at", desc=True).execute()
                        existing_links = xl_res.data or []
                    except Exception as xl_err:
                        st.warning(tr("云端操作失败，请检查连接及配置。", "Cloud operation failed; check connection and configuration."))

                inv_options_map = {
                    f"{r['发票号 Invoice #']} | {r['客户名称 Contact']} | {r['收款状态']} (${r['含税总额 Total']:,.2f})": r
                    for _, r in df_xero_live.iterrows()
                    if r["发票号 Invoice #"]
                }

                if inv_options_map:
                    sel_inv_label = st.selectbox(tr("1️⃣ 选择要关联产品的 Xero 发票：", 'Select Xero invoice'), list(inv_options_map.keys()), key="xero_link_inv_sel")
                    sel_inv_row = inv_options_map[sel_inv_label]
                    sel_inv_no = sel_inv_row["发票号 Invoice #"]
                    sel_inv_cust = sel_inv_row["客户名称 Contact"]

                    prev_link = next((x for x in existing_links if x.get("invoice_number") == sel_inv_no), None)
                    prev_items_dict = {}
                    prev_note_val = ""
                    prev_status_badge = "⚪ 尚未关联产品"
                    if prev_link:
                        prev_status_badge = f"当前状态：**{prev_link.get('allocation_status', '')}**"
                        prev_note_val = str(prev_link.get("notes") or "")
                        try:
                            for it in json.loads(prev_link.get("items_json") or "[]"):
                                prev_items_dict[it["model"]] = int(it["qty"])
                        except Exception:
                            pass

                    st.info(f"当前选中发票：**{sel_inv_no} ({sel_inv_cust})**  |  {prev_status_badge}")
                    alloc_note = st.text_input(tr("项目/排期备注 (选填)", 'Project / schedule notes (optional)'), value=prev_note_val, placeholder="如: 12月26日安装 / 客户已付定金锁货", key=f"xero_note_{sel_inv_no}")

                    alloc_matrix_df = pd.DataFrame([
                        {
                            "勾选消耗": prev_items_dict.get(m_item, 0) > 0,
                            "产品 / 配件单项": m_item,
                            "消耗数量": prev_items_dict.get(m_item, 1) if prev_items_dict.get(m_item, 0) > 0 else 0,
                        }
                        for m_item in ALL_INVENTORY_SYNC_ITEMS
                    ])
                    edited_alloc_df = st.data_editor(
                        alloc_matrix_df,
                        use_container_width=True,
                        hide_index=True,
                        height=360,
                        key=f"xero_alloc_editor_{sel_inv_no}",
                        column_config={
                            "勾选消耗": st.column_config.CheckboxColumn("勾选", default=False),
                            "产品 / 配件单项": st.column_config.TextColumn(tr("2️⃣ 全部产品清单（勾选或直接填消耗数量）", 'Product list and quantities'), disabled=True, width="large"),
                            "消耗数量": st.column_config.NumberColumn(tr("消耗数量", 'Quantity consumed'), min_value=0, step=1, default=0),
                        }
                    )

                    def save_xero_allocation(target_status: str):
                        if not cloud_connected:
                            st.error(tr("云端数据库未连接", 'Database disconnected'))
                            return
                        chosen_items = []
                        for _, ar in edited_alloc_df.iterrows():
                            is_chk = bool(ar["勾选消耗"])
                            q_i = int(ar["消耗数量"] or 0)
                            if is_chk and q_i == 0:
                                q_i = 1
                            if q_i > 0:
                                chosen_items.append({"model": str(ar["产品 / 配件单项"]).strip(), "qty": q_i})

                        if not chosen_items:
                            st.warning(tr("⚠️ 请至少勾选一项产品或填写大于 0 的消耗数量。", 'Select at least one product with a positive quantity.'))
                            return

                        payload_xl = {
                            "invoice_number": sel_inv_no,
                            "customer_name": sel_inv_cust,
                            "allocation_status": target_status,
                            "items_json": json.dumps(chosen_items, ensure_ascii=False),
                            "notes": alloc_note.strip(),
                            "updated_at": nz_now.isoformat(),
                        }
                        if prev_link:
                            supabase.table("xero_stock_links").update(payload_xl).eq("id", prev_link["id"]).execute()
                        else:
                            supabase.table("xero_stock_links").insert(payload_xl).execute()

                        if target_status == "已完成安装项目 (已Close并扣减库存)":
                            exist_p = supabase.table("delivered_projects").select("id").eq("xero_invoice", sel_inv_no).execute()
                            if not exist_p.data:
                                deliv_d = nz_now.date()
                                try:
                                    w_end = deliv_d.replace(year=deliv_d.year + 3)
                                except ValueError:
                                    w_end = deliv_d.replace(year=deliv_d.year + 3, day=28)
                                main_cab = next((x for x in chosen_items if x["model"] in CABIN_STOCK_ITEMS), chosen_items[0])
                                other_ads = [x for x in chosen_items if x != main_cab]
                                ad_str = ("选配: " + ", ".join([f"{x['model']} (x{x['qty']})" for x in other_ads])) if other_ads else ""
                                full_n = f"{ad_str} | {alloc_note.strip()}".strip(" |")
                                supabase.table("delivered_projects").insert({
                                    "xero_invoice": sel_inv_no,
                                    "customer_name": sel_inv_cust,
                                    "phone": "",
                                    "email": "",
                                    "site_address": "",
                                    "service_type": "供货+安装 (Supply & Install)",
                                    "model": main_cab["model"],
                                    "quantity": int(main_cab["qty"]),
                                    "delivery_date": deliv_d.isoformat(),
                                    "warranty_end_date": w_end.isoformat(),
                                    "notes": full_n,
                                }).execute()

                        st.success(f"✅ 发票 [{sel_inv_no}] 已更新为【{target_status}】！")
                        st.rerun()

                    col_xb1, col_xb2, col_xb3 = st.columns([1.3, 1.5, 1.2])
                    with col_xb1:
                        if st.button(tr("🔒 付款锁定库存 (Reserved)", 'Reserve stock'), use_container_width=True, key="btn_xero_lock"):
                            save_xero_allocation("已付款锁定库存 (Paid & Reserved)")
                    with col_xb2:
                        if st.button(tr("✅ Close 完结项目并扣减库存", 'Close project and deduct stock'), type="primary", use_container_width=True, key="btn_xero_close"):
                            save_xero_allocation("已完成安装项目 (已Close并扣减库存)")

                if existing_links:
                    st.markdown(tr("**📋 已关联库存的 Xero 发票记录：**", '**Linked invoice stock records**'))
                    df_xl_show = pd.DataFrame([
                        {
                            "发票号": x.get("invoice_number", ""),
                            "客户名称": x.get("customer_name", ""),
                            "项目状态": x.get("allocation_status", ""),
                            "消耗产品明细": ", ".join([f"{it['model']} x{it['qty']}" for it in json.loads(x.get("items_json") or "[]")]),
                            "备注": x.get("notes", ""),
                        }
                        for x in existing_links
                    ])
                    st.dataframe(df_xl_show, use_container_width=True, hide_index=True)

inv_tab_idx = 2 if is_admin else 1
proj_tab_idx = 3 if is_admin else 2
crm_tab_idx = 4 if is_admin else 3

# --- 模块 2：全自动进销存联动看板（可用库存 = 累计到货 - Xero锁定 - 已安装完结 - 慈善捐赠/手动出库） ---
if nav_index == inv_tab_idx:
    st.subheader(tr("📦 Silverdale 实时库存总览（自动联动 Xero 锁定 / Close 完结 / 慈善捐赠出库）", 'Silverdale stock overview'))
    st.caption(tr("💡 【可用库存】= 累计到货总数 - Xero已付款锁定数 - 已完成安装交付数 - 慈善捐赠/手动出库数（全自动核算，不可手动篡改）。", 'Available stock = arrivals − reservations − completed deliveries − manual deductions.'))

    # 1. 读取云端历次到货记录
    arrivals_list = []
    if cloud_connected:
        try:
            arr_res = supabase.table("stock_arrivals").select("*").order("arrival_date", desc=True).execute()
            arrivals_list = arr_res.data or []
        except Exception as arr_err:
            st.warning(tr("云端操作失败，请检查连接及配置。", "Cloud operation failed; check connection and configuration."))

    arrived_sum_map = {m: 0 for m in ALL_INVENTORY_SYNC_ITEMS}
    arrival_history_map = {m: [] for m in ALL_INVENTORY_SYNC_ITEMS}
    for a_row in arrivals_list:
        m_key = str(a_row.get("model", "")).strip()
        q_val = int(a_row.get("quantity") or 0)
        d_val = str(a_row.get("arrival_date") or "").strip()
        c_val = str(a_row.get("container") or "").strip()
        if m_key in arrived_sum_map:
            arrived_sum_map[m_key] += q_val
            c_tag = f" [{c_val}]" if c_val else ""
            arrival_history_map[m_key].append(f"{d_val}: +{q_val}{c_tag}")

    # 2. 读取 Xero 发票库存联动状态（区分：已付款锁定 vs 已Close完结）
    xero_links_list = []
    if cloud_connected:
        try:
            xl_res2 = supabase.table("xero_stock_links").select("*").execute()
            xero_links_list = xl_res2.data or []
        except Exception:
            pass

    reserved_sum_map = {m: 0 for m in ALL_INVENTORY_SYNC_ITEMS}
    xero_closed_invs = set()
    xero_closed_map = {m: 0 for m in ALL_INVENTORY_SYNC_ITEMS}

    for xl in xero_links_list:
        st_txt = str(xl.get("allocation_status") or "")
        inv_num = str(xl.get("invoice_number") or "").strip()
        try:
            items_arr = json.loads(xl.get("items_json") or "[]")
        except Exception:
            items_arr = []

        if "付款锁定" in st_txt or "Reserved" in st_txt:
            for it in items_arr:
                m_k = str(it.get("model") or "").strip()
                if m_k in reserved_sum_map:
                    reserved_sum_map[m_k] += int(it.get("qty") or 0)
        elif "已完成" in st_txt or "Close" in st_txt:
            if inv_num:
                xero_closed_invs.add(inv_num)
            for it in items_arr:
                m_k = str(it.get("model") or "").strip()
                if m_k in xero_closed_map:
                    xero_closed_map[m_k] += int(it.get("qty") or 0)

    # 3. 统计【已交付项目】中的安装消耗（自动去重已由 Xero Close 统计过的同单号记录）
    delivered_sum_map = {m: xero_closed_map[m] for m in ALL_INVENTORY_SYNC_ITEMS}
    if not df_proj.empty:
        for _, p_row in df_proj.iterrows():
            p_inv = str(p_row.get("xero_invoice") or "").strip()
            if p_inv and p_inv in xero_closed_invs:
                continue

            main_m = str(p_row.get("model", "")).strip()
            main_q = int(p_row.get("quantity") or 0)
            if main_m in delivered_sum_map:
                delivered_sum_map[main_m] += main_q
            elif f"{main_m} - Black" in delivered_sum_map:
                delivered_sum_map[f"{main_m} - Black"] += main_q

            notes_txt = str(p_row.get("notes") or "")
            if "选配:" in notes_txt:
                addon_part = notes_txt.split("选配:", 1)[1].split("|")[0].strip()
                for token in addon_part.split(","):
                    tk = token.strip()
                    qty_match = re.search(r"\(x(\d+)\)$", tk)
                    if qty_match:
                        ad_q = int(qty_match.group(1))
                        ad_name = tk[:qty_match.start()].strip()
                    else:
                        ad_q = 1
                        ad_name = tk
                    if ad_name in delivered_sum_map:
                        delivered_sum_map[ad_name] += ad_q

    # 4. 读取【慈善捐赠 / 手动出库扣减】记录
    manual_deduct_list = []
    if cloud_connected:
        try:
            md_res = supabase.table("manual_stock_deductions").select("*").order("deduct_date", desc=True).execute()
            manual_deduct_list = md_res.data or []
        except Exception:
            pass

    manual_sum_map = {m: 0 for m in ALL_INVENTORY_SYNC_ITEMS}
    for md in manual_deduct_list:
        try:
            m_items = json.loads(md.get("items_json") or "[]")
        except Exception:
            m_items = []
        for it in m_items:
            m_k = str(it.get("model") or "").strip()
            if m_k in manual_sum_map:
                manual_sum_map[m_k] += int(it.get("qty") or 0)

    # 5. 生成全自动库存汇总总表
    summary_rows = []
    for m_name in ALL_INVENTORY_SYNC_ITEMS:
        tot_arr = arrived_sum_map.get(m_name, 0)
        tot_res = reserved_sum_map.get(m_name, 0)
        tot_deliv = delivered_sum_map.get(m_name, 0)
        tot_man = manual_sum_map.get(m_name, 0)
        avail_qty = tot_arr - tot_res - tot_deliv - tot_man
        hist_str = " | ".join(arrival_history_map[m_name]) if arrival_history_map[m_name] else "暂无到货记录"
        summary_rows.append({
            "目前可用库存": avail_qty,
            "累计到货总数": tot_arr,
            "历次到货记录": hist_str,
            "产品 / 配件单项": m_name,
            "Xero付款锁定": tot_res,
            "已安装/Close完结": tot_deliv,
            "慈善/手动出库": tot_man,
        })

    st.dataframe(
        pd.DataFrame(summary_rows),
        use_container_width=True,
        hide_index=True,
        column_config={
            "目前可用库存": st.column_config.NumberColumn(tr("1️⃣ 目前可用库存", 'Available stock'), format="%d"),
            "累计到货总数": st.column_config.NumberColumn(tr("2️⃣ 累计到货总数", 'Total arrivals'), format="%d"),
            "历次到货记录": st.column_config.TextColumn(tr("3️⃣ 历次到货记录（展开下方管理）", 'Arrival history'), width="large"),
            "产品 / 配件单项": st.column_config.TextColumn(tr("产品 / 配件单项", 'Product / accessory'), width="medium"),
            "Xero付款锁定": st.column_config.NumberColumn(tr("🔒 Xero锁定", 'Xero reserved'), format="%d"),
            "已安装/Close完结": st.column_config.NumberColumn(tr("✅ 已安装完结", 'Completed installations'), format="%d"),
            "慈善/手动出库": st.column_config.NumberColumn(tr("🎁 慈善/手动出库", 'Manual deductions'), format="%d"),
        }
    )

    # 6. 可扩展菜单 A：批量录入 & 管理历次到货批次
    with st.expander(tr("📂 展开管理：历次到货批次明细（批量录入新到货 / 修改历史批次）", 'Manage arrival batches'), expanded=False):
        if is_admin:
            with st.form("form_add_arrival_batch", clear_on_submit=True):
                st.markdown(tr("**➕ 批量录入新到货批次（填好日期与柜号后，在下方对应产品栏直接填数量即可）**", '**Enter new arrival batch and product quantities**'))
                ac1, ac2, ac3, ac4 = st.columns([1.1, 1.3, 1.3, 1.8])
                with ac1:
                    new_arr_date = st.date_input(tr("到货日期", 'Arrival date'), value=nz_now.date(), key="v2_widget_1838")
                with ac2:
                    new_arr_c1 = st.text_input(tr("货柜号 1 *", 'Container number 1 *'), placeholder="如: FFAU7196428", key="v2_widget_1840")
                with ac3:
                    new_arr_c2 = st.text_input(tr("货柜号 2 (选填)", 'Container number 2 (optional)'), placeholder="如: MSKU9012345", key="v2_widget_1842")
                with ac4:
                    new_arr_notes = st.text_input(tr("本批到货备注 (选填)", 'Batch notes (optional)'), placeholder="如: 12月上海发运整柜", key="v2_widget_1844")

                batch_template_df = pd.DataFrame([
                    {"产品 / 配件单项": m_item, "本次到货数量": 0}
                    for m_item in ALL_INVENTORY_SYNC_ITEMS
                ])
                edited_batch_df = st.data_editor(
                    batch_template_df,
                    use_container_width=True,
                    hide_index=True,
                    height=340,
                    key="batch_arrival_matrix_editor",
                    column_config={
                        "产品 / 配件单项": st.column_config.TextColumn(tr("产品 / 配件单项 (Model)", 'Product / accessory'), disabled=True, width="large"),
                        "本次到货数量": st.column_config.NumberColumn(tr("本次到货数量 (填 >0)", 'Arrival quantity (>0)'), min_value=0, step=1, default=0),
                    }
                )

                if st.form_submit_button(tr("✅ 一键批量录入本批所有到货", 'Save arrival batch'), type="primary"):
                    if not cloud_connected:
                        st.error(tr("当前云端数据库未连接。", 'Database disconnected.'))
                    else:
                        containers_combined = " / ".join([c.strip() for c in [new_arr_c1, new_arr_c2] if c.strip()])
                        rows_to_insert = []
                        for _, b_row in edited_batch_df.iterrows():
                            q_num = int(b_row["本次到货数量"] or 0)
                            if q_num > 0:
                                rows_to_insert.append({
                                    "arrival_date": new_arr_date.isoformat(),
                                    "model": str(b_row["产品 / 配件单项"]).strip(),
                                    "quantity": q_num,
                                    "container": containers_combined,
                                    "notes": new_arr_notes.strip(),
                                })
                        if not rows_to_insert:
                            st.warning(tr("⚠️ 请至少为一项产品填写大于 0 的到货数量后再提交。", 'Enter a positive arrival quantity for at least one product.'))
                        else:
                            supabase.table("stock_arrivals").insert(rows_to_insert).execute()
                            st.success(f"✅ 已成功批量录入 {len(rows_to_insert)} 项产品的到货记录，上方可用库存已自动更新！")
                            st.rerun()

        st.markdown(tr("**📋 历次到货历史流水表（管理员可按记录修改，禁止批量删除）**", '**Arrival history (administrators can edit records; bulk deletion disabled)**'))
        if arrivals_list:
            df_arr_edit = pd.DataFrame(arrivals_list)[["id", "arrival_date", "model", "quantity", "container", "notes"]].rename(columns={
                "arrival_date": "到货日期",
                "model": "产品单项",
                "quantity": "到货数量",
                "container": "货柜号",
                "notes": "备注",
            })
        else:
            df_arr_edit = pd.DataFrame(columns=["id", "到货日期", "产品单项", "到货数量", "货柜号", "备注"])

        edited_arrivals = st.data_editor(
            df_arr_edit,
            num_rows="fixed",
            use_container_width=True,
            disabled=["id"] if is_admin else True,
            key="arrival_history_editor",
            column_config={
                "到货日期": st.column_config.TextColumn(tr("到货日期 (YYYY-MM-DD)", 'Arrival date (YYYY-MM-DD)'), required=True),
                "产品单项": st.column_config.SelectboxColumn(tr("产品单项", 'Product'), options=ALL_INVENTORY_SYNC_ITEMS, required=True, width="large"),
                "到货数量": st.column_config.NumberColumn(tr("本次到货数量", 'Arrival quantity'), min_value=1, step=1, required=True),
                "货柜号": st.column_config.TextColumn(tr("货柜号 / 批次", 'Container / batch')),
                "备注": st.column_config.TextColumn(tr("备注", 'Notes')),
            }
        )

        if is_admin and st.button(tr("💾 保存历次到货明细修改", 'Save arrival changes')):
            if cloud_connected:
                try:
                    original = {str(r["id"]): r for r in arrivals_list}
                    changes = []
                    for _, r in edited_arrivals.iterrows():
                        rid = str(r["id"])
                        if rid not in original:
                            raise ValueError("Unknown arrival ID")
                        old = original[rid]
                        payload = {"arrival_date": date.fromisoformat(str(r["到货日期"])[:10]).isoformat(),
                                   "model": str(r["产品单项"]), "quantity": int(r["到货数量"]),
                                   "container": "" if pd.isna(r["货柜号"]) else str(r["货柜号"]),
                                   "notes": "" if pd.isna(r["备注"]) else str(r["备注"])}
                        if payload["quantity"] < 1 or payload["model"] not in ALL_INVENTORY_SYNC_ITEMS:
                            raise ValueError("Invalid arrival quantity or product")
                        if any(str(old.get(k) or "") != str(v) for k,v in payload.items()):
                            changes.append((old["id"], payload))
                    for rid, payload in changes:
                        supabase.table("stock_arrivals").update(payload).eq("id", rid).execute()
                    st.success(f"Updated {len(changes)} arrival records")
                    st.rerun()
                except Exception:
                    st.error("Arrival update failed; reload and verify saved records before retrying.")

    # 7. 可扩展菜单 B：手动减少库存（慈善捐赠 / 样板间 / 损耗专用）
    with st.expander(tr("🎁 展开管理：手动减少库存（慈善捐赠 Charity Donation / 展厅样板 / 其他出库）", 'Manage manual stock deductions'), expanded=False):
        if is_admin:
            with st.form("form_manual_deduct", clear_on_submit=True):
                st.markdown(tr("**➖ 登记慈善捐赠或手动出库扣减（提交后自动从上方可用库存中扣除）**", '**Record donation or manual stock deduction**'))
                mc1, mc2, mc3 = st.columns([1.1, 1.4, 2.5])
                with mc1:
                    md_date = st.date_input(tr("出库 / 捐赠日期", 'Deduction / donation date'), value=nz_now.date(), key="v2_widget_1944")
                with mc2:
                    md_reason = st.selectbox(tr("出库类型", 'Deduction type'), ["慈善捐赠 (Charity Donation)", "展厅样板 (Display Sample)", "工程损耗/自用 (Internal Use)", "其他出库 (Other)"], key="v2_widget_1946")
                with mc3:
                    md_notes = st.text_input(tr("受赠机构 / 活动名称 / 备注 *", 'Recipient / event / notes *'), placeholder="如: 圣诞社区慈善捐赠活动 / Silverdale展厅新增", key="v2_widget_1948")

                md_template_df = pd.DataFrame([
                    {"产品 / 配件单项": m_item, "减少数量": 0}
                    for m_item in ALL_INVENTORY_SYNC_ITEMS
                ])
                edited_md_df = st.data_editor(
                    md_template_df,
                    use_container_width=True,
                    hide_index=True,
                    height=300,
                    key="manual_deduct_matrix_editor",
                    column_config={
                        "产品 / 配件单项": st.column_config.TextColumn(tr("选择要减少库存的产品单项", 'Product to deduct'), disabled=True, width="large"),
                        "减少数量": st.column_config.NumberColumn(tr("减少数量 (填 >0)", 'Quantity to deduct (>0)'), min_value=0, step=1, default=0),
                    }
                )

                if st.form_submit_button(tr("✅ 确认扣减库存并存档记录", 'Confirm stock deduction'), type="primary"):
                    if not cloud_connected:
                        st.error(tr("当前云端数据库未连接。", 'Database disconnected.'))
                    else:
                        deducted_items = []
                        for _, mr in edited_md_df.iterrows():
                            dq = int(mr["减少数量"] or 0)
                            if dq > 0:
                                deducted_items.append({"model": str(mr["产品 / 配件单项"]).strip(), "qty": dq})
                        if not deducted_items:
                            st.warning(tr("⚠️ 请至少为一项产品填写大于 0 的减少数量。", 'Enter a positive deduction quantity.'))
                        else:
                            supabase.table("manual_stock_deductions").insert({
                                "deduct_date": md_date.isoformat(),
                                "reason_type": md_reason,
                                "recipient_notes": md_notes.strip(),
                                "items_json": json.dumps(deducted_items, ensure_ascii=False),
                            }).execute()
                            st.success(f"✅ 已成功登记【{md_reason}】出库，上方可用库存已自动扣除！")
                            st.rerun()

        if manual_deduct_list:
            st.markdown(tr("**📋 历史慈善捐赠 / 手动出库台账：**", '**Manual deduction history**'))
            df_md_show = pd.DataFrame([
                {
                    "出库日期": m.get("deduct_date", ""),
                    "出库类型": m.get("reason_type", ""),
                    "受赠方 / 活动备注": m.get("recipient_notes", ""),
                    "扣减产品明细": ", ".join([f"{it['model']} -{it['qty']}" for it in json.loads(m.get("items_json") or "[]")]),
                }
                for m in manual_deduct_list
            ])
            st.dataframe(df_md_show, use_container_width=True, hide_index=True)

    st.markdown(tr("### 🚢 维运网货柜实时动态直达", '### Container tracking'))
    c_num = st.text_input(tr("输入要查询的货柜号 / 提单号", 'Container / bill of lading number'), "FFAU7196428", key="v2_widget_2001")
    st.link_button(f"🔍 前往维运网追踪货柜 [{c_num}] 船期与靠泊状态", "https://weiyun001.com")


# --- 模块 3：已完成项目（供货 / 供货+安装）与 3 年质保追踪（与库存表全自动同步扣减） ---
if nav_index == proj_tab_idx:
    st.subheader(tr("🛠️ 已交付项目清单 & 3 年质保期追踪（登记后自动从上方可用库存中扣除）", 'Delivered projects and three-year warranty tracking'))

    cabin_choices = CABIN_STOCK_ITEMS
    addon_choices = (
        list(CURTAIN_WALL_CATALOG.keys())
        + list(DOOR_WINDOW_CATALOG.keys())
        + LINING_STOCK_ITEMS
        + list(ROOFING_CATALOG.keys())
        + list(KIT_CATALOG.keys())
        + ELECTRICAL_ADDON_STOCK_ITEMS
    )

    with st.expander(tr("➕ 登记新交付项目（提交后自动同步扣减可用库存，并开启 3 年质保）", 'Register delivered project'), expanded=True):
        with st.form("form_delivered_project", clear_on_submit=True):
            fc1, fc2, fc3 = st.columns(3)
            with fc1:
                p_cust_name = st.text_input(tr("客户姓名 / 公司名 (Xero Contact) *", 'Customer / company name *'), placeholder="例如: Dave Mount", key="v2_widget_2023")
                p_phone = st.text_input(tr("联系电话 Phone", 'Phone'), placeholder="例如: 021 123 4567", key="v2_widget_2024")
                p_email = st.text_input(tr("电子邮箱 Email", 'Email'), placeholder="例如: dave@example.co.nz", key="v2_widget_2025")
            with fc2:
                p_xero_inv = st.text_input(tr("关联 Xero 发票号 (Invoice #，自动同步收款状态)", 'Linked Xero invoice number'), placeholder="例如: INV-0176", key="v2_widget_2027")
                p_service_type = st.selectbox(tr("交付类型", 'Delivery type'), ["供货+安装 (Supply & Install)", "单纯供货 (Supply Only)"], key="v2_widget_2028")
                p_address = st.text_input(tr("项目 / 送货地址 Site Address", 'Site address'), placeholder="例如: Cromwell / Auckland", key="v2_widget_2029")
            with fc3:
                p_model = st.selectbox(tr("交付主箱房型号（含黑白颜色）*", 'Delivered cabin model and colour *'), cabin_choices, key="v2_widget_2031")
                p_qty = st.number_input(tr("箱房交付数量（自动计入已安装扣除）", 'Delivered cabin quantity'), min_value=1, step=1, value=1, key="v2_widget_2032")
                p_deliv_date = st.date_input(tr("交付 / 安装完成日期（质保起算日）", 'Delivery / installation completion date'), value=nz_now.date(), key="v2_widget_2033")

            p_addons = st.multiselect(
                tr("同步交付的幕墙 / 门窗 / 装饰板 / 屋顶 / 卫浴电路 / 雨水槽配件（可选）", 'Delivered accessories (optional)'),
                addon_choices
            , key="v2_widget_2035")
            col_pn1, col_pn2 = st.columns([1, 2])
            with col_pn1:
                p_addon_qty = st.number_input(tr("所选配件默认数量（如门窗数/板材sqm）", 'Quantity per selected accessory'), min_value=1, step=1, value=1, key="v2_widget_2041")
            with col_pn2:
                p_notes = st.text_input(tr("项目配置备注（选填）", 'Project notes (optional)'), key="v2_widget_2043")

            submit_proj = st.form_submit_button(tr("✅ 确认交付并同步更新库存与质保", 'Confirm delivery and update stock and warranty'), type="primary")

            if submit_proj:
                if not p_cust_name.strip() or not p_model.strip():
                    st.error(tr("请填写【客户姓名】和【交付主箱房型号】！", 'Enter customer and cabin model.'))
                elif not cloud_connected:
                    st.error(tr("当前云端数据库未连接，无法保存交付项目。", 'Database disconnected; cannot save delivery.'))
                else:
                    try:
                        try:
                            warranty_end = p_deliv_date.replace(year=p_deliv_date.year + 3)
                        except ValueError:
                            warranty_end = p_deliv_date.replace(year=p_deliv_date.year + 3, day=28)

                        combined_notes = p_notes.strip()
                        if p_addons:
                            addons_str = "选配: " + ", ".join([f"{ad} (x{int(p_addon_qty)})" for ad in p_addons])
                            combined_notes = f"{addons_str} | {combined_notes}" if combined_notes else addons_str

                        payload = {
                            "xero_invoice": p_xero_inv.strip(),
                            "customer_name": p_cust_name.strip(),
                            "phone": p_phone.strip(),
                            "email": p_email.strip(),
                            "site_address": p_address.strip(),
                            "service_type": p_service_type,
                            "model": p_model.strip(),
                            "quantity": int(p_qty),
                            "delivery_date": p_deliv_date.isoformat(),
                            "warranty_end_date": warranty_end.isoformat(),
                            "notes": combined_notes,
                        }
                        supabase.table("delivered_projects").insert(payload).execute()
                        st.success(f"✅ 已登记交付（{p_model} x{int(p_qty)}），库存表已自动扣除对应数量，3 年质保期至 {warranty_end}。")
                        st.rerun()
                    except Exception as e:
                        st.error(f"登记交付项目失败：{e}")


    if not df_proj.empty:
        today_nz = nz_now.date()

        def format_warranty(end_str):
            try:
                end_d = date.fromisoformat(str(end_str)[:10])
                days_left = (end_d - today_nz).days
                if days_left < 0:
                    return f"🔴 已过保 ({abs(days_left)}天前)"
                elif days_left <= 90:
                    return f"🟡 即将到期 (剩{days_left}天)"
                else:
                    return f"🟢 质保中 (剩{days_left}天)"
            except Exception:
                return "未知"

        def match_xero_payment(inv_no_str):
            key = str(inv_no_str or "").strip()
            if not key:
                return "未填发票号"
            if not xero_configured or xero_err_msg == "NEED_AUTH":
                return "待授权 Xero"
            return xero_status_lookup.get(key, "❓ Xero 未找到此单号")

        df_proj["warranty_status"] = df_proj["warranty_end_date"].apply(format_warranty)
        df_proj["xero_payment_status"] = df_proj["xero_invoice"].apply(match_xero_payment)

        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            f_service = st.selectbox(tr("筛选交付类型", 'Filter delivery type'), ["全部", "供货+安装 (Supply & Install)", "单纯供货 (Supply Only)"], key="v2_widget_2113")
        with col_f2:
            f_search = st.text_input(tr("🔍 搜索客户姓名 / Xero 发票号 / 地址 / 型号", 'Search customer / invoice / address / model'), "", key="v2_widget_2115")

        view_proj = df_proj.copy()
        if f_service != "全部":
            view_proj = view_proj[view_proj["service_type"] == f_service]
        if f_search.strip():
            kw = f_search.strip().lower()
            view_proj = view_proj[
                view_proj["customer_name"].astype(str).str.lower().str.contains(kw) |
                view_proj["xero_invoice"].astype(str).str.lower().str.contains(kw) |
                view_proj["site_address"].astype(str).str.lower().str.contains(kw) |
                view_proj["model"].astype(str).str.lower().str.contains(kw)
            ]

        cols_to_show = [
            "delivery_date", "warranty_end_date", "warranty_status",
            "xero_invoice", "xero_payment_status", "customer_name", "phone", "email",
            "service_type", "model", "quantity", "site_address", "notes"
        ]
        st.dataframe(
            view_proj[cols_to_show],
            use_container_width=True,
            hide_index=True,
            column_config={
                "delivery_date": "交付日期",
                "warranty_end_date": "3年质保到期日",
                "warranty_status": "质保状态",
                "xero_invoice": "Xero 发票号",
                "xero_payment_status": "Xero 实时收款状态",
                "customer_name": "客户姓名",
                "phone": "电话",
                "email": "邮箱",
                "service_type": "交付类型",
                "model": "产品型号",
                "quantity": "数量",
                "site_address": "项目/送货地址",
                "notes": "配置备注",
            }
        )

        xero_contacts_csv = pd.DataFrame({
            "*ContactName": view_proj["customer_name"],
            "EmailAddress": view_proj["email"],
            "PhoneNumber": view_proj["phone"],
            "POAddressLine1": view_proj["site_address"],
            "XeroInvoiceRef": view_proj["xero_invoice"],
            "XeroPaymentStatus": view_proj["xero_payment_status"],
            "ServiceType": view_proj["service_type"],
            "ProductModel": view_proj["model"],
            "DeliveryDate": view_proj["delivery_date"],
            "WarrantyEndDate": view_proj["warranty_end_date"],
        }).to_csv(index=False).encode("utf-8-sig")

        st.download_button(
            label="📥 导出已交付客户与3年质保台账 CSV（可直接导入 Xero Contacts）",
            data=xero_contacts_csv,
            file_name=f"Magixity_Delivered_Warranty_{date_code}.csv",
            mime="text/csv",
        )
    else:
        st.info(tr("暂无已交付项目记录，上方填写交付信息并提交后，将自动扣减对应现货库存并开始计算 3 年质保期。", 'No delivered projects yet.'))

# --- 模块 4：CRM 客户管理 (云端永久同步) ---
if nav_index == crm_tab_idx:
    st.subheader(tr("全渠道客户询盘与定金跟进表 (所有人可新增与更新状态)", 'Customer enquiries and follow-up'))
    display_crm = df_crm.drop(columns=["id"], errors="ignore")
    edited_crm = st.data_editor(display_crm, num_rows="dynamic", use_container_width=True)
    if st.button(tr("💾 保存客户跟进记录到云端数据库", 'Save customer records')):
        if cloud_connected:
            for idx, r in edited_crm.iterrows():
                db_row = {
                    "name": str(r["客户姓名 Name"]),
                    "phone": str(r["电话 Phone"]),
                    "source": str(r["来源 Source"]),
                    "model": str(r["意向型号 Model"]),
                    "location": str(r["送货地 Location"]),
                    "status": str(r["状态 Status"]),
                    "notes": str(r["备注 Notes"])
                }
                if idx < len(df_crm):
                    rec_id = int(df_crm.iloc[idx]["id"])
                    supabase.table("crm").update(db_row).eq("id", rec_id).execute()
                else:
                    supabase.table("crm").insert(db_row).execute()
            st.success(tr("✅ 客户记录已永久保存至云端！", 'Customer records saved.'))
            st.rerun()
        else:
            st.error(tr("当前云端数据库未连接，请先核对 Secrets 里的 SUPABASE_KEY。", 'Database disconnected. Check Supabase Secrets.'))

# --- 仅管理员可见：广告 ROI 与 Hostinger 官网联动 ---
if is_admin:
    if nav_index == 5:
        st.subheader(tr("各平台广告投入与真实成单回报率 (ROI)", 'Advertising spend and ROI'))
        display_ads = df_ads.drop(columns=["id"], errors="ignore")
        edited_ads = st.data_editor(display_ads, num_rows="dynamic", use_container_width=True)
        if st.button(tr("💾 保存广告数据到云端", 'Save advertising records')):
            if cloud_connected:
                for idx, r in edited_ads.iterrows():
                    db_row = {
                        "platform": str(r["平台 Platform"]),
                        "spend_nzd": float(r["本月花费 Spend(NZD)"]),
                        "leads": int(r["带来询盘 Leads"]),
                        "deals": int(r["已成交 Deals"])
                    }
                    if idx < len(df_ads):
                        rec_id = int(df_ads.iloc[idx]["id"])
                        supabase.table("ads").update(db_row).eq("id", rec_id).execute()
                    else:
                        supabase.table("ads").insert(db_row).execute()
                st.success(tr("✅ 广告数据已保存！", 'Advertising records saved.'))
                st.rerun()
        total_spend = edited_ads["本月花费 Spend(NZD)"].sum() if not edited_ads.empty else 0
        total_leads = edited_ads["带来询盘 Leads"].sum() if not edited_ads.empty else 0
        total_deals = edited_ads["已成交 Deals"].sum() if not edited_ads.empty else 0
        cpl = total_spend / total_leads if total_leads > 0 else 0
        st.info(f"📈 **本月汇总**：广告总投入 `${total_spend:,.2f} NZD` | 总有效询盘 `{total_leads}` 条 | 平均单条询盘成本 `${cpl:,.2f} NZD` | 总成交 `{total_deals}` 单")

    if nav_index == 6:
        st.subheader(tr("Hostinger 官网 (magixity.co.nz) 现货公告同步器", 'Hostinger website stock announcement'))
        st.write(tr("在 Hostinger 网页编辑器中添加一个 **Embed Code（嵌入代码）** 模块，粘贴以下代码，即可把上方库存表里的最新现货与到港时间同步展示在官网上：", 'Paste this code into a Hostinger Embed Code block to display stock and ETA.'))
        
        stock_li_items = ""
        if not df_inv.empty:
            for _, row in df_inv.iterrows():
                m_name = row["型号 Model"]
                s_qty = int(row["现货数量 In Stock"] or 0)
                if "Standard Edition Cabin" in m_name:
                    eta_str = str(row["预计到港 ETA"] or "").strip()
                    eta_note = f" (Next Arrival ETA: {eta_str})" if eta_str else ""
                    stock_li_items += f"    <li><strong>{m_name}:</strong> {s_qty} In Stock{eta_note}</li>\n"
        if not stock_li_items:
            stock_li_items = "    <li>Contact Silverdale yard for live stock availability.</li>\n"

        embed_html = (
            '<div style="font-family: Arial; padding: 15px; border: 1px solid #ddd; border-radius: 8px; background: #f9f9f9;">\n'
            '  <h3 style="margin-top:0;">🏗️ Magixity Silverdale Live Stock & Arrival Update</h3>\n'
            '  <ul>\n'
            f'{stock_li_items.rstrip()}\n'
            '  </ul>\n'
            f'  <p style="font-size: 12px; color: #666;">Last Updated: {nz_now.strftime("%Y-%m-%d %H:%M")} NZT</p>\n'
            '</div>'
        )
        st.code(embed_html, language="html")
# --- 第 4 段结束 ---

# Streamlit Cloud Secrets template (copy without comment markers):
# ADMIN_USER = "your-admin-user"
# ADMIN_PASS = "your-new-strong-password"
# STAFF_USER = "your-staff-user"
# STAFF_PASS = "your-new-strong-password"
# SUPABASE_URL = "https://your-project.supabase.co"
# SUPABASE_KEY = "your-server-side-key"
# XERO_CLIENT_ID = ""
# XERO_CLIENT_SECRET = ""
# XERO_REDIRECT_URI = "https://your-app.streamlit.app"
# OPENAI_API_KEY = ""
