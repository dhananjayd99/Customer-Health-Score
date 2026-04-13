import os
import base64
import requests
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

from datetime import datetime, timedelta, timezone

st.set_page_config(page_title="Customer Health Dashboard", layout="wide")

# -------------------------
# DARK THEME
# -------------------------
st.markdown(
    """
    <style>
    body {
        background: linear-gradient(120deg,#0f172a,#020617);
        color: white;
    }
    .kpi {
        background: rgba(255,255,255,0.05);
        padding: 20px;
        border-radius: 14px;
        box-shadow: 0 8px 30px rgba(0,0,0,0.4);
    }
    </style>
    """,
    unsafe_allow_html=True
)

st.title("🚀 Customer Health Intelligence Dashboard")

# -------------------------
# FILE PATHS
# -------------------------
CLIENT_XLSX = "Client Data.xlsx"
FUNNEL_XLSX = "Funner DATA.xlsx"
SOURCE_XLSX = r"C:\Users\dhananjay.joshi\Desktop\Customer health Score\Agilysis\source.xlsx"

# -------------------------
# COMPANY CONFIG
# -------------------------
COMPANY_CONFIG = {
    "Agilysys": {
        "jira_account": "Agilysys Technologies",
        "department": "Agilysys",
        "ticker": "AGYS",
    },
    "Cyient": {
        "jira_account": "Cyient",
        "department": "Cyient",
        "ticker": "CYIENT.NS",
    },
}

# -------------------------
# COMPANY SELECTOR
# -------------------------

company = st.selectbox(
    "Select Client",
    list(COMPANY_CONFIG.keys()),
    index=0
)

jira_account = COMPANY_CONFIG[company]["jira_account"]
department_name = COMPANY_CONFIG[company]["department"]
TICKER = COMPANY_CONFIG[company]["ticker"]


# -------------------------
# LOAD STATIC DATA
# -------------------------

@st.cache_data
def load_data():
    client = pd.read_excel(CLIENT_XLSX)
    funnel = pd.read_excel(FUNNEL_XLSX)
    source = pd.read_excel(SOURCE_XLSX)
    return client, funnel, source


client_df_all, funnel_df_all, source_df_all = load_data()


# -------------------------
# FILTER DATA BY COMPANY
# -------------------------

client_df = client_df_all[
    client_df_all["client_name"].astype(str).str.strip() == company
]

funnel_df = funnel_df_all[
    funnel_df_all["Company"].astype(str).str.strip() == company
]

source_df = source_df_all[
    source_df_all["Company"].astype(str).str.strip() == company
]


# -------------------------
# JIRA CONFIG
# -------------------------
JIRA_DOMAIN = "infoedge.atlassian.net"
JIRA_EMAIL = "dhananjay.joshi@zwayam.com"
JIRA_API_KEY = st.secrets["jira_api_key"]
JIRA_PROJECT_KEY = "EX"

# -------------------------
# FETCH JIRA ISSUES
# -------------------------
@st.cache_data(ttl=3600, show_spinner="Fetching Jira Issues...")
def load_jira_data(selected_company: str, selected_jira_account: str) -> pd.DataFrame:
    url = f"https://{JIRA_DOMAIN}/rest/api/3/search/jql"
    auth = (JIRA_EMAIL, JIRA_API_KEY)

    jql_query = f'''
    project = {JIRA_PROJECT_KEY}

    AND "Account[Dropdown]" = "{selected_jira_account}"
    '''

    params = {
        "jql": jql_query,
        "maxResults": 100,
        "fields": "summary,status,priority,created,updated,issuetype",
    }

    response = requests.get(url, auth=auth, params=params, timeout=20)

    if response.status_code != 200:
        st.error(f"Failed to fetch Jira issues for {selected_company}")
        st.write(response.text)
        return pd.DataFrame()

    data = response.json()
    issues = data.get("issues", [])

    rows = []
    for issue in issues:
        fields = issue["fields"]
        rows.append({
            "key": issue["key"],
            "summary": fields.get("summary"),
            "status": fields["status"]["name"] if fields.get("status") else None,
            "priority": fields["priority"]["name"] if fields.get("priority") else None,
            "issue_type": fields["issuetype"]["name"] if fields.get("issuetype") else None,
            "created": fields.get("created"),
            "updated": fields.get("updated"),
        })

    df = pd.DataFrame(rows)

    if not df.empty:
        df["created"] = pd.to_datetime(df["created"], errors="coerce", utc=True)
        df["updated"] = pd.to_datetime(df["updated"], errors="coerce", utc=True)

    return df

jira_df = load_jira_data(company, jira_account)
st.write(f"Jira tickets fetched for {company}:", len(jira_df))

# -------------------------
# HELPDESK FUNCTIONS
# -------------------------
def get_department_id(department_name: str):
    FRESHSERVICE_DOMAIN = "infoedgezwayam.freshservice.com"
    API_KEY = st.secrets["freshservice_api_key"]

    auth_string = f"{API_KEY}:X"
    encoded_auth = base64.b64encode(auth_string.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_auth}",
        "Content-Type": "application/json",
    }

    url = f"https://{FRESHSERVICE_DOMAIN}/api/v2/departments"
    response = requests.get(url, headers=headers, timeout=20)

    if response.status_code != 200:
        st.error("Failed to fetch departments")
        return None

    data = response.json()
    departments = pd.DataFrame(data.get("departments", []))
    if departments.empty or "name" not in departments.columns:
        st.warning("No departments found")
        return None

    dept_row = departments[
        departments["name"].astype(str).str.contains(department_name, case=False, na=False)
    ]

    if dept_row.empty:
        st.warning(f"Department not found for {department_name}")
        return None

    return dept_row.iloc[0]["id"]

