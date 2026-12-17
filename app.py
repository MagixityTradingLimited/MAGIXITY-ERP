import streamlit as st
import pandas as pd
import json
import os
from datetime import datetime
from fpdf import FPDF
from openai import OpenAI

# ================= 页面基础配置 =================
st.set_page_config(page_title="Magixity 业务智能中台", page_icon="🏢", layout="wide")

# 初始化默认数据（首次运行自动创建示例数据）
if "inventory" not in st.session_state:
    st.session_state.inventory = pd.DataFrame([
        {"型号 Model": "6m x 3m Standard Cabin", "现货数量 In Stock": 4, "在途数量 In Transit": 6, "货柜号 Container": "FFAU7196428", "预计到港 ETA": "2027-01-15", "USD成本 Cost(USD)": 3200, "NZD售价 Price(NZD)": 11500},
        {"型号 Model": "6m x 4m Standard Cabin", "现货数量 In Stock": 2, "在途数量 In Transit": 4, "货柜号 Container": "FFAU7196428", "预计到港 ETA": "2027-01-15", "USD成本 Cost(USD)": 3900, "NZD售价 Price(NZD)": 13800},
        {"型号 Model": "12m x 4m Modular Unit", "现货数量 In Stock": 1, "在途数量 In Transit": 2, "货柜号 Container": "TGBU8823109", "预计到港 ETA": "2027-02-05", "USD成本 Cost(USD)": 7500, "NZD售价 Price(NZD)": 26500},
        {"型号 Model": "9.8m2 Consent-Exempt Cabin", "现货数量 In Stock": 5, "在途数量 In Transit": 5, "货柜号 Container": "TGBU8823109", "预计到港 ETA": "2027-02-05", "USD成本 Cost(USD)": 2100, "NZD售价 Price(NZD)": 7900},
    ])

if "crm" not in st.session_state:
    st.session_state.crm = pd.DataFrame([
        {"客户姓名 Name": "David Smith", "电话 Phone": "021-123-4567", "来源 Source": "Trade Me", "意向型号 Model": "6m x 3m Standard Cabin", "送货地 Location": "Orewa", "状态 Status": "已发报价 Quoted", "备注 Notes": "需加装卫浴包，考虑5%折扣"},
        {"客户姓名 Name": "Sarah Chen", "电话 Phone": "022-987-6543", "来源 Source": "Showroom Walk-in", "意向型号 Model": "9.8m2 Consent-Exempt Cabin", "送货地 Location": "Silverdale", "状态 Status": "已收50%定金 Deposit Paid", "备注 Notes": "下周安排吊车送货"},
    ])

if "ads" not in st.session_state:
    st.session_state.ads = pd.DataFrame([
        {"平台 Platform": "Google Ads", "本月花费 Spend(NZD)": 850, "带来询盘 Leads": 18, "已成交 Deals": 2},
        {"平台 Platform": "Trade Me", "本月花费 Spend(NZD)": 520, "带来询盘 Leads": 26, "已成交 Deals": 3},
        {"平台 Platform": "Facebook Ads", "本月花费 Spend(NZD)": 400, "带来询盘 Leads": 12, "已成交 Deals": 1},
    ])

# ================= 侧边栏：设置与三币种汇率 =================
with st.sidebar:
    st.title("🏢 Magixity 控制台")
    api_key = st.text_input("🔑 输入 OpenAI API Key (开启AI语音/指令)", type="password")
    
    st.divider()
    st.subheader("💱 三币种实时参考汇率")
    usd_to_nzd = st.number_input("1 USD = ? NZD", value=1.68, step=0.01)
    usd_to_cny = st.number_input("1 USD = ? CNY", value=7.25, step=0.01)
    nzd_to_cny = round(usd_to_cny / usd_to_nzd, 4)
    st.info(f"当前换算：**1 NZD ≈ {nzd_to_cny} CNY**")
    
    st.divider()
    st.caption("公司信息 (用于PDF报价单)")
    comp_name = st.text_input("公司名称", "Magixity Trading Limited")
    comp_addr = st.text_input("公司地址", "69 Foundry Road, Silverdale, Auckland")
    comp_phone = st.text_input("联系电话", "022 038 0120")

