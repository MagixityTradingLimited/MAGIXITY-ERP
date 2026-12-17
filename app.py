import streamlit as st
import pandas as pd
import json
from datetime import datetime
from fpdf import FPDF
from openai import OpenAI

# ================= 页面基础配置 =================
st.set_page_config(page_title="Magixity 业务智能中台", page_icon="🏢", layout="wide")

# 初始化默认库存与标准售价数据
if "inventory" not in st.session_state:
    st.session_state.inventory = pd.DataFrame([
        {"型号 Model": "4m x 3m Standard Cabin", "现货数量 In Stock": 3, "在途数量 In Transit": 4, "货柜号 Container": "FFAU7196428", "预计到港 ETA": "2027-01-15", "USD成本 Cost(USD)": 1600, "NZD售价 Price(NZD)": 4799},
        {"型号 Model": "6m x 3m Standard Cabin", "现货数量 In Stock": 4, "在途数量 In Transit": 6, "货柜号 Container": "FFAU7196428", "预计到港 ETA": "2027-01-15", "USD成本 Cost(USD)": 2000, "NZD售价 Price(NZD)": 5999},
        {"型号 Model": "6m x 4m Standard Cabin", "现货数量 In Stock": 2, "在途数量 In Transit": 4, "货柜号 Container": "FFAU7196428", "预计到港 ETA": "2027-01-15", "USD成本 Cost(USD)": 2400, "NZD售价 Price(NZD)": 6999},
        {"型号 Model": "8m x 3m Standard Cabin", "现货数量 In Stock": 1, "在途数量 In Transit": 2, "货柜号 Container": "TGBU8823109", "预计到港 ETA": "2027-02-05", "USD成本 Cost(USD)": 3300, "NZD售价 Price(NZD)": 9999},
        {"型号 Model": "8m x 4m Standard Cabin", "现货数量 In Stock": 1, "在途数量 In Transit": 2, "货柜号 Container": "TGBU8823109", "预计到港 ETA": "2027-02-05", "USD成本 Cost(USD)": 3600, "NZD售价 Price(NZD)": 10599},
        {"型号 Model": "12m x 4m Standard Cabin", "现货数量 In Stock": 1, "在途数量 In Transit": 2, "货柜号 Container": "TGBU8823109", "预计到港 ETA": "2027-02-05", "USD成本 Cost(USD)": 4500, "NZD售价 Price(NZD)": 12999},
    ])