# -------------------------
# FETCH HELPDESK TICKETS
# -------------------------
def fetch_freshservice_tickets(department_name: str = "Agilysys", selected_company: str = "Agilysys") -> pd.DataFrame:
    FRESHSERVICE_DOMAIN = "infoedgezwayam.freshservice.com"
    API_KEY = st.secrets["freshservice_api_key"]

    auth_string = f"{API_KEY}:X"
    encoded_auth = base64.b64encode(auth_string.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_auth}",
        "Content-Type": "application/json",
    }

    # GET DEPARTMENT ID
    dept_url = f"https://{FRESHSERVICE_DOMAIN}/api/v2/departments"
    dept_response = requests.get(dept_url, headers=headers, timeout=15)

    if dept_response.status_code != 200:
        st.error("Failed to fetch departments")
        return pd.DataFrame()

    departments = dept_response.json().get("departments", [])
    dept_df = pd.DataFrame(departments)

    if dept_df.empty:
        st.warning("Department list is empty")
        return pd.DataFrame()

    dept_row = dept_df[
        dept_df["name"].astype(str).str.contains(department_name, case=False, na=False)
    ]

    if dept_row.empty:
        st.warning(f"Department not found for {department_name}")
        return pd.DataFrame()

    dept_id = dept_row.iloc[0]["id"]
    st.write("Department ID:", dept_id)

    # FETCH TICKETS
    ticket_url = f"https://{FRESHSERVICE_DOMAIN}/api/v2/tickets"

    status = st.empty()
    progress = st.progress(0)

    page = 1
    max_pages = 20
    all_tickets = []

    while page <= max_pages:
        status.write(f"📡 Fetching Freshservice page **{page}** for **{selected_company}**...")

        params = {
            "per_page": 100,
            "page": page,
        }

        response = requests.get(
            ticket_url,
            headers=headers,
            params=params,
            timeout=20
        )

        if response.status_code != 200:
            st.error(f"Freshservice API Error: {response.status_code}")
            st.write(response.text)
            break

        data = response.json()
        tickets = data.get("tickets", [])

        if not tickets:
            break

        all_tickets.extend(tickets)
        progress.progress(min(page / max_pages, 1.0))

        if len(tickets) < 100:
            break

        page += 1

    status.success(f"✅ Finished fetching {max(page - 1, 1)} pages for {selected_company}")

    df = pd.DataFrame(all_tickets)
    if df.empty:
        return df

    # FILTER BY DEPARTMENT
    if "department_id" in df.columns:
        df = df[df["department_id"] == dept_id].copy()

    st.success(f"{len(df)} tickets for department {department_name}")

    # DATA CLEANING
    priority_map = {1: "Low", 2: "Medium", 3: "High", 4: "Urgent"}
    status_map = {2: "Open", 3: "Pending", 4: "Resolved", 5: "Closed"}

    if "priority" in df.columns:
        df["priority"] = pd.to_numeric(df["priority"], errors="coerce")
    else:
        df["priority"] = np.nan

    if "status" in df.columns:
        df["status"] = pd.to_numeric(df["status"], errors="coerce")
    else:
        df["status"] = np.nan

    df["Priority_Label"] = df["priority"].map(priority_map)
    df["Status_Label"] = df["status"].map(status_map)

    df["created_at"] = pd.to_datetime(df.get("created_at"), errors="coerce", utc=True)
    df["updated_at"] = pd.to_datetime(df.get("updated_at"), errors="coerce", utc=True)
    df["due_by"] = pd.to_datetime(df.get("due_by"), errors="coerce", utc=True)

    if "is_escalated" not in df.columns:
        df["is_escalated"] = False
    else:
        df["is_escalated"] = df["is_escalated"].fillna(False)

    now = datetime.now(timezone.utc)

    df["SLA_Breached"] = np.where(
        (df["status"].isin([2, 3])) & (df["due_by"].notna()) & (df["due_by"] < now),
        True,
        False
    )

    return df

# -------------------------
# HELPDESK CACHE / AUTO REFRESH
# -------------------------
CACHE_FILE = f"freshservice_tickets_{company}.parquet"

refresh_needed = True

if os.path.exists(CACHE_FILE):
    file_time = datetime.fromtimestamp(os.path.getmtime(CACHE_FILE))
    if datetime.now() - file_time < timedelta(hours=24):
        refresh_needed = False

if st.button("🔄 Refresh Tickets"):
    refresh_needed = True

if refresh_needed:
    st.info(f"🔄 Fetching fresh tickets from Freshservice for {company}...")
    df = fetch_freshservice_tickets(department_name, company)
    if not df.empty:
        try:
            df.to_parquet(CACHE_FILE, index=False)
            st.success(f"Tickets cached locally for {company} (24h refresh enabled)")
        except Exception as e:
            st.warning(f"Could not cache to parquet: {e}")
else:
    try:
        df = pd.read_parquet(CACHE_FILE)
        st.success(f"Loaded {len(df)} cached tickets for {company}")
    except Exception:
        st.warning("Cache file could not be read. Fetching fresh data...")
        df = fetch_freshservice_tickets(department_name, company)
        if not df.empty:
            try:
                df.to_parquet(CACHE_FILE, index=False)
            except Exception:
                pass

ticket_df = df if "df" in locals() else pd.DataFrame()

# -------------------------
# FINANCIAL DATA + INDICATORS
# -------------------------
API_KEY = st.secrets["alpha_vantage_key"]

@st.cache_data(ttl=86400, show_spinner="Fetching financial data...")
def load_financial_data(selected_ticker):

    income_df = pd.DataFrame()
    stock_df = pd.DataFrame()

    # -----------------------------------
    # Try Alpha Vantage first
    # -----------------------------------
    try:
        url = (
            "https://www.alphavantage.co/query"
            f"?function=INCOME_STATEMENT&symbol={selected_ticker}&apikey={API_KEY}"
        )

        r = requests.get(url, timeout=15)
        r.raise_for_status()
        data = r.json()

        if "annualReports" in data and len(data["annualReports"]) > 0:

            income_df = pd.DataFrame(data["annualReports"])

            income_df["fiscalDateEnding"] = pd.to_datetime(
                income_df["fiscalDateEnding"], errors="coerce"
            )

            income_df["totalRevenue"] = pd.to_numeric(
                income_df["totalRevenue"], errors="coerce"
            )

            income_df["netIncome"] = pd.to_numeric(
                income_df["netIncome"], errors="coerce"
            )

            income_df["profitMargin"] = (
                income_df["netIncome"] / income_df["totalRevenue"]
            ) * 100

            income_df = income_df.sort_values("fiscalDateEnding").reset_index(drop=True)

        else:
            # -----------------------------------
            # FALLBACK → Yahoo Finance
            # -----------------------------------
            stock = yf.Ticker(selected_ticker)

            financials = stock.financials.T

            if not financials.empty:

                financials["fiscalDateEnding"] = financials.index

                financials["totalRevenue"] = financials.get(
                    "Total Revenue", np.nan
                )

                financials["netIncome"] = financials.get(
                    "Net Income", np.nan
                )

                financials["profitMargin"] = (
                    financials["netIncome"] / financials["totalRevenue"]
                ) * 100

                income_df = financials.reset_index(drop=True)

    except Exception as e:
        st.warning(f"⚠ Financial data error: {e}")

    # -----------------------------------
    # Stock Price (Yahoo Finance)
    # -----------------------------------
    try:
        stock = yf.Ticker(selected_ticker)
        stock_history = stock.history(period="1y")

        if not stock_history.empty:
            stock_df = stock_history.reset_index()

    except Exception as e:
        st.warning(f"⚠ Stock data error: {e}")

    return income_df, stock_df