# ================= 顶部：中英文语音 & 文字 AI 指挥官 =================
st.header("🎙️ AI 智能指挥官 (支持中英文语音或文字直接执行)")
col_voice, col_text = st.columns([1, 2])

with col_voice:
    audio_value = st.audio_input("按住说话 (支持中英混合指令)")

with col_text:
    text_command = st.text_input("或者直接输入指令（例如：新增客户 Mike 电话 021555666 来源 Facebook 想要 6m x 4m 送到 Albany）")
    run_cmd = st.button("🚀 执行指令", type="primary")

# 处理语音转文字与 AI 自动执行
final_prompt = ""
if audio_value and api_key:
    client = OpenAI(api_key=api_key)
    transcript = client.audio.transcriptions.create(model="whisper-1", file=audio_value)
    final_prompt = transcript.text
    st.success(f"🗣️ 语音识别结果：{final_prompt}")
elif run_cmd and text_command:
    final_prompt = text_command

if final_prompt:
    if not api_key:
        st.warning("⚠️ 请先在左侧边栏填入 OpenAI API Key 才能启用 AI 自动执行功能。")
    else:
        client = OpenAI(api_key=api_key)
        sys_prompt = f"""
        你是 Magixity Trading Limited 的智能业务助手。当前库存数据：{st.session_state.inventory.to_dict(orient='records')}。
        当前客户数据：{st.session_state.crm.to_dict(orient='records')}。
        如果用户要求【新增客户】，请严格返回 JSON 格式：{{"action": "add_crm", "data": {{"客户姓名 Name": "", "电话 Phone": "", "来源 Source": "", "意向型号 Model": "", "送货地 Location": "", "状态 Status": "新询盘 New", "备注 Notes": ""}}}}
        如果用户要求【查询数据或汇报情况】，请直接用简明清晰的中文回答。
        """
        res = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": final_prompt}]
        )
        reply = res.choices[0].message.content
        if "add_crm" in reply:
            try:
                clean_json = reply[reply.find("{"):reply.rfind("}")+1]
                parsed = json.loads(clean_json)
                new_row = pd.DataFrame([parsed["data"]])
                st.session_state.crm = pd.concat([st.session_state.crm, new_row], ignore_index=True)
                st.success(f"✅ AI 已自动将客户 **{parsed['data']['客户姓名 Name']}** 录入 CRM 系统！")
            except Exception as e:
                st.info(reply)
        else:
            st.info(f"🤖 **AI 回复：**\n\n{reply}")

st.divider()

# ================= 主功能区：五大核心模块标签页 =================
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📄 英文PDF报价 & Xero导出", 
    "📦 合同库存 & 维运网船期", 
    "👥 客户跟进 (CRM)", 
    "📊 广告投放 ROI", 
    "🌐 Hostinger 官网联动"
])

