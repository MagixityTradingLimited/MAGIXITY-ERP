import streamlit as st
import pandas as pd
import json
import tempfile
import os
import re
import urllib.parse
import requests
from datetime import datetime, date
from zoneinfo import ZoneInfo
from fpdf import FPDF
from openai import OpenAI
from supabase import create_client, Client

# ================= 页面基础配置 =================
st.set_page_config(page_title="Magixity 业务智能中台", page_icon="🏢", layout="wide")

nz_now = datetime.now(ZoneInfo("Pacific/Auckland"))
date_code = nz_now.strftime("%Y%m%d")

# ================= 最新精简版 Excel 标准价格单全量字典 =================
STANDARD_CABIN_CATALOG = {
    "4m x 3m Standard Edition Cabin": {"size": "4m x 3m", "cost_usd": 1600.0, "price_nzd": 4799.0},
    "6m x 3m Standard Edition Cabin": {"size": "6m x 3m", "cost_usd": 2000.0, "price_nzd": 5999.0},
    "6m x 4m Standard Edition Cabin": {"size": "6m x 4m", "cost_usd": 2400.0, "price_nzd": 6999.0},
}

CURTAIN_WALL_CATALOG = {
    "1m Curtain Wall (Includes 1 Window)": 999,
    "3m Curtain Wall (Includes 1 Window)": 1899,
    "4m Curtain Wall (Includes 1 Opening Glass Double Door)": 2899,
    "6m Curtain Wall (Includes 1 Double Door & 2 Windows)": 4899,
    "6m Curtain Wall (Frameless Glass)": 3499,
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
}