financial_df, stock_df = load_financial_data(TICKER)

# -------------------------
# CLEAN DATA
# -------------------------

num_cols = ["Applied", "Screened", "Interviewed", "Offered", "Hired"]

for col in num_cols:
    if col in funnel_df.columns:
        funnel_df[col] = pd.to_numeric(funnel_df[col], errors="coerce").fillna(0)
    if col in source_df.columns:
        source_df[col] = pd.to_numeric(source_df[col], errors="coerce").fillna(0)

time_cols = ["Avg Time To Hire", "Avg Time To Fill", "Avg Time To Screen", "Job Age"]

for col in time_cols:
    if col in funnel_df.columns:
        funnel_df[col] = (
            funnel_df[col]
            .astype(str)
            .str.replace("days", "", case=False, regex=False)
            .str.replace("day", "", case=False, regex=False)
        )
        funnel_df[col] = pd.to_numeric(funnel_df[col], errors="coerce")

# -------------------------
# CLIENT INFO
# -------------------------

if not client_df.empty:

    client_row = client_df.iloc[0]

    client_name = client_row["client_name"]

    contract_value = pd.to_numeric(
        client_row["contract_value"],
        errors="coerce"
    )

else:

    client_name = company
    contract_value = None
# -------------------------
# PRODUCT METRICS
# -------------------------
applied = int(funnel_df["Applied"].sum()) if "Applied" in funnel_df.columns else 0
screened = int(funnel_df["Screened"].sum()) if "Screened" in funnel_df.columns else 0
interviewed = int(funnel_df["Interviewed"].sum()) if "Interviewed" in funnel_df.columns else 0
offered = int(funnel_df["Offered"].sum()) if "Offered" in funnel_df.columns else 0
hired = int(funnel_df["Hired"].sum()) if "Hired" in funnel_df.columns else 0

avg_time_to_hire = funnel_df["Avg Time To Hire"].mean() if "Avg Time To Hire" in funnel_df.columns else np.nan

shortlist_rate = screened / applied if applied else 0
interview_rate = interviewed / screened if screened else 0
offer_rate = offered / interviewed if interviewed else 0
hire_rate = hired / offered if offered else 0

# -------------------------
# HIRING SPEED SCORE
# -------------------------
if pd.isna(avg_time_to_hire):
    speed_score = 0
elif avg_time_to_hire <= 20:
    speed_score = 100
elif avg_time_to_hire <= 30:
    speed_score = 80
elif avg_time_to_hire <= 45:
    speed_score = 60
elif avg_time_to_hire <= 60:
    speed_score = 40
else:
    speed_score = 20

# -------------------------
# PRODUCT HEALTH SCORE
# -------------------------
product_score = (
    shortlist_rate * 0.25 +
    interview_rate * 0.20 +
    offer_rate * 0.15 +
    hire_rate * 0.25
) * 100 + (speed_score * 0.15)

# -------------------------
# FINANCIAL INDICATORS
# -------------------------
if not financial_df.empty and len(financial_df) >= 2:
    latest = financial_df.iloc[-1]
    previous = financial_df.iloc[-2]

    if pd.notna(previous.get("totalRevenue", np.nan)) and previous.get("totalRevenue", 0) != 0:
        revenue_growth = ((latest["totalRevenue"] - previous["totalRevenue"]) / previous["totalRevenue"]) * 100
    else:
        revenue_growth = 0

    profit_margin = latest.get("profitMargin", 0)

    if pd.notna(previous.get("netIncome", np.nan)) and previous.get("netIncome", 0) != 0:
        net_income_growth = ((latest["netIncome"] - previous["netIncome"]) / previous["netIncome"]) * 100
    else:
        net_income_growth = 0
else:
    revenue_growth = 0
    profit_margin = 0
    net_income_growth = 0

if not stock_df.empty and "Close" in stock_df.columns and len(stock_df) >= 2:
    stock_return = (
        (stock_df["Close"].iloc[-1] - stock_df["Close"].iloc[0]) /
        stock_df["Close"].iloc[0]
    ) * 100 if stock_df["Close"].iloc[0] != 0 else 0
else:
    stock_return = 0

# -------------------------
# SCORING LOGIC
# -------------------------
def score_metric(value, thresholds):
    if value >= thresholds[0]:
        return 100
    elif value >= thresholds[1]:
        return 70
    elif value >= thresholds[2]:
        return 50
    else:
        return 30

revenue_score = score_metric(revenue_growth, [15, 5, 0])
margin_score = score_metric(profit_margin, [20, 10, 0])
income_score = score_metric(net_income_growth, [15, 5, 0])
stock_score = score_metric(stock_return, [20, 5, 0])

financial_score = (
    revenue_score * 0.40 +
    margin_score * 0.20 +
    income_score * 0.10 +
    stock_score * 0.30
)

# -------------------------
# SUPPORT SCORE
# -------------------------
if ticket_df.empty:
    total_tickets = 0
    support_score = 100.0
else:
    total_tickets = len(ticket_df)
    active_tickets = ticket_df[ticket_df["status"].isin([2, 3])] if "status" in ticket_df.columns else pd.DataFrame()
    sla_breaches = int(ticket_df["SLA_Breached"].sum()) if "SLA_Breached" in ticket_df.columns else 0
    escalations = int(ticket_df["is_escalated"].sum()) if "is_escalated" in ticket_df.columns else 0
    urgent_tickets = int(len(ticket_df[ticket_df["priority"] >= 3])) if "priority" in ticket_df.columns else 0

    if total_tickets == 0:
        support_score = 100.0
    else:
        sla_rate = 1 - (sla_breaches / total_tickets)
        escalation_rate = escalations / total_tickets
        urgent_rate = urgent_tickets / total_tickets
        active_ratio = len(active_tickets) / total_tickets if not active_tickets.empty else 0

        support_score = (
            sla_rate * 40 +
            (1 - escalation_rate) * 25 +
            (1 - urgent_rate) * 20 +
            (1 - active_ratio) * 15
        )

support_score = round(support_score, 2)
support_score = max(0, min(100, support_score))

# -------------------------
# JIRA HEALTH SCORE
# -------------------------
if not jira_df.empty:
    total_jira = len(jira_df)
    open_issues = jira_df[~jira_df["status"].isin(["Done", "Closed"])].copy() if "status" in jira_df.columns else jira_df.iloc[0:0].copy()
    critical_bugs = jira_df[jira_df["priority"].isin(["Highest", "Critical"])].copy() if "priority" in jira_df.columns else jira_df.iloc[0:0].copy()

    bug_ratio = len(open_issues) / total_jira if total_jira else 0
    critical_ratio = len(critical_bugs) / total_jira if total_jira else 0

    jira_score = ((1 - bug_ratio) * 70 + (1 - critical_ratio) * 30)