# --- 模块 1：英文 PDF 报价单 + Xero CSV + 利润反算 ---
with tab1:
    st.subheader("一键生成正规英文 PDF 报价单 & Xero 导入表")
    c1, c2 = st.columns(2)
    with c1:
        cust_name = st.text_input("客户名称 (Customer Name)", "David Smith")
        cust_addr = st.text_input("送货地址 (Delivery Address)", "Orewa, Auckland")
        selected_model = st.selectbox("选择箱房型号 (Cabin Model)", st.session_state.inventory["型号 Model"])
        qty = st.number_input("数量 (Qty)", min_value=1, value=1)
        
        st.markdown("**附加配置与服务 (Add-ons)**")
        add_bath = st.checkbox("卫浴套件 Bathroom Kit (+$2,500 NZD)", value=True)
        add_install = st.checkbox("基础现场安装 Basic Installation (+$1,799 NZD)", value=True)
        delivery_fee = st.number_input("吊车/卡车运费 Delivery Fee (NZD, 不含税)", value=650)
        discount_pct = st.slider("整单折扣比例 Discount (%)", 0, 15, 5)

    with c2:
        # 自动计算价格与利润
        row_info = st.session_state.inventory[st.session_state.inventory["型号 Model"] == selected_model].iloc[0]
        unit_price_nzd = float(row_info["NZD售价 Price(NZD)"])
        unit_cost_usd = float(row_info["USD成本 Cost(USD)"])
        
        subtotal = (unit_price_nzd * qty) + (2500 if add_bath else 0) + (1799 if add_install else 0) + delivery_fee
        discount_amt = subtotal * (discount_pct / 100.0)
        net_total = subtotal - discount_amt
        gst_amt = net_total * 0.15
        grand_total = net_total + gst_amt
        deposit_50 = grand_total * 0.50

        # 老板专属毛利测算
        est_cost_nzd = (unit_cost_usd * qty * usd_to_nzd) + (1200 if add_bath else 0) + (1000 if add_install else 0) + (delivery_fee * 0.8)
        est_profit_nzd = net_total - est_cost_nzd
        margin_pct = (est_profit_nzd / net_total) * 100 if net_total > 0 else 0

        st.metric("含税总价 Grand Total (incl. GST)", f"${grand_total:,.2f} NZD", f"50% 锁单定金: ${deposit_50:,.2f} NZD")
        st.success(f"🔒 **老板内部利润预估**：不含税实收 `${net_total:,.2f}` | 预估成本 `${est_cost_nzd:,.2f}` | **预计毛利 `${est_profit_nzd:,.2f} NZD` ({margin_pct:.1f}%)**")

        # 生成 PDF 函数
        def create_pdf():
            pdf = FPDF()
            pdf.add_page()
            pdf.set_font("Arial", "B", 16)
            pdf.cell(0, 10, comp_name, ln=True)
            pdf.set_font("Arial", "", 10)
            pdf.cell(0, 6, f"{comp_addr} | Phone: {comp_phone}", ln=True)
            pdf.ln(5)
            pdf.set_font("Arial", "B", 14)
            pdf.cell(0, 10, f"QUOTATION - {datetime.now().strftime('%Y%m%d')}", ln=True)
            pdf.set_font("Arial", "", 11)
            pdf.cell(0, 7, f"Customer: {cust_name} | Delivery Site: {cust_addr}", ln=True)
            pdf.ln(5)
            
            # 明细
            pdf.cell(130, 8, f"1. {selected_model} (x{qty})", border=1)
            pdf.cell(50, 8, f"${unit_price_nzd * qty:,.2f}", border=1, ln=True, align="R")
            if add_bath:
                pdf.cell(130, 8, "2. Standard Bathroom Kit", border=1)
                pdf.cell(50, 8, "$2,500.00", border=1, ln=True, align="R")
            if add_install:
                pdf.cell(130, 8, "3. Standard On-site Installation", border=1)
                pdf.cell(50, 8, "$1,799.00", border=1, ln=True, align="R")
            pdf.cell(130, 8, "4. Hiab / Truck Delivery", border=1)
            pdf.cell(50, 8, f"${delivery_fee:,.2f}", border=1, ln=True, align="R")
            if discount_pct > 0:
                pdf.cell(130, 8, f"Package Discount ({discount_pct}%)", border=1)
                pdf.cell(50, 8, f"-${discount_amt:,.2f}", border=1, ln=True, align="R")
            
            pdf.ln(4)
            pdf.cell(130, 8, "Subtotal (Excl. GST):", align="R")
            pdf.cell(50, 8, f"${net_total:,.2f}", ln=True, align="R")
            pdf.cell(130, 8, "GST (15%):", align="R")
            pdf.cell(50, 8, f"${gst_amt:,.2f}", ln=True, align="R")
            pdf.set_font("Arial", "B", 12)
            pdf.cell(130, 10, "Total Amount (NZD Incl. GST):", align="R")
            pdf.cell(50, 10, f"${grand_total:,.2f}", ln=True, align="R")
            
            pdf.ln(8)
            pdf.set_font("Arial", "I", 10)
            pdf.multi_cell(0, 6, f"Terms: A 50% deposit (${deposit_50:,.2f} NZD) is required to lock in the order and schedule delivery. Balance payable prior to dispatch.")
            return bytes(pdf.output())

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            st.download_button("📥 下载正式英文 PDF 报价单", data=create_pdf(), file_name=f"Quote_{cust_name}.pdf", mime="application/pdf")
        with col_b2:
            xero_df = pd.DataFrame([{
                "ContactName": cust_name, "InvoiceNumber": f"INV-{datetime.now().strftime('%m%d%H')}",
                "InvoiceDate": datetime.now().strftime("%Y-%m-%d"), "DueDate": datetime.now().strftime("%Y-%m-%d"),
                "Description": f"{selected_model} Package (After {discount_pct}% Discount)",
                "Quantity": 1, "UnitAmount": round(net_total, 2), "AccountCode": "200", "TaxType": "15% GST on Income"
            }])
            st.download_button("📊 导出 Xero 标准账单 CSV", data=xero_df.to_csv(index=False).encode("utf-8"), file_name=f"Xero_Import_{cust_name}.csv", mime="text/csv")