ALL_INVENTORY_SYNC_ITEMS = (
    list(STANDARD_CABIN_CATALOG.keys())
    + list(CURTAIN_WALL_CATALOG.keys())
    + list(DOOR_WINDOW_CATALOG.keys())
    + list(LINING_FLOORING_CATALOG.keys())
    + list(ROOFING_CATALOG.keys())
    + list(KIT_CATALOG.keys())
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
    raw_url = "".join(["https://", "czcvemmnykcndhxmxzrt", ".supabase.co"])
    raw_key = clean_ascii(st.secrets.get("SUPABASE_KEY", ""))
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

if "code" in st.query_params and xero_configured:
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
            st.session_state["logged_in"] = True
            st.session_state["role"] = "admin"
            st.session_state["username"] = str(st.secrets.get("ADMIN_USER", "admin"))
            st.rerun()
        else:
            st.error(f"Xero 授权换取令牌失败: {token_resp.text}")
            st.query_params.clear()
    except Exception as e:
        st.error(f"Xero 回调处理异常: {e}")
        st.query_params.clear()
# --- 第 1 段结束 ---
# --- 第 2 段开始 ---
# ================= 3. 安全登录门禁与角色权限隔离 =================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.role = None
    st.session_state.username = ""

if not st.session_state.logged_in:
    col_l, col_m, col_r = st.columns([1, 1.5, 1])
    with col_m:
        st.title("🏢 Magixity 业务智能中台")
        st.subheader("请登录系统 (System Login)")
        u_input = st.text_input("账号 (Username)")
        p_input = st.text_input("密码 (Password)", type="password")
        if st.button("登录 (Sign In)", type="primary", use_container_width=True):
            if u_input == str(st.secrets.get("ADMIN_USER", "admin")).strip() and p_input == str(st.secrets.get("ADMIN_PASS", "Magixity888")).strip():
                st.session_state.logged_in = True
                st.session_state.role = "admin"
                st.session_state.username = u_input
                st.rerun()
            elif u_input == str(st.secrets.get("STAFF_USER", "staff")).strip() and p_input == str(st.secrets.get("STAFF_PASS", "Silverdale123")).strip():
                st.session_state.logged_in = True
                st.session_state.role = "staff"
                st.session_state.username = u_input
                st.rerun()
            else:
                st.error("❌ 账号或密码错误，请重试。")
    st.stop()

is_admin = (st.session_state.role == "admin")

# ================= 4. 动态主题换肤 CSS 引擎 =================
if "custom_css" not in st.session_state:
    st.session_state.custom_css = ""
if st.session_state.custom_css:
    st.markdown(f"<style>{st.session_state.custom_css}</style>", unsafe_allow_html=True)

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
        "state": "magixity_erp_auth",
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
    st.warning(f"⚠️ 云端数据库连接提示：{db_err}")

# ================= 侧边栏：账号状态、Xero连接状态、公司抬头、Logo与收款账号 =================
with st.sidebar:
    st.title("🏢 Magixity 控制台")
    role_label = "👑 老板管理员 (全权限)" if is_admin else "👤 员工账号 (标准权限)"

    saved_ref_tok = st.session_state.get("xero_refresh_token", "")
    saved_ten_id = st.session_state.get("xero_tenant_id", "")
    if not saved_ref_tok and cloud_connected and xero_configured:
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
    if xero_configured:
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
    if st.button("🚪 退出登录 (Logout)"):
        st.session_state.logged_in = False
        st.rerun()

    st.divider()
    secret_key = clean_ascii(st.secrets.get("OPENAI_API_KEY", ""))
    if secret_key.startswith("sk-"):
        api_key = secret_key
        st.caption("✅ AI 语音/指令密钥已从后台安全加载")
    else:
        api_key = st.text_input("🔑 输入 OpenAI API Key (开启AI语音/指令)", type="password")
    
    st.divider()
    st.subheader("💱 三币种实时参考汇率")
    usd_to_nzd = st.number_input("1 USD = ? NZD", value=1.68, step=0.01)
    usd_to_cny = st.number_input("1 USD = ? CNY", value=7.25, step=0.01)
    nzd_to_cny = round(usd_to_cny / usd_to_nzd, 4)
    st.info(f"当前换算：**1 NZD ≈ {nzd_to_cny} CNY**")
    
    st.divider()
    st.subheader("🧾 正式发票/报价单抬头信息")
    uploaded_logo = st.file_uploader("临时替换 Logo (默认自动使用仓库 LOGO.jpg)", type=["png", "jpg", "jpeg"])
    comp_name = st.text_input("公司名称 (Company Name)", "MAGIXITY TRADING LIMITED")
    comp_addr = st.text_input("公司地址 (Address)", "69 Foundry Road, Silverdale, Auckland 0932")
    comp_phone = st.text_input("联系电话 (Phone)", "+64 22 038 0120")
    comp_email = st.text_input("公司邮箱 (Email)", "info@magixity.co.nz")
    comp_gst = st.text_input("GST 税号 (GST Number)", "141-838-644")
    
    st.markdown("**🏦 银行收款账号 (印在单据底部)**")
    bank_name = st.text_input("开户银行 (Bank)", "ANZ Bank New Zealand")
    bank_acc_name = st.text_input("账户名称 (Account Name)", "Magixity Trading Limited")
    bank_acc_num = st.text_input("银行账号 (Account Number)", "06-0489-0835870-01")

# ================= 顶部：中英文语音 & 文字 AI 指挥官 =================
st.header("🎙️ AI 智能指挥官 (支持中英文语音/文字录入、查数、口头换肤)")
col_voice, col_text = st.columns([1, 2])

with col_voice:
    audio_value = st.audio_input("按住说话 (支持中英混合指令)")

with col_text:
    text_command = st.text_input("输入指令（如：新增客户 Mike 电话 021555666 来源 Facebook 想要 6m x 4m 送到 Albany / 把网页背景改成深蓝色商务风）")
    run_cmd = st.button("🚀 执行指令", type="primary")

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
        st.warning("⚠️ 请先在 Streamlit Secrets 或左侧边栏填入有效的 OpenAI API Key（以 sk- 开头）。")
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
                st.session_state.custom_css = parsed["css"]
                st.success(f"🎨 {parsed.get('msg', '界面美化已生效！')}")
                st.rerun()
            else:
                st.warning("⚠️ 仅老板管理员账号支持修改网页视觉主题。")
        else:
            st.info(f"🤖 **AI 回复：**\n\n{reply}")

st.divider()

# ================= 主功能区（按角色动态分配标签页） =================
if is_admin:
    tabs = st.tabs([
        "📄 正式税务发票/报价 & Xero导出", 
        "💰 Xero 发票与收款实时看板",
        "📦 合同库存 & 维运网船期", 
        "🛠️ 已交付项目 & 3年质保",
        "👥 客户跟进 (CRM)", 
        "📊 广告投放 ROI", 
        "🌐 Hostinger 官网联动"
    ])
else:
    tabs = st.tabs([
        "📄 正式税务发票/报价 & Xero导出", 
        "📦 现货库存 & 船期查询", 
        "🛠️ 已交付项目 & 3年质保",
        "👥 客户跟进 (CRM)"
    ])
# --- 第 2 段结束 ---
# --- 第 3 段开始 ---
# --- 模块 1：正式税务发票/报价单 + Xero CSV + 国际企业级PDF排版 ---
with tabs[0]:
    st.subheader("一键生成国际商务风 PDF 税务发票/报价单 & Xero 导入表")
    c1, c2 = st.columns([1.25, 1])
    
    with c1:
        st.markdown("#### 1. 单据类型与客户信息")
        col_doc1, col_doc2 = st.columns(2)
        with col_doc1:
            doc_type = st.selectbox("单据抬头类型 (Document Type)", ["FORMAL QUOTATION", "TAX INVOICE", "TAX INVOICE / QUOTE"])
        with col_doc2:
            auto_prefix = "QU" if "QUOTATION" in doc_type else "INV"
            default_doc_no = f"{auto_prefix}-{date_code}-01"
            if "last_doc_type" not in st.session_state or st.session_state.last_doc_type != doc_type:
                st.session_state.last_doc_type = doc_type
                st.session_state.doc_number_val = default_doc_no
            doc_number = st.text_input("单据编号 (自动匹配前缀，可手动改)", key="doc_number_val")

        cust_name = st.text_input("客户名称 (Customer Name)", "Dave Mount")
        cust_email = st.text_input("客户邮箱/电话 (Customer Contact - 选填)", "")
        cust_addr = st.text_input("送货地址 (Delivery Address)", "Cromwell, Central Otago (Mainfreight Depot)")
        
        st.markdown("#### 2. 选择箱房型号与颜色 (Standard Cabin Models)")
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
                    f"箱房型号 #{idx + 1}",
                    cabin_models_list,
                    index=m_idx,
                    key=f"cabin_model_{idx}"
                )
            with col_col:
                c_idx = cabin_colors_list.index(c_item["color"]) if c_item["color"] in cabin_colors_list else 0
                sel_c = st.selectbox(
                    "框架颜色",
                    cabin_colors_list,
                    index=c_idx,
                    key=f"cabin_color_{idx}"
                )
            with col_q:
                sel_q = st.number_input(
                    "数量 (Qty)",
                    min_value=1,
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

        if st.button("➕ 添加其他房型 (+ Add Another Cabin)", key="btn_add_cabin"):
            st.session_state.quote_cabins.append(
                {"model": "4m x 3m Standard Edition Cabin", "color": "White (白色)", "qty": 1}
            )
            st.rerun()

        primary_cabin = st.session_state.quote_cabins[0]
        size_prefix = STANDARD_CABIN_CATALOG[primary_cabin["model"]]["size"]

        st.markdown("#### 3. 玻璃幕墙升级 (Curtain Wall Options)")
        cw_display_options = {"None (无玻璃幕墙)": ("", 0)}
        for cw_name, cw_val in CURTAIN_WALL_CATALOG.items():
            cw_display_options[f"{cw_name} - ${cw_val:,}"] = (cw_name, cw_val)
        selected_cw_label = st.selectbox("选择玻璃幕墙 (Curtain Wall)", list(cw_display_options.keys()))
        cw_clean_name, cw_price = cw_display_options[selected_cw_label]

        st.markdown("#### 4. 门窗升级 (Glass Sliding & Opening Doors and Windows)")
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            qty_steel_door = st.number_input("Steel Single Door ($450)", min_value=0, value=0)
            qty_single_door = st.number_input("Glass Door - Single Opening ($999)", min_value=0, value=0)
            qty_double_door = st.number_input("Glass Door - Double Opening ($1,499)", min_value=0, value=0)
        with col_d2:
            qty_sliding_door = st.number_input("Glass Door - Sliding Door ($1,499)", min_value=0, value=0)
            qty_win_white = st.number_input("Double Sliding Windows White ($250)", min_value=0, value=0)
            qty_win_black = st.number_input("Double Sliding Windows Black ($250)", min_value=0, value=0)

        st.markdown("#### 5. 内外装饰板与地板 (按平米计价 + 颜色选择)")
        col_cl1, col_cl2 = st.columns([1, 1.3])
        with col_cl1:
            sqm_ceiling = st.number_input("升级天花板 Ceiling Lining ($30/m²)", min_value=0.0, value=0.0, step=1.0)
        with col_cl2:
            color_ceiling = st.selectbox("天花板颜色 (Ceiling Colour)", ["Gloss White (亮白)"])

        col_iw1, col_iw2 = st.columns([1, 1.3])
        with col_iw1:
            sqm_int_wall = st.number_input("内墙装饰板 Interior Wall ($30/m²)", min_value=0.0, value=0.0, step=1.0)
        with col_iw2:
            color_int_wall = st.selectbox("内墙板颜色 (Interior Wall Colour)", ["White (白色)", "Yellow (黄色)", "Blue (蓝色)"])

        col_ew1, col_ew2 = st.columns([1, 1.3])
        with col_ew1:
            sqm_ext_wall = st.number_input("外墙装饰板 Exterior Wall ($30/m²)", min_value=0.0, value=0.0, step=1.0)
        with col_ew2:
            color_ext_wall = st.selectbox("外墙板颜色 (Exterior Wall Colour)", ["Light Grey Brick Pattern (浅灰砖纹)", "Oak Woodgrain (Oak木纹)", "Black & White Marble Pattern (黑白大理石斑点)"])

        col_fl1, col_fl2 = st.columns([1, 1.3])
        with col_fl1:
            sqm_spc = st.number_input("石塑地板 SPC Flooring ($35/m²)", min_value=0.0, value=0.0, step=1.0)
        with col_fl2:
            color_spc = st.selectbox("地板颜色 (SPC Flooring Colour)", ["Light Grey Woodgrain (浅灰木纹)", "Oak Woodgrain (Oak木纹)"])

        st.markdown("#### 6. 屋顶升级与安装水电服务 (Roofing & Services)")
        install_prices = {"4m x 3m": 1799, "6m x 3m": 1899, "6m x 4m": 2099, "8m x 3m": 2199, "8m x 4m": 2499, "12m x 4m": 2799}
        inst_fee = install_prices.get(size_prefix, 1899)

        roof_display_options = {"Standard Flat Roof - Included ($0)": ("", 0)}
        for r_name, r_val in ROOFING_CATALOG.items():
            roof_display_options[f"{r_name} - +${r_val:,}"] = (r_name, r_val)
        selected_roof_label = st.selectbox("屋顶类型 (Roofing Upgrade)", list(roof_display_options.keys()))
        roof_clean_name, roof_price = roof_display_options[selected_roof_label]

        add_install = st.checkbox(f"现场专业安装 Professional Installation Fee ({size_prefix}: +${inst_fee:,} NZD)", value=False)
        add_bath = st.checkbox("卫浴套件 Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points: +$2,800 NZD)", value=False)
        add_elec = st.checkbox("电路套件 Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector: +$1,999 NZD)", value=False)

        extra_lights_qty = 0
        extra_sockets_qty = 0
        if add_elec:
            col_el1, col_el2 = st.columns(2)
            with col_el1:
                extra_lights_qty = st.number_input("额外增加灯具 Extra Lights (+$150/个)", min_value=0, value=0, step=1)
            with col_el2:
                extra_sockets_qty = st.number_input("额外增加插座 Extra Power Points (+$120/个)", min_value=0, value=0, step=1)

        st.markdown("#### 7. 运费、自定义附加项与折扣")
        if "custom_addons" not in st.session_state:
            st.session_state.custom_addons = []

        addons_to_remove = []
        for idx, ad_item in enumerate(st.session_state.custom_addons):
            col_ca1, col_ca2, col_ca3, col_ca4 = st.columns([2.2, 1.1, 0.85, 0.45])
            with col_ca1:
                ad_name = st.text_input(
                    f"自定义附加项 #{idx + 1} 名称",
                    value=ad_item.get("name", ""),
                    placeholder="如: Rainwater Gutter / Extra Install",
                    key=f"addon_name_{idx}"
                )
            with col_ca2:
                ad_price = st.number_input(
                    "单价 (NZD)",
                    value=float(ad_item.get("price", 0.0)),
                    step=10.0,
                    key=f"addon_price_{idx}"
                )
            with col_ca3:
                ad_qty = st.number_input(
                    "数量",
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

        if st.button("➕ 添加自定义附加项 (+ Add Custom Item)", key="btn_add_custom_item"):
            st.session_state.custom_addons.append({"name": "", "price": 0.0, "qty": 1})
            st.rerun()

        delivery_fee = st.number_input("吊车/卡车运费 Delivery Fee (NZD, 不含税)", value=3500.0, step=50.0)
        
        col_d_pct, col_dep = st.columns(2)
        with col_d_pct:
            max_disc = 20 if is_admin else 5
            discount_pct = st.slider("整单折扣比例 Discount (员工上限5%, 管理员20%)", 0, max_disc, 0)
        with col_dep:
            deposit_pct = st.radio("锁单定金比例", [50, 100], index=1, horizontal=True)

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
            line_items.append({"desc": cw_clean_name, "qty": 1, "unit": cw_price, "total": cw_price})
        if qty_steel_door > 0:
            line_items.append({"desc": "Steel Single Door (Single Opening)", "qty": qty_steel_door, "unit": 450, "total": 450 * qty_steel_door})
        if qty_single_door > 0:
            line_items.append({"desc": "Glass Door (Single Opening)", "qty": qty_single_door, "unit": 999, "total": 999 * qty_single_door})
        if qty_double_door > 0:
            line_items.append({"desc": "Glass Door (Double Opening)", "qty": qty_double_door, "unit": 1499, "total": 1499 * qty_double_door})
        if qty_sliding_door > 0:
            line_items.append({"desc": "Glass Door (Sliding Door)", "qty": qty_sliding_door, "unit": 1499, "total": 1499 * qty_sliding_door})
        if qty_win_white > 0:
            line_items.append({"desc": "Double Sliding Windows White", "qty": qty_win_white, "unit": 250, "total": 250 * qty_win_white})
        if qty_win_black > 0:
            line_items.append({"desc": "Double Sliding Windows Black", "qty": qty_win_black, "unit": 250, "total": 250 * qty_win_black})
        if sqm_ceiling > 0:
            line_items.append({"desc": f"Interior Ceiling Lining - {en_ceiling} ({sqm_ceiling:g} sqm)", "qty": sqm_ceiling, "unit": 30, "total": 30 * sqm_ceiling})
        if sqm_int_wall > 0:
            line_items.append({"desc": f"Interior Wall Lining (Wainscoting) - {en_int_wall} ({sqm_int_wall:g} sqm)", "qty": sqm_int_wall, "unit": 30, "total": 30 * sqm_int_wall})
        if sqm_ext_wall > 0:
            line_items.append({"desc": f"Exterior Wall Lining (Wainscoting) - {en_ext_wall} ({sqm_ext_wall:g} sqm)", "qty": sqm_ext_wall, "unit": 30, "total": 30 * sqm_ext_wall})
        if sqm_spc > 0:
            line_items.append({"desc": f"SPC Flooring - {en_spc} ({sqm_spc:g} sqm)", "qty": sqm_spc, "unit": 35, "total": 35 * sqm_spc})
        if roof_price > 0:
            line_items.append({"desc": roof_clean_name, "qty": 1, "unit": roof_price, "total": roof_price})
        if add_install:
            line_items.append({"desc": f"Professional Installation Fee ({size_prefix})", "qty": 1, "unit": inst_fee, "total": inst_fee})
        if add_bath:
            line_items.append({"desc": "Bathroom Setup (Shower, Basin, Toilet, 1 Light, 2 Power Points)", "qty": 1, "unit": 2800, "total": 2800})
        if add_elec:
            line_items.append({"desc": "Electrical Kit (1 Light, 3 Power Points, 1 Switch Box, 1 Caravan Connector)", "qty": 1, "unit": 1999, "total": 1999})
            if extra_lights_qty > 0:
                line_items.append({"desc": "Electrical Upgrade - Extra Light", "qty": extra_lights_qty, "unit": 150, "total": 150 * extra_lights_qty})
            if extra_sockets_qty > 0:
                line_items.append({"desc": "Electrical Upgrade - Extra Power Point", "qty": extra_sockets_qty, "unit": 120, "total": 120 * extra_sockets_qty})

        for ad_item in st.session_state.custom_addons:
            a_name = str(ad_item.get("name", "")).strip()
            a_price = float(ad_item.get("price", 0.0))
            a_qty = int(ad_item.get("qty", 1))
            if a_name and a_price != 0:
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
            st.metric("税前合计 Subtotal (Excl. GST)", f"${net_total:,.2f} NZD", f"GST (15%): ${gst_amt:,.2f} NZD")
        with m_col2:
            st.metric("含税总价 Grand Total (Incl. GST)", f"${grand_total:,.2f} NZD", f"{deposit_pct}% 应付金额: ${deposit_amt:,.2f} NZD")

        if is_admin and total_cabin_cost_usd > 0:
            est_cost_nzd = (total_cabin_cost_usd * usd_to_nzd) + ((subtotal - total_cabin_rev_nzd) * 0.55)
            est_profit_nzd = net_total - est_cost_nzd
            margin_pct = (est_profit_nzd / net_total) * 100 if net_total > 0 else 0
            st.success(f"🔒 **老板内部利润预估**：不含税实收 `${net_total:,.2f}` | 预估成本 `${est_cost_nzd:,.2f}` | **预计毛利 `${est_profit_nzd:,.2f} NZD` ({margin_pct:.1f}%)**")

        st.markdown("**📋 当前单据明细预览 (不含税 NZD)：**")
        preview_df = pd.DataFrame([{"项目 Description": i["desc"], "数量 Qty": i["qty"], "金额 Amount": f"${i['total']:,.2f}"} for i in line_items])
        st.dataframe(preview_df, use_container_width=True, hide_index=True)

        def get_logo_path():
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
                terms_text = f"Terms & Conditions: 100% full payment (${deposit_amt:,.2f} NZD incl. GST) is required to lock in the order and schedule freight dispatch. Upon payment, this document serves as a valid Tax Invoice for New Zealand GST purposes."
            else:
                terms_text = f"Terms & Conditions: A 50% deposit (${deposit_amt:,.2f} NZD incl. GST) is required to lock in the order. Remaining 50% balance payable prior to dispatch/delivery. This document serves as a valid Tax Invoice for New Zealand GST purposes."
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

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            st.download_button("📥 下载国际商务风正式PDF", data=create_corporate_pdf(), file_name=f"{doc_number}_{cust_name}.pdf", mime="application/pdf", type="primary")
        with col_b2:
            st.download_button("📊 导出 Xero 逐行标准 CSV", data=xero_df.to_csv(index=False).encode("utf-8"), file_name=f"Xero_{doc_number}_{cust_name}.csv", mime="text/csv")
# --- 第 3 段结束 ---