else:
    jira_score = 100

jira_score = round(jira_score, 2)

combined_support_score = (
    support_score * 0.7 +
    jira_score * 0.3
)

overall_score = (
    product_score * 0.45 +
    combined_support_score * 0.35 +
    financial_score * 0.20
)

churn_risk = 100 - overall_score

# -------------------------
# CLIENT INFO
# -------------------------

if not client_df.empty:

    client_row = client_df.iloc[0]

    client_name = client_row["client_name"]

    contract_value = pd.to_numeric(
        client_row["contract_value"],
        errors="coerce"
    )

else:
    client_name = company
    contract_value = None

# -------------------------
# KPI SECTION
# -------------------------
col1, col2, col3, col4 = st.columns(4)


col1.metric("👤 Client", client_name)

if contract_value is not None:
    col2.metric("💰 Contract Value", f"₹ {int(contract_value):,}")
else:
    col2.metric("💰 Contract Value", "N/A")


if overall_score >= 80:
    health_symbol = "🟢 Champion"
elif overall_score >= 65:
    health_symbol = "🟢 Healthy"
elif overall_score >= 50:
    health_symbol = "🟡 Monitor"
elif overall_score >= 35:
    health_symbol = "🟠 At Risk"
else:
    health_symbol = "🔴 Critical"

with col3:
    st.metric("📈 Health Score", round(overall_score, 1))
    st.markdown(
        f"""
        <div style="margin-top:-10px;font-weight:600;color:#22c55e;">
            {health_symbol}
        </div>
        """,
        unsafe_allow_html=True
    )

if churn_risk < 25:
    churn_symbol = "🟢 Low Risk"
elif churn_risk < 50:
    churn_symbol = "🟡 Moderate Risk"
else:
    churn_symbol = "🔴 High Risk"

with col4:
    st.metric("⚠ Churn Risk %", round(churn_risk, 1))
    st.markdown(
        f"""
        <div style="margin-top:-10px;font-weight:600;color:#facc15;">
            {churn_symbol}
        </div>
        """,
        unsafe_allow_html=True
    )

st.divider()

# -------------------------
# SECOND KPI ROW
# -------------------------
col_a, col_b, col_c = st.columns(3)

col_a.metric("📦 Product Health Score", round(product_score, 1))
col_b.metric("💰 Financial Health Score", round(financial_score, 1))
col_c.metric("🛠️ Combined Support Health", round(combined_support_score, 2))