# --- 模块 2：合同库存 & 维运网货柜追踪 ---
with tab2:
    st.subheader("Silverdale 现货库存 & 国内采购合同在途追踪")
    edited_inv = st.data_editor(st.session_state.inventory, num_rows="dynamic", use_container_width=True)
    st.session_state.inventory = edited_inv
    
    st.markdown("### 🚢 维运网货柜实时动态直达")
    c_num = st.text_input("输入要查询的货柜号 / 提单号", "FFAU7196428")
    st.link_button(f"🔍 前往维运网追踪货柜 [{c_num}] 船期与靠泊状态", f"https://weiyun001.com")

# --- 模块 3：CRM 客户管理 ---
with tab3:
    st.subheader("全渠道客户询盘与 50% 定金跟进表 (支持直接双击表格修改)")
    edited_crm = st.data_editor(st.session_state.crm, num_rows="dynamic", use_container_width=True)
    st.session_state.crm = edited_crm

# --- 模块 4：广告 ROI 看板 ---
with tab4:
    st.subheader("各平台广告投入与真实成单回报率 (ROI)")
    edited_ads = st.data_editor(st.session_state.ads, num_rows="dynamic", use_container_width=True)
    st.session_state.ads = edited_ads
    total_spend = edited_ads["本月花费 Spend(NZD)"].sum()
    total_leads = edited_ads["带来询盘 Leads"].sum()
    total_deals = edited_ads["已成交 Deals"].sum()
    cpl = total_spend / total_leads if total_leads > 0 else 0
    st.info(f"📈 **本月汇总**：广告总投入 `${total_spend:,.2f} NZD` | 总有效询盘 `{total_leads}` 条 | 平均单条询盘成本 `${cpl:,.2f} NZD` | 总成交 `{total_deals}` 单")

# --- 模块 5：Hostinger 官网联动 ---
with tab5:
    st.subheader("Hostinger 官网 (magixity.co.nz) 现货公告同步器")
    st.write("在 Hostinger 网页编辑器中添加一个 **Embed Code（嵌入代码）** 模块，粘贴以下代码，即可把上方库存表里的最新现货与到港时间同步展示在官网上：")
    embed_html = f"""<div style="font-family: Arial; padding: 15px; border: 1px solid #ddd; border-radius: 8px; background: #f9f9f9;">
  <h3 style="margin-top:0;">🏗️ Magixity Silverdale Live Stock & Arrival Update</h3>
  <ul>
    <li><strong>6m x 3m Standard Cabin:</strong> {st.session_state.inventory.iloc[0]['现货数量 In Stock']} In Stock (Next Container ETA: {st.session_state.inventory.iloc[0]['预计到港 ETA']})</li>
    <li><strong>6m x 4m Standard Cabin:</strong> {st.session_state.inventory.iloc[1]['现货数量 In Stock']} In Stock</li>
    <li><strong>9.8m² Consent-Exempt Cabin:</strong> {st.session_state.inventory.iloc[3]['现货数量 In Stock']} In Stock</li>
  </ul>
  <p style="font-size: 12px; color: #666;">Last Updated: {datetime.now().strftime('%Y-%m-%d %H:%M')} NZT</p>
</div>"""
    st.code(embed_html, language="html")