if "crm" not in st.session_state:
    st.session_state.crm = pd.DataFrame([
        {"客户姓名 Name": "Dave Mount", "电话 Phone": "", "来源 Source": "Trade Me / Email", "意向型号 Model": "6m x 3m Standard Cabin", "送货地 Location": "Cromwell (Depot)", "状态 Status": "待发正式报价 Quote Pending", "备注 Notes": "只保留外墙装饰板+推拉门+2窗，运费$3500"},
        {"客户姓名 Name": "David Smith", "电话 Phone": "021-123-4567", "来源 Source": "Trade Me", "意向型号 Model": "6m x 3m Standard Cabin", "送货地 Location": "Orewa", "状态 Status": "已发报价 Quoted", "备注 Notes": "需加装卫浴包，考虑5%折扣"},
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

final_prompt = ""
if audio_value and api_key:
    client = OpenAI(api_key=api_key)
    transcript = client.audio.transcriptions.create(model="whisper-1", file=audio_value)
    final_prompt = transcript.text
    st.success(f"🗣️ 语音识别结果：{final_prompt}")
elif run_cmd and text_command:
    final_prompt = text_command

if final_prompt:
    if not api_key or not api_key.startswith("sk-"):
        st.warning("⚠️ 请先在左侧边栏填入有效的 OpenAI API Key（以 sk- 开头）才能启用 AI 自动执行功能。")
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
            except Exception:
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

# --- 模块 1：英文 PDF 报价单 + Xero CSV + 全套Excel价格表 ---
with tab1:
    st.subheader("一键生成正规英文 PDF 报价单 & Xero 导入表")
    c1, c2 = st.columns([1.2, 1])
    
    with c1:
        st.markdown("#### 1. 客户与基础箱房 (Standard Cabins)")
        cust_name = st.text_input("客户名称 (Customer Name)", "Dave Mount")
        cust_addr = st.text_input("送货地址 (Delivery Address)", "Cromwell, Central Otago (Mainfreight Depot)")
        
        col_m, col_q = st.columns([3, 1])
        with col_m:
            selected_model = st.selectbox("选择箱房型号 (Cabin Model)", st.session_state.inventory["型号 Model"], index=1)
        with col_q:
            qty = st.number_input("数量 (Qty)", min_value=1, value=1)

        # 提取尺寸前缀用于自动匹配安装费和屋顶价格
        size_prefix = selected_model.split(" Standard")[0]

        st.markdown("#### 2. 玻璃幕墙升级 (Curtain Wall Options)")
        curtain_walls = {
            "None (无玻璃幕墙)": 0,
            "3m Curtain Wall (Includes 1 Window) - $1,899": 1899,
            "4m Curtain Wall (Includes 1 Opening Glass Double Door) - $2,899": 2899,
            "6m Curtain Wall (Includes 1 Double Door & 2 Windows) - $4,899": 4899,
            "8m Curtain Wall (Includes 1 Opening Glass Double Door) - $6,899": 6899,
            "12m Curtain Wall (Includes 2 Double Doors & 3 Windows) - $8,599": 8599,
            "6m Curtain Wall (Frameless Glass) - $3,499": 3499
        }
        selected_cw = st.selectbox("选择玻璃幕墙 (Curtain Wall)", list(curtain_walls.keys()))
        cw_price = curtain_walls[selected_cw]

        st.markdown("#### 3. 玻璃门升级 (Glass Sliding & Opening Doors)")
        col_d1, col_d2, col_d3 = st.columns(3)
        with col_d1:
            qty_single_door = st.number_input("单开门 Single ($999)", min_value=0, value=0)
        with col_d2:
            qty_double_door = st.number_input("双开门 Double ($1,499)", min_value=0, value=0)
        with col_d3:
            qty_sliding_door = st.number_input("推拉门 Sliding ($1,499)", min_value=0, value=0)

        st.markdown("#### 4. 内外装饰板与地板 (Per Square Metre)")
        col_l1, col_l2 = st.columns(2)
        with col_l1:
            sqm_ceiling = st.number_input("天花装饰板 Interior Ceiling ($30/m²)", min_value=0.0, value=0.0, step=1.0)
            sqm_int_wall = st.number_input("内墙装饰板 Interior Wall ($30/m²)", min_value=0.0, value=0.0, step=1.0)
        with col_l2:
            sqm_ext_wall = st.number_input("外墙装饰板 Exterior Wall ($30/m²)", min_value=0.0, value=0.0, step=1.0)
            sqm_spc = st.number_input("石塑地板 SPC Flooring ($35/m²)", min_value=0.0, value=0.0, step=1.0)

        st.markdown("#### 5. 屋顶升级与安装水电服务 (Roofing & Services)")
        single_slope_prices = {"4m x 3m": 2499, "6m x 3m": 2999, "6m x 4m": 3499, "8m x 3m": 5499, "8m x 4m": 6499, "12m x 4m": 0}
        double_slope_prices = {"4m x 3m": 4499, "6m x 3m": 6499, "6m x 4m": 7499, "8m x 3m": 8999, "8m x 4m": 10999, "12m x 4m": 12999}
        install_prices = {"4m x 3m": 1799, "6m x 3m": 1899, "6m x 4m": 2099, "8m x 3m": 2199, "8m x 4m": 2499, "12m x 4m": 2799}

        s_roof_fee = single_slope_prices.get(size_prefix, 0)
        d_roof_fee = double_slope_prices.get(size_prefix, 0)
        inst_fee = install_prices.get(size_prefix, 1899)

        roof_options = {
            "Standard Flat Roof (Included - $0)": 0,
            f"Single-Slope Roof ({size_prefix}) - +${s_roof_fee:,}": s_roof_fee,
            f"Double-Slope Roof ({size_prefix}) - +${d_roof_fee:,}": d_roof_fee
        }
        selected_roof = st.selectbox("屋顶类型 (Roofing Upgrade)", list(roof_options.keys()))
        roof_price = roof_options[selected_roof]

        add_install = st.checkbox(f"现场专业安装 Professional Installation ({size_prefix}: +${inst_fee:,} NZD)", value=False)
        add_bath = st.checkbox("卫浴套件 Bathroom Setup (Shower, Basin, Toilet, Light, Power: +$2,800 NZD)", value=False)
        add_elec = st.checkbox("电路套件 Electrical Kit (1 Light, 3 Power Points, Switch Box, Caravan Plug: +$1,999 NZD)", value=False)

        st.markdown("#### 6. 运费、自定义项与折扣")
        col_c1, col_c2 = st.columns([2, 1])
        with col_c1:
            custom_item_name = st.text_input("自定义附加项名称 (如: 2x Double Glazed Windows)", "")
        with col_c2:
            custom_item_price = st.number_input("自定义项不含税金额 (NZD)", value=0.0, step=10.0)

        delivery_fee = st.number_input("吊车/卡车运费 Delivery Fee (NZD, 不含税)", value=3500.0, step=50.0)
        
        col_d_pct, col_dep = st.columns(2)
        with col_d_pct:
            discount_pct = st.slider("整单折扣比例 Discount (%)", 0, 20, 0)
        with col_dep:
            deposit_pct = st.radio("锁单定金比例", [50, 100], index=0, horizontal=True)

    with c2:
        # 自动汇总所有明细行（用于展示、PDF和Xero CSV）
        row_info = st.session_state.inventory[st.session_state.inventory["型号 Model"] == selected_model].iloc[0]
        unit_price_nzd = float(row_info["NZD售价 Price(NZD)"])
        unit_cost_usd = float(row_info["USD成本 Cost(USD)"])

        line_items = [
            {"desc": f"{selected_model} (Standard Flat Roof)", "qty": qty, "unit": unit_price_nzd, "total": unit_price_nzd * qty}
        ]
        if cw_price > 0:
            line_items.append({"desc": selected_cw.split(" - $")[0], "qty": 1, "unit": cw_price, "total": cw_price})
        if qty_single_door > 0:
            line_items.append({"desc": "Glass Door - Single Opening", "qty": qty_single_door, "unit": 999, "total": 999 * qty_single_door})
        if qty_double_door > 0:
            line_items.append({"desc": "Glass Door - Double Opening", "qty": qty_double_door, "unit": 1499, "total": 1499 * qty_double_door})
        if qty_sliding_door > 0:
            line_items.append({"desc": "Glass Door - Sliding Door", "qty": qty_sliding_door, "unit": 1499, "total": 1499 * qty_sliding_door})
        if sqm_ceiling > 0:
            line_items.append({"desc": f"Interior Ceiling Lining ({sqm_ceiling} sqm)", "qty": sqm_ceiling, "unit": 30, "total": 30 * sqm_ceiling})
        if sqm_int_wall > 0:
            line_items.append({"desc": f"Interior Wall Lining / Wainscoting ({sqm_int_wall} sqm)", "qty": sqm_int_wall, "unit": 30, "total": 30 * sqm_int_wall})
        if sqm_ext_wall > 0:
            line_items.append({"desc": f"Exterior Wall Lining / Wainscoting ({sqm_ext_wall} sqm)", "qty": sqm_ext_wall, "unit": 30, "total": 30 * sqm_ext_wall})
        if sqm_spc > 0:
            line_items.append({"desc": f"SPC Flooring Upgrade ({sqm_spc} sqm)", "qty": sqm_spc, "unit": 35, "total": 35 * sqm_spc})
        if roof_price > 0:
            line_items.append({"desc": selected_roof.split(" - +$")[0], "qty": 1, "unit": roof_price, "total": roof_price})
        if add_install:
            line_items.append({"desc": f"Professional On-Site Installation ({size_prefix})", "qty": 1, "unit": inst_fee, "total": inst_fee})
        if add_bath:
            line_items.append({"desc": "Bathroom Setup (Shower, Basin, Toilet, Light, Power)", "qty": 1, "unit": 2800, "total": 2800})
        if add_elec:
            line_items.append({"desc": "Electrical Kit (Light, 3 Power Points, Switch Box, Caravan Plug)", "qty": 1, "unit": 1999, "total": 1999})
        if custom_item_name.strip() and custom_item_price != 0:
            line_items.append({"desc": custom_item_name.strip(), "qty": 1, "unit": custom_item_price, "total": custom_item_price})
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

        # 老板专属毛利测算
        est_cost_nzd = (unit_cost_usd * qty * usd_to_nzd) + ((subtotal - unit_price_nzd * qty) * 0.55)
        est_profit_nzd = net_total - est_cost_nzd
        margin_pct = (est_profit_nzd / net_total) * 100 if net_total > 0 else 0

        st.metric("含税总价 Grand Total (incl. GST)", f"${grand_total:,.2f} NZD", f"{deposit_pct}% 锁单定金: ${deposit_amt:,.2f} NZD")
        st.success(f"🔒 **老板内部利润预估**：不含税实收 `${net_total:,.2f}` | 预估成本 `${est_cost_nzd:,.2f}` | **预计毛利 `${est_profit_nzd:,.2f} NZD` ({margin_pct:.1f}%)**")

        # 实时明细预览表
        st.markdown("**📋 当前报价明细预览 (不含税 NZD)：**")
        preview_df = pd.DataFrame([{"项目 Description": i["desc"], "数量 Qty": i["qty"], "金额 Amount": f"${i['total']:,.2f}"} for i in line_items])
        st.dataframe(preview_df, use_container_width=True, hide_index=True)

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
            pdf.cell(0, 7, f"Customer: {cust_name}", ln=True)
            pdf.cell(0, 7, f"Delivery Site: {cust_addr}", ln=True)
            pdf.ln(5)
            
            pdf.set_font("Arial", "B", 10)
            pdf.cell(125, 8, "Description", border=1)
            pdf.cell(20, 8, "Qty", border=1, align="C")
            pdf.cell(45, 8, "Amount (NZD)", border=1, ln=True, align="R")
            
            pdf.set_font("Arial", "", 10)
            for idx, item in enumerate(line_items, 1):
                safe_desc = f"{idx}. {item['desc']}".encode("latin-1", "replace").decode("latin-1")
                pdf.cell(125, 8, safe_desc[:62], border=1)
                pdf.cell(20, 8, f"{item['qty']:g}", border=1, align="C")
                pdf.cell(45, 8, f"${item['total']:,.2f}", border=1, ln=True, align="R")
            
            pdf.ln(4)
            pdf.cell(145, 8, "Subtotal (Excl. GST):", align="R")
            pdf.cell(45, 8, f"${net_total:,.2f}", ln=True, align="R")
            pdf.cell(145, 8, "GST (15%):", align="R")
            pdf.cell(45, 8, f"${gst_amt:,.2f}", ln=True, align="R")
            pdf.set_font("Arial", "B", 12)
            pdf.cell(145, 10, "Total Amount (NZD Incl. GST):", align="R")
            pdf.cell(45, 10, f"${grand_total:,.2f}", ln=True, align="R")
            
            pdf.ln(6)
            pdf.set_font("Arial", "I", 10)
            if deposit_pct == 100:
                terms_text = f"Terms: 100% deposit (${deposit_amt:,.2f} NZD) is required to lock in the order and arrange freight dispatch."
            else:
                terms_text = f"Terms: A 50% deposit (${deposit_amt:,.2f} NZD) is required to lock in the order and schedule delivery. Balance payable prior to dispatch."
            pdf.multi_cell(0, 6, terms_text)
            return bytes(pdf.output())

        # 生成逐行对应的 Xero 标准账单 CSV
        inv_num = f"QU-{datetime.now().strftime('%m%d%H')}"
        today_str = datetime.now().strftime("%Y-%m-%d")
        xero_rows = []
        for item in line_items:
            xero_rows.append({
                "ContactName": cust_name,
                "InvoiceNumber": inv_num,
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
            st.download_button("📥 下载正式英文 PDF 报价单", data=create_pdf(), file_name=f"Quote_{cust_name}.pdf", mime="application/pdf")
        with col_b2:
            st.download_button("📊 导出 Xero 逐行标准 CSV", data=xero_df.to_csv(index=False).encode("utf-8"), file_name=f"Xero_Import_{cust_name}.csv", mime="text/csv")

# --- 模块 2：合同库存 & 维运网货柜追踪 ---
with tab2:
    st.subheader("Silverdale 现货库存 & 国内采购合同在途追踪")
    edited_inv = st.data_editor(st.session_state.inventory, num_rows="dynamic", use_container_width=True)
    st.session_state.inventory = edited_inv
    
    st.markdown("### 🚢 维运网货柜实时动态直达")
    c_num = st.text_input("输入要查询的货柜号 / 提单号", "FFAU7196428")
    st.link_button(f"🔍 前往维运网追踪货柜 [{c_num}] 船期与靠泊状态", "https://weiyun001.com")

# --- 模块 3：CRM 客户管理 ---
with tab3:
    st.subheader("全渠道客户询盘与定金跟进表 (支持直接双击表格修改)")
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
    <li><strong>4m x 3m Standard Cabin:</strong> {st.session_state.inventory.iloc[0]['现货数量 In Stock']} In Stock</li>
    <li><strong>6m x 3m Standard Cabin:</strong> {st.session_state.inventory.iloc[1]['现货数量 In Stock']} In Stock (Next Container ETA: {st.session_state.inventory.iloc[1]['预计到港 ETA']})</li>
    <li><strong>6m x 4m Standard Cabin:</strong> {st.session_state.inventory.iloc[2]['现货数量 In Stock']} In Stock</li>
  </ul>
  <p style="font-size: 12px; color: #666;">Last Updated: {datetime.now().strftime('%Y-%m-%d %H:%M')} NZT</p>
</div>"""
    st.code(embed_html, language="html")