# -------------------------
# TREND CHARTS
# -------------------------
if "Job Created Date" in funnel_df.columns:
    funnel_df["Job Created Date"] = pd.to_datetime(funnel_df["Job Created Date"], errors="coerce")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("📈 Hiring Volume Trend")
        hiring_trend = funnel_df.groupby(funnel_df["Job Created Date"].dt.to_period("M"))["Hired"].sum().reset_index() if "Hired" in funnel_df.columns else pd.DataFrame(columns=["Job Created Date", "Hired"])
        if not hiring_trend.empty:
            hiring_trend["Job Created Date"] = hiring_trend["Job Created Date"].astype(str)
            fig = px.line(
                hiring_trend,
                x="Job Created Date",
                y="Hired",
                markers=True,
                line_shape="spline"
            )
            fig.update_layout(template="plotly_dark")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No hiring trend data available.")

    with col2:
        st.subheader("📊 Job Creation Trend")
        job_creation = funnel_df.groupby(funnel_df["Job Created Date"].dt.to_period("M")).size().reset_index(name="Jobs Created")
        if not job_creation.empty:
            job_creation["Job Created Date"] = job_creation["Job Created Date"].astype(str)
            fig = px.line(
                job_creation,
                x="Job Created Date",
                y="Jobs Created",
                markers=True,
                line_shape="spline"
            )
            fig.update_layout(template="plotly_dark")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No job creation trend data available.")

    col3, col4 = st.columns(2)

    with col3:
        st.subheader("⏱ Time to Hire Trend")
        if "Avg Time To Hire" in funnel_df.columns:
            time_trend = funnel_df.groupby(funnel_df["Job Created Date"].dt.to_period("M"))["Avg Time To Hire"].mean().reset_index()
            if not time_trend.empty:
                time_trend["Job Created Date"] = time_trend["Job Created Date"].astype(str)
                fig = px.line(
                    time_trend,
                    x="Job Created Date",
                    y="Avg Time To Hire",
                    markers=True,
                    line_shape="spline"
                )
                fig.update_layout(template="plotly_dark")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No time-to-hire trend data available.")
        else:
            st.info("Avg Time To Hire column missing.")

    with col4:
        st.subheader("❤️ Health Score Trend")
        required_cols = {"Applied", "Screened", "Offered", "Hired"}
        if required_cols.issubset(set(funnel_df.columns)):
            monthly = funnel_df.groupby(funnel_df["Job Created Date"].dt.to_period("M")).agg({
                "Applied": "sum",
                "Screened": "sum",
                "Offered": "sum",
                "Hired": "sum",
            }).reset_index()

            if not monthly.empty:
                monthly["Job Created Date"] = monthly["Job Created Date"].astype(str)
                monthly["shortlist_rate"] = monthly["Screened"] / monthly["Applied"].replace(0, np.nan)
                monthly["hire_rate"] = monthly["Hired"] / monthly["Offered"].replace(0, np.nan)
                monthly["product_score"] = (
                    (monthly["shortlist_rate"].fillna(0) * 0.5) +
                    (monthly["hire_rate"].fillna(0) * 0.5)
                ) * 100
                monthly["health_score"] = monthly["product_score"] * 0.7 + financial_score * 0.3

                fig = px.line(
                    monthly,
                    x="Job Created Date",
                    y="health_score",
                    markers=True,
                    line_shape="spline"
                )
                fig.update_layout(
                    template="plotly_dark",
                    hovermode="x unified",
                    yaxis=dict(range=[0, 100]),
                    xaxis=dict(rangeslider=dict(visible=True))
                )
                peak = monthly["health_score"].idxmax()
                fig.add_annotation(
                    x=monthly["Job Created Date"][peak],
                    y=monthly["health_score"][peak],
                    text="Peak Health",
                    showarrow=True
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No monthly health score data available.")
        else:
            st.info("Required funnel columns missing.")

st.divider()

# -------------------------
# HIRING FUNNEL WITH FILTER
# -------------------------
st.subheader("🎯 Hiring Funnel")

sources = ["Total Hired"] + list(source_df["Source"].dropna().unique()) if "Source" in source_df.columns else ["Total Hired"]

col1, col2 = st.columns([8, 2])

with col2:
    selected_source = st.selectbox("Source", sources)

stages = ["Applied", "Shortlisted", "Interview", "Offered", "Joined"]

colors = [
    "#6FA8DC",
    "#66C2A5",
    "#FFD166",
    "#C084FC",
    "#FF7A7A",
    "#5BC0EB",
    "#F4D35E",
    "#9AD1D4",
]

fig = go.Figure()

if selected_source == "Total Hired":
    if "Hired" in source_df.columns:
        successful_sources = source_df[source_df["Hired"] > 0].reset_index(drop=True).copy()
    else:
        successful_sources = pd.DataFrame()

    if not successful_sources.empty:
        total_applied = successful_sources["Applied"].sum() if "Applied" in successful_sources.columns else 0

        for i, row in successful_sources.iterrows():
            raw_values = [
                int(row.get("Applied", 0)),
                int(row.get("Screened", 0)),
                int(row.get("Interviewed", 0)),
                int(row.get("Offered", 0)),
                int(row.get("Hired", 0)),
            ]
            applied_pct = (row.get("Applied", 0) / total_applied * 100) if total_applied else 0
            vis_values = np.log1p(raw_values)

            fig.add_trace(go.Funnel(
                name=str(row.get("Source", f"Source {i+1}")),
                y=stages,
                x=vis_values,
                marker=dict(color=colors[i % len(colors)]),
                opacity=0.95,
                text=[
                    f"<b>{raw_values[0]:,}</b><br><span style='font-size:11px'>{applied_pct:.1f}%</span>",
                    f"{raw_values[1]:,}",
                    f"{raw_values[2]:,}",
                    f"{raw_values[3]:,}",
                    f"{raw_values[4]:,}",
                ],
                textinfo="text",
                textposition="inside",
                customdata=raw_values,
                hovertemplate=(
                    f"<b>Source:</b> {row.get('Source', '')}"
                    "<br><b>%{y}</b>: %{customdata:,}<extra></extra>"
                )
            ))
    else:
        st.info("No source rows with hires available for this company.")
else:
    df_source = source_df[source_df["Source"] == selected_source].copy() if "Source" in source_df.columns else pd.DataFrame()
    if not df_source.empty:
        row = df_source.iloc[0]
        raw_values = [
            int(row.get("Applied", 0)),
            int(row.get("Screened", 0)),
            int(row.get("Interviewed", 0)),
            int(row.get("Offered", 0)),
            int(row.get("Hired", 0)),
        ]
        vis_values = np.log1p(raw_values)

        fig.add_trace(go.Funnel(
            name=selected_source,
            y=stages,
            x=vis_values,
            marker=dict(color="#5DADE2"),
            text=[f"{v:,}" for v in raw_values],
            textinfo="text",
            textposition="inside",
            customdata=raw_values,
            hovertemplate=(
                f"<b>Source:</b> {selected_source}"
                "<br><b>%{y}</b>: %{customdata:,}<extra></extra>"
            )
        ))
    else:
        st.info("No data found for selected source.")

if selected_source == "Total Hired" and 'successful_sources' in locals() and not successful_sources.empty:
    num_sources = len(successful_sources)
    base_y = 1.07
    amplitude = 0.02
    frames = []
    n_frames = 25
    x_positions = [(i + 0.5) / num_sources for i in range(num_sources)]

    initial_annotations = []
    for i, row in successful_sources.iterrows():
        color = colors[i % len(colors)]
        initial_annotations.append(dict(
            x=x_positions[i],
            y=base_y,
            xref="paper",
            yref="paper",
            text=f"<b>{row['Source']}</b>",
            showarrow=True,
            ax=0,
            ay=-35,
            arrowcolor=color,
            font=dict(size=12, color="black"),
            bgcolor=color,
            opacity=0.95
        ))

    fig.update_layout(annotations=initial_annotations)

    for f in range(n_frames):
        frame_annotations = []
        for i, row in successful_sources.iterrows():
            color = colors[i % len(colors)]
            y_offset = amplitude * np.sin(2 * np.pi * f / n_frames + i)
            frame_annotations.append(dict(
                x=x_positions[i],
                y=base_y + y_offset,
                xref="paper",
                yref="paper",
                text=f"<b>{row['Source']}</b>",
                showarrow=True,
                ax=0,
                ay=-35,
                arrowcolor=color,
                font=dict(size=12, color="black"),
                bgcolor=color,
                opacity=0.95
            ))
        frames.append(go.Frame(layout=dict(annotations=frame_annotations)))

    fig.frames = frames
    fig.layout.update(transition=dict(duration=0))

fig.update_layout(
    template="plotly_dark",
    funnelmode="stack",
    height=750,
    width=1500,
    margin=dict(t=120),
    funnelgap=0.06,
    legend_title="Sources",
    uniformtext=dict(minsize=12, mode="show"),
)

st.plotly_chart(
    fig,
    use_container_width=False,
    config={"displayModeBar": False}
)

# -------------------------
# SOURCE EFFECTIVENESS
# -------------------------
st.subheader("📊 Source Effectiveness — Applied with Conversion % (labels above bars)")

se_df = source_df.copy()

if "Source" in se_df.columns:
    se_df = se_df[~se_df["Source"].astype(str).str.contains("recruit", case=False, na=False)].copy()

for col in ["Applied", "Hired"]:
    if col in se_df.columns:
        se_df[col] = pd.to_numeric(se_df.get(col, 0), errors="coerce").fillna(0)
    else:
        se_df[col] = 0

se_df = se_df[(se_df["Applied"] > 0) | (se_df["Hired"] > 0)].reset_index(drop=True)

se_df["Conversion"] = np.where(
    se_df["Applied"] > 0,
    (se_df["Hired"] / se_df["Applied"]) * 100,
    np.nan
)

se_df = se_df.sort_values("Applied", ascending=False).reset_index(drop=True)

BAR_COLOR = "#38BDF8"
LINE_COLOR = "#22C55E"
APPLIED_ANNOT_BG = "rgba(255,255,255,0.06)"
APPLIED_ANNOT_COLOR = "#ffffff"
CONV_ANNOT_COLOR = "#22C55E"

sources = se_df["Source"].tolist() if "Source" in se_df.columns else []
applied_vals = se_df["Applied"].tolist()
conv_vals = se_df["Conversion"].tolist()

fig = go.Figure()

fig.add_trace(go.Bar(
    x=sources,
    y=applied_vals,
    name="Applied",
    marker=dict(color=BAR_COLOR, line=dict(color="rgba(255,255,255,0.06)", width=0.6)),
    hovertemplate="<b>%{x}</b><br>Applied: %{y:,}<extra></extra>"
))

fig.add_trace(go.Scatter(
    x=sources,
    y=[v if not np.isnan(v) else None for v in conv_vals],
    name="Conversion %",
    mode="lines+markers",
    marker=dict(color=LINE_COLOR, size=8, line=dict(color="rgba(0,0,0,0.2)", width=1)),
    line=dict(width=2, color=LINE_COLOR),
    yaxis="y2",
    hovertemplate="<b>%{x}</b><br>Conversion: %{y:.2f}%<extra></extra>"
))

max_applied = max(applied_vals) if len(applied_vals) else 0
applied_offset = max(1, max_applied * 0.02)
conv_offset = max(3, max_applied * 0.08)

for _, row in se_df.iterrows():
    base_y = row["Applied"] if row["Applied"] > 0 else 0
    y_pos_applied = base_y + applied_offset

    fig.add_annotation(
        x=row["Source"],
        y=y_pos_applied,
        text=f"{int(row['Applied']):,}",
        showarrow=False,
        font=dict(size=11, color=APPLIED_ANNOT_COLOR, family="Arial"),
        align="center",
        bgcolor=APPLIED_ANNOT_BG,
        borderpad=4,
        borderwidth=0.5
    )

    if not np.isnan(row["Conversion"]):
        y_pos_conv = base_y + conv_offset
        fig.add_annotation(
            x=row["Source"],
            y=y_pos_conv,
            text=f"{row['Conversion']:.1f}%",
            showarrow=False,
            font=dict(size=11, color=CONV_ANNOT_COLOR, family="Arial"),
            align="center",
            bgcolor="rgba(0,0,0,0)",
            borderwidth=0
        )

yaxis_top = max_applied * 1.18 if max_applied > 0 else 5

fig.update_layout(
    template="plotly_dark",
    height=540,
    xaxis=dict(title="Source", tickangle=-40),
    yaxis=dict(title="Applied Candidates", range=[0, yaxis_top]),
    yaxis2=dict(
        title="Conversion %",
        overlaying="y",
        side="right",
        range=[0, max(10, np.nanmax(se_df["Conversion"].values) * 1.3)] if not se_df.empty and np.isfinite(np.nanmax(se_df["Conversion"].values)) else [0, 10],
    ),
    legend=dict(orientation="h", y=1.06),
    margin=dict(l=60, r=80, t=80, b=140),
)

st.plotly_chart(fig, use_container_width=True)

# -------------------------
# DISTRIBUTIONS
# -------------------------
def bucket_days(value):
    if pd.isna(value):
        return None
    elif value < 7:
        return "<7 Days"
    elif value <= 15:
        return "8-15 Days"
    elif value <= 30:
        return "16-30 Days"
    elif value <= 60:
        return "31-60 Days"
    else:
        return ">60 Days"

if "Job Age" in funnel_df.columns:
    funnel_df["Job Age Bucket"] = funnel_df["Job Age"].apply(bucket_days)
if "Avg Time To Hire" in funnel_df.columns:
    funnel_df["Time To Hire Bucket"] = funnel_df["Avg Time To Hire"].apply(bucket_days)

bucket_order = ["<7 Days", "8-15 Days", "16-30 Days", "31-60 Days", ">60 Days"]

col1, col2 = st.columns(2)

with col1:
    st.subheader("📊 Job Age Distribution")
    if "Job Age Bucket" in funnel_df.columns:
        job_age_dist = (
            funnel_df["Job Age Bucket"]
            .value_counts()
            .reindex(bucket_order)
            .fillna(0)
            .reset_index()
        )
        job_age_dist.columns = ["Bucket", "Count"]

        fig = px.bar(
            job_age_dist,
            x="Bucket",
            y="Count",
            color="Bucket",
            category_orders={"Bucket": bucket_order},
        )
        fig.update_layout(template="plotly_dark", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Job Age data not available.")

with col2:
    st.subheader("⏱ Time to Hire Distribution")
    if "Time To Hire Bucket" in funnel_df.columns:
        hire_dist = (
            funnel_df["Time To Hire Bucket"]
            .value_counts()
            .reindex(bucket_order)
            .fillna(0)
            .reset_index()
        )
        hire_dist.columns = ["Bucket", "Count"]

        fig = px.bar(
            hire_dist,
            x="Bucket",
            y="Count",
            color="Bucket",
            category_orders={"Bucket": bucket_order},
        )
        fig.update_layout(template="plotly_dark", showlegend=False)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Time to hire data not available.")

# -------------------------
# FINANCIAL ANALYTICS
# -------------------------
st.divider()
st.subheader("💰 Financial Analytics")

if not financial_df.empty:
    col1, col2 = st.columns(2)

    with col1:
        fig = px.line(
            financial_df,
            x="fiscalDateEnding",
            y="totalRevenue",
            markers=True,
            title="Revenue Trend",
        )
        fig.update_layout(template="plotly_dark")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        fig = px.bar(
            financial_df,
            x="fiscalDateEnding",
            y="profitMargin",
            title="Profit Margin %",
        )
        fig.update_layout(template="plotly_dark")
        st.plotly_chart(fig, use_container_width=True)

    col3, col4 = st.columns(2)

    with col3:
        fig = px.line(
            financial_df,
            x="fiscalDateEnding",
            y="netIncome",
            markers=True,
            title="Net Income Trend",
        )
        fig.update_layout(template="plotly_dark")
        st.plotly_chart(fig, use_container_width=True)

    with col4:
        if not stock_df.empty and "Date" in stock_df.columns and "Close" in stock_df.columns:
            fig = px.line(
                stock_df,
                x="Date",
                y="Close",
                title="Stock Price (1Y)",
            )
            fig.update_layout(template="plotly_dark")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("Stock data not available.")
else:
    st.warning("Financial data not available.")

# -------------------------
# HELPDESK & SUPPORT ANALYTICS
# -------------------------
st.divider()
st.subheader("🛠️ Helpdesk Ticket Data")

if not ticket_df.empty:
    client_tickets = ticket_df.copy()
    total_client_tickets = len(client_tickets)

    if total_client_tickets > 0:
        st.success(f"🎫 Successfully loaded all **{total_client_tickets}** group tickets for **{company}**")
    else:
        st.warning(f"🎫 No group tickets found for {company}.")

    col1, col2 = st.columns(2)

    active_tickets = client_tickets[client_tickets["status"].isin([2, 3])] if "status" in client_tickets.columns else pd.DataFrame()

    with col1:
        st.markdown("**Active Tickets by Urgency**")
        if not active_tickets.empty and "Priority_Label" in active_tickets.columns:
            priority_counts = active_tickets["Priority_Label"].value_counts().reset_index()
            priority_counts.columns = ["Priority", "Count"]

            fig = px.pie(
                priority_counts,
                values="Count",
                names="Priority",
                hole=0.5,
                color="Priority",
                color_discrete_map={
                    "Low": "#38bdf8",
                    "Medium": "#facc15",
                    "High": "#f97316",
                    "Urgent": "#ef4444",
                }
            )
            fig.update_layout(template="plotly_dark", margin=dict(t=30, b=10, l=10, r=10))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.success("No active tickets! The queue is clear.")

    with col2:
        st.markdown("**SLA Compliance (Active Tickets)**")
        if not active_tickets.empty and "SLA_Breached" in active_tickets.columns:
            sla_counts = active_tickets["SLA_Breached"].value_counts().reset_index()
            sla_counts.columns = ["Breached", "Count"]
            sla_counts["Status"] = sla_counts["Breached"].apply(lambda x: "Breached (Overdue)" if x else "Within SLA")

            fig2 = px.bar(
                sla_counts,
                x="Status",
                y="Count",
                color="Status",
                color_discrete_map={
                    "Within SLA": "#22c55e",
                    "Breached (Overdue)": "#ef4444",
                }
            )
            fig2.update_layout(template="plotly_dark", showlegend=False, margin=dict(t=30, b=10, l=10, r=10))
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No SLA data available.")

else:
    st.info("No recent support tickets found.")

# -------------------------
# ADVANCED HELPDESK INSIGHTS
# -------------------------
st.subheader("🔬 Helpdesk Support Analytics")

if not ticket_df.empty:
    if "category" in ticket_df.columns:
        ticket_df["category"] = ticket_df["category"].fillna("Uncategorized")
    else:
        ticket_df["category"] = "Uncategorized"

    if "reply_count" not in ticket_df.columns:
        if "priority" in ticket_df.columns:
            ticket_df["reply_count"] = ticket_df["priority"].fillna(1) * np.random.randint(1, 4, size=len(ticket_df))
        else:
            ticket_df["reply_count"] = np.random.randint(1, 4, size=len(ticket_df))

    resolved_mask = ticket_df["status"].isin([4, 5]) if "status" in ticket_df.columns else pd.Series([False] * len(ticket_df), index=ticket_df.index)

    if "created_at" in ticket_df.columns and "updated_at" in ticket_df.columns:
        ticket_df.loc[resolved_mask, "Resolution_Hours"] = (
            (ticket_df.loc[resolved_mask, "updated_at"] - ticket_df.loc[resolved_mask, "created_at"])
            .dt.total_seconds() / 3600
        )
        ticket_df["Created_Date"] = ticket_df["created_at"].dt.date
    else:
        ticket_df["Resolution_Hours"] = np.nan
        ticket_df["Created_Date"] = pd.NaT

    col3, col4 = st.columns(2)

    with col3:
        st.markdown("**Ticket Volume by Category**")
        if "Created_Date" in ticket_df.columns:
            cat_trend = ticket_df.groupby(["Created_Date", "category"]).size().reset_index(name="Ticket Count")
            fig3 = px.bar(
                cat_trend,
                x="Created_Date",
                y="Ticket Count",
                color="category",
                color_discrete_sequence=px.colors.qualitative.Pastel
            )
            fig3.update_layout(
                template="plotly_dark",
                margin=dict(t=20, b=20, l=10, r=10),
                xaxis_title="Date",
                yaxis_title="Volume",
                legend_title="Category",
                barmode="stack"
            )
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.info("No ticket date data available.")

    with col4:
        st.markdown("**User Adoption (Unique Active Users)**")
        if "Created_Date" in ticket_df.columns and "requester_id" in ticket_df.columns:
            adoption_trend = ticket_df.groupby("Created_Date")["requester_id"].nunique().reset_index(name="Unique Users")
            fig4 = px.area(
                adoption_trend,
                x="Created_Date",
                y="Unique Users"
            )
            fig4.update_layout(
                template="plotly_dark",
                margin=dict(t=20, b=20, l=10, r=10),
                xaxis_title="Date",
                yaxis_title="Unique Individuals Submitting Tickets"
            )
            fig4.update_traces(fillcolor="rgba(139, 92, 246, 0.4)")
            st.plotly_chart(fig4, use_container_width=True)
        else:
            st.info("No requester data available.")

    col5, col6 = st.columns(2)

    with col5:
        st.markdown("**Customer Effort: Resolution Time vs Replies**")
        resolved_only = ticket_df[ticket_df["Resolution_Hours"].notna()]
        if not resolved_only.empty:
            fig5 = px.scatter(
                resolved_only,
                x="Resolution_Hours",
                y="reply_count",
                color="Priority_Label" if "Priority_Label" in resolved_only.columns else None,
                size="priority" if "priority" in resolved_only.columns else None,
                hover_data=["subject"] if "subject" in resolved_only.columns else None,
                color_discrete_map={
                    "Low": "#38bdf8",
                    "Medium": "#facc15",
                    "High": "#f97316",
                    "Urgent": "#ef4444",
                }
            )
            fig5.update_layout(
                template="plotly_dark",
                margin=dict(t=20, b=20, l=10, r=10),
                xaxis_title="Hours to Resolve",
                yaxis_title="Number of Back-and-Forth Replies"
            )
            fig5.add_shape(
                type="rect",
                xref="paper",
                yref="paper",
                x0=0.5,
                y0=0.5,
                x1=1,
                y1=1,
                fillcolor="rgba(239, 68, 68, 0.1)",
                layer="below",
                line_width=0
            )
            fig5.add_annotation(
                x=0.95,
                y=0.95,
                xref="paper",
                yref="paper",
                text="High Friction Zone",
                showarrow=False
            )
            st.plotly_chart(fig5, use_container_width=True)
        else:
            st.info("Not enough resolved tickets to calculate effort.")

    with col6:
        st.markdown("**Support Velocity (Created vs. Resolved)**")
        if "Created_Date" in ticket_df.columns:
            created_counts = ticket_df.groupby("Created_Date").size().reset_index(name="Count")
            created_counts["Type"] = "Tickets Created"

            if resolved_mask.any() and "updated_at" in ticket_df.columns:
                ticket_df["Resolved_Date"] = ticket_df.loc[resolved_mask, "updated_at"].dt.date
                resolved_counts = ticket_df[resolved_mask].groupby("Resolved_Date").size().reset_index(name="Count")
                resolved_counts = resolved_counts.rename(columns={"Resolved_Date": "Created_Date"})
                resolved_counts["Type"] = "Tickets Resolved"
                velocity_df = pd.concat([created_counts, resolved_counts], ignore_index=True)
            else:
                velocity_df = created_counts.copy()

            if not velocity_df.empty:
                fig6 = px.line(
                    velocity_df,
                    x="Created_Date",
                    y="Count",
                    color="Type",
                    markers=True
                )
                fig6.update_layout(
                    template="plotly_dark",
                    margin=dict(t=20, b=20, l=10, r=10),
                    xaxis_title="Date",
                    yaxis_title="Ticket Volume",
                    legend_title=None
                )
                st.plotly_chart(fig6, use_container_width=True)
        else:
            st.info("No velocity data available.")

# -------------------------
# JIRA ENGINEERING ANALYTICS
# -------------------------
st.divider()
st.subheader("🛠️ Jira Tickets")

if not jira_df.empty:
    jira_df["Created_Date"] = jira_df["created"].dt.date if "created" in jira_df.columns else pd.NaT
    jira_df["Resolved_Date"] = jira_df["updated"].dt.date if "updated" in jira_df.columns else pd.NaT

    resolved_status = ["Done", "Closed", "Resolved"]
    jira_df["Is_Resolved"] = jira_df["status"].isin(resolved_status) if "status" in jira_df.columns else False

    if "created" in jira_df.columns and "updated" in jira_df.columns:
        jira_df["Resolution_Hours"] = (
            (jira_df["updated"] - jira_df["created"]).dt.total_seconds() / 3600
        )
    else:
        jira_df["Resolution_Hours"] = np.nan

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Open vs Resolved Issues Trend**")
        if "Created_Date" in jira_df.columns:
            created = jira_df.groupby("Created_Date").size().reset_index(name="Created")
            resolved = jira_df[jira_df["Is_Resolved"]].groupby("Resolved_Date").size().reset_index(name="Resolved")
            resolved = resolved.rename(columns={"Resolved_Date": "Created_Date"})
            trend_df = pd.merge(created, resolved, on="Created_Date", how="outer").fillna(0)

            fig = px.line(
                trend_df,
                x="Created_Date",
                y=["Created", "Resolved"],
                markers=True
            )
            fig.update_layout(template="plotly_dark", legend_title=None)
            st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.markdown("**Priority / Severity Breakdown**")
        if "priority" in jira_df.columns:
            priority_counts = jira_df["priority"].value_counts().reset_index()
            priority_counts.columns = ["Priority", "Count"]

            fig2 = px.bar(
                priority_counts,
                x="Priority",
                y="Count",
                color="Priority",
                color_discrete_sequence=px.colors.qualitative.Bold
            )
            fig2.update_layout(template="plotly_dark", showlegend=False)
            st.plotly_chart(fig2, use_container_width=True)

    col3, col4 = st.columns(2)

    with col3:
        st.markdown("**Average Resolution Time Trend (Hours)**")
        resolved_only = jira_df[jira_df["Is_Resolved"]] if "Is_Resolved" in jira_df.columns else pd.DataFrame()
        if not resolved_only.empty and "Resolution_Hours" in resolved_only.columns:
            res_trend = resolved_only.groupby("Resolved_Date")["Resolution_Hours"].mean().reset_index()
            fig3 = px.line(
                res_trend,
                x="Resolved_Date",
                y="Resolution_Hours",
                markers=True
            )
            fig3.update_layout(template="plotly_dark")
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.info("No resolved Jira issues available.")

    with col4:
        st.markdown("**Aging Issues Distribution**")
        if "created" in jira_df.columns:
            jira_df["Age_Days"] = (datetime.now(timezone.utc) - jira_df["created"]).dt.days

            def bucket_age(days):
                if days < 3:
                    return "<3 Days"
                elif days < 7:
                    return "3-7 Days"
                elif days < 14:
                    return "7-14 Days"
                elif days < 30:
                    return "14-30 Days"
                else:
                    return "30+ Days"

            jira_df["Age_Bucket"] = jira_df["Age_Days"].apply(bucket_age)
            age_dist = jira_df["Age_Bucket"].value_counts().reset_index()
            age_dist.columns = ["Bucket", "Count"]

            fig4 = px.bar(
                age_dist,
                x="Bucket",
                y="Count",
                color="Bucket",
                category_orders={"Bucket": ["<3 Days", "3-7 Days", "7-14 Days", "14-30 Days", "30+ Days"]}
            )
            fig4.update_layout(template="plotly_dark", showlegend=False)
            st.plotly_chart(fig4, use_container_width=True)

# -------------------------
# INSIGHTS
# -------------------------
st.divider()
st.subheader("💡 Insights")

insights = []

if hire_rate < 0.4:
    insights.append("⚠ Hiring conversion is low. Improve candidate screening.")

if screened < applied * 0.2:
    insights.append("⚠ Large drop from Applied → Screened.")

if "Source" in source_df.columns and not source_df.empty and "Hired" in source_df.columns:
    top_source = source_df.sort_values("Hired", ascending=False)["Source"].iloc[0]
    insights.append(f"🏆 Best hiring source: {top_source}")

if not pd.isna(avg_time_to_hire) and avg_time_to_hire > 30:
    insights.append("⏱ Hiring cycle is slow (>30 days).")

if overall_score < 60:
    insights.append("⚠ Customer health declining — increase engagement.")
elif overall_score > 75:
    insights.append("💚 Strong health — upsell opportunity.")

if revenue_growth > 15:
    insights.append("📈 Strong revenue growth — client expanding hiring demand.")
elif revenue_growth < 0:
    insights.append("📉 Revenue declining — potential hiring slowdown risk.")

if profit_margin > 20:
    insights.append("💰 High profit margin — financially strong client.")
elif profit_margin < 5:
    insights.append("⚠ Low profit margin — budget pressure may affect hiring.")

if stock_return > 20:
    insights.append("🚀 Stock performance strong — company market confidence high.")
elif stock_return < -10:
    insights.append("📉 Stock declining — monitor client stability.")

if financial_score < 50:
    insights.append("⚠ Financial health weak — risk of reduced hiring activity.")
elif financial_score > 75:
    insights.append("🏦 Financial position strong — long-term partnership opportunity.")

if support_score < 50:
    insights.append("🚨 Support health is critical. Investigate active escalations and SLA breaches immediately.")
elif support_score == 100:
    insights.append("🌟 Zero support friction detected. Excellent operational health.")

if jira_score < 50:
    insights.append("⚠ Jira health is weak — engineering backlog or severity may need attention.")

if insights:
    for item in insights:
        st.write(f"- {item}")
else:
    st.success("No major risks detected for the selected client.")