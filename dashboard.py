import streamlit as st
import duckdb
import plotly.express as px
import pandas as pd
import subprocess
import os
import shutil
from pathlib import Path

ROOT_CSV_PATH = Path(__file__).parent / "psedu_accountin.csv"
SEED_CSV_PATH = Path(__file__).parent / "seeds" / "psedu_accountin.csv"
CSV_PATH = ROOT_CSV_PATH if ROOT_CSV_PATH.exists() else SEED_CSV_PATH
DB_PATH = Path(__file__).parent / "mx_personal_finance.duckdb"
PARQUET_PATH = Path(__file__).parent / "fct_expenses.parquet"
PROJECT_DIR = Path(__file__).parent

SUPER_CATEGORY_MAP = {
    "DINING OUT": {"EATOUT", "HELADO"},
    "GROCERIES & FOOD": {
        "PROTEIN", "F&V", "STARCH", "STARTCH", "CREAMER", "FOOD",
        "CRAVING", "PB&J", "SPICIES", "SPECIES", "OIL", "AGUA", "TEA",
        "JUNK FOOD", "突发奇想",
    },
    "PERSONAL CARE & CLOTHING": {
        "CLOTHING", "洗漱", "BEAUTY", "COSMETICS", "RELAX", "SUPPLEMENT", "ACCESSORY",
    },
    "TRANSPORTATION": {"TRANSPORTATION", "DIDI"},
    "SERVICES & SUBSCRIPTIONS": {"SERVICE", "SUBSCRIPTION", "TOP UP"},
    "HOUSING": {"RENT", "CLEANING"},
    "HEALTH": {"HEALTH"},
    "ENTERTAINMENT & OTHER": {"ENTERTAINMENT", "ACTIVITY"},
    "EDUCATION": {"EDUCATION"},
}


def _to_stripped_or_none(value: object):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _compute_super_category(category: str) -> str:
    if not category:
        return "Other"
    for super_cat, members in SUPER_CATEGORY_MAP.items():
        if category in members:
            return super_cat.title()
    return "Other"


def _build_from_csv(csv_path: Path) -> pd.DataFrame:
    raw = pd.read_csv(csv_path, dtype=str).fillna("")
    raw = raw[raw.apply(lambda r: r.astype(str).str.strip().ne("").any(), axis=1)].copy()

    raw["transaction_date"] = pd.to_datetime(raw["date"].str.strip(), errors="coerce")
    raw["price"] = pd.to_numeric(raw["price"].str.strip(), errors="coerce")
    raw["quantity_kg"] = pd.to_numeric(raw["quantity - kg"].str.strip(), errors="coerce")
    raw["tip"] = pd.to_numeric(raw["Tip"].str.strip(), errors="coerce")
    raw["item_name"] = raw["Item"].map(_to_stripped_or_none)
    raw["sub_category"] = raw["Category"].map(_to_stripped_or_none)
    raw["category"] = raw["Cat"].map(_to_stripped_or_none).str.upper()
    raw["payment_method"] = raw["Card"].map(_to_stripped_or_none)
    raw["store"] = raw["Store"].map(_to_stripped_or_none)
    raw["note"] = raw["Note - only FYI"].map(_to_stripped_or_none)

    filt = raw[raw["price"].notna() & raw["transaction_date"].notna()].copy()
    filt = filt.sort_values(["transaction_date", "store", "price"], kind="stable").reset_index(drop=True)
    filt["transaction_id"] = filt.index + 1
    filt["tip"] = filt["tip"].fillna(0)
    filt["total_amount"] = filt["price"].fillna(0) + filt["tip"]
    filt["month_start"] = filt["transaction_date"].dt.to_period("M").dt.to_timestamp()
    filt["week_start"] = filt["transaction_date"].dt.to_period("W-SUN").dt.start_time
    filt["super_category"] = filt["category"].fillna("").map(_compute_super_category)

    cols = [
        "transaction_id",
        "transaction_date",
        "month_start",
        "week_start",
        "item_name",
        "sub_category",
        "category",
        "price",
        "quantity_kg",
        "tip",
        "total_amount",
        "payment_method",
        "store",
        "note",
        "super_category",
    ]
    return filt[cols]


def _refresh_parquet_from_csv(csv_path: Path, parquet_path: Path) -> None:
    rebuilt = _build_from_csv(csv_path)
    rebuilt.to_parquet(parquet_path, index=False)


def _resolve_dbt_command() -> str | None:
    """Return a runnable dbt command if available, else None."""
    # Allow explicit override for local or hosted environments.
    configured = os.getenv("DBT_EXECUTABLE", "").strip()
    if configured:
        return configured

    dbt_path = shutil.which("dbt")
    if dbt_path:
        return dbt_path

    return None

# ── Chat helper functions ─────────────────────────────────────────────────────
_MONTH_MAP = {
    "january": "01", "jan": "01",
    "february": "02", "feb": "02",
    "march": "03", "mar": "03",
    "april": "04", "apr": "04",
    "may": "05",
    "june": "06", "jun": "06",
    "july": "07", "jul": "07",
    "august": "08", "aug": "08",
    "september": "09", "sep": "09", "sept": "09",
    "october": "10", "oct": "10",
    "november": "11", "nov": "11",
    "december": "12", "dec": "12",
}


def _build_summary(df: pd.DataFrame) -> str:
    """Compact text summary of the dataset for LLM system-prompt context."""
    total = df["total_amount"].sum()
    lines = [
        f"Date range: {df['transaction_date'].min().date()} to {df['transaction_date'].max().date()}",
        f"Total transactions: {len(df)}, total spend: ${total:,.0f} MXN",
        "",
        "Spend by category:",
    ]
    for cat, amt in df.groupby("category")["total_amount"].sum().sort_values(ascending=False).items():
        lines.append(f"  {cat}: ${amt:,.0f} MXN ({amt / total * 100:.1f}%)")
    lines += ["", "Spend by month:"]
    for mk, grp in df.groupby("month_key"):
        lines.append(f"  {grp['month_label'].iloc[0]}: ${grp['total_amount'].sum():,.0f} MXN ({len(grp)} txn)")
    lines += ["", "Top 10 stores:"]
    for store, amt in df.groupby("store")["total_amount"].sum().sort_values(ascending=False).head(10).items():
        lines.append(f"  {store}: ${amt:,.0f} MXN")
    return "\n".join(lines)


def _smart_answer(question: str, df: pd.DataFrame) -> str:
    """Built-in pandas Q&A — no API key needed."""
    q = question.lower().strip()

    # Detect month
    month_filter, month_label_found = None, None
    for name, num in _MONTH_MAP.items():
        if name in q:
            month_filter, month_label_found = num, name.title()
            break

    # Detect category / sub-category / store (longer names first to avoid substring collisions)
    cat_filter = next(
        (c for c in sorted(df["category"].dropna().unique(), key=len, reverse=True) if c.lower() in q),
        None,
    )
    subcat_filter = next(
        (s for s in sorted(df["sub_category"].dropna().unique(), key=len, reverse=True)
         if len(s) > 3 and s.lower() in q),
        None,
    )
    store_filter = next(
        (s for s in sorted(df["store"].dropna().unique(), key=len, reverse=True)
         if len(str(s)) > 3 and str(s).lower() in q),
        None,
    )

    # Apply filters
    fdf = df.copy()
    if month_filter:
        fdf = fdf[fdf["transaction_date"].dt.strftime("%m") == month_filter]
    if cat_filter:
        fdf = fdf[fdf["category"] == cat_filter]
    if subcat_filter:
        fdf = fdf[fdf["sub_category"] == subcat_filter]
    if store_filter:
        fdf = fdf[fdf["store"] == store_filter]

    ctx_parts = [p for p in [month_label_found, cat_filter, subcat_filter, store_filter] if p]
    ctx = " / ".join(ctx_parts) if ctx_parts else "all transactions"

    if len(fdf) == 0:
        return f"No transactions found for *{ctx}*."

    total = fdf["total_amount"].sum()
    count = len(fdf)
    avg = total / count if count else 0

    if any(w in q for w in ["how much", "total", "spent", "spend"]):
        return f"You spent **${total:,.0f} MXN** across **{count} transactions** for *{ctx}*."

    if any(w in q for w in ["how many", "count", "number of", "times"]):
        return f"**{count} transactions** for *{ctx}*."

    if any(w in q for w in ["average", "avg", "mean", "typical"]):
        return f"Average per transaction: **${avg:,.0f} MXN** for *{ctx}*."

    if any(w in q for w in ["compare", "monthly", "month by month", "per month", "vs", "versus"]):
        monthly = (df.groupby(["month_key", "month_label"])["total_amount"]
                   .sum().reset_index().sort_values("month_key"))
        rows = "\n".join([f"- **{r['month_label']}**: ${r['total_amount']:,.0f} MXN" for _, r in monthly.iterrows()])
        return f"Monthly spending comparison:\n{rows}"

    if any(w in q for w in ["breakdown", "by category", "split", "categories"]):
        cats = fdf.groupby("category")["total_amount"].sum().sort_values(ascending=False)
        rows = "\n".join([f"- **{c}**: ${a:,.0f} MXN ({a / total * 100:.1f}%)" for c, a in cats.items()])
        return f"Category breakdown for *{ctx}*:\n{rows}"

    if any(w in q for w in ["biggest", "largest", "most expensive", "highest", "top"]):
        if any(w in q for w in ["store", "shop", "place", "where"]):
            top = df.groupby("store")["total_amount"].sum().sort_values(ascending=False).head(5)
            rows = "\n".join([f"- **{s}**: ${a:,.0f} MXN" for s, a in top.items()])
            return f"Top 5 stores by spend:\n{rows}"
        if "categor" in q:
            cats = df.groupby("category")["total_amount"].sum().sort_values(ascending=False)
            rows = "\n".join([f"- **{c}**: ${a:,.0f} MXN" for c, a in cats.items()])
            return f"Categories by spend:\n{rows}"
        top5 = fdf.nlargest(5, "total_amount")[["transaction_date", "item_name", "store", "total_amount"]]
        rows = "\n".join([
            f"- {r['transaction_date'].date()} | {r['item_name']} @ **{r['store']}** → ${r['total_amount']:,.0f} MXN"
            for _, r in top5.iterrows()
        ])
        return f"Top 5 most expensive transactions (*{ctx}*):\n{rows}"

    if any(w in q for w in ["show", "list", "recent", "last", "what transactions", "what did i buy", "what did i spend"]):
        recent = fdf.sort_values("transaction_date", ascending=False).head(10)
        rows = "\n".join([
            f"- {r['transaction_date'].date()} | {r['item_name']} @ **{r['store']}** → ${r['total_amount']:,.0f} MXN [{r['category']}]"
            for _, r in recent.iterrows()
        ])
        label = f"Last {len(recent)}" if count > 10 else f"All {count}"
        return f"{label} transactions (*{ctx}*):\n{rows}"

    if any(w in q for w in ["payment", "card", "method", "paid with", "how did i pay"]):
        pm = fdf.groupby("payment_method")["total_amount"].sum().sort_values(ascending=False)
        rows = "\n".join([f"- **{m}**: ${a:,.0f} MXN" for m, a in pm.items()])
        return f"Payment methods (*{ctx}*):\n{rows}"

    # Fallback: mini summary
    cats = fdf.groupby("category")["total_amount"].sum().sort_values(ascending=False)
    top_cat = cats.index[0] if len(cats) else "N/A"
    return (
        f"For *{ctx}*: **{count} transactions**, total **${total:,.0f} MXN**, avg **${avg:,.0f} MXN/txn**.\n"
        f"Biggest category: **{top_cat}** (${cats.iloc[0]:,.0f} MXN)."
    )


def _openai_answer(question: str, summary: str, api_key: str, history: list) -> str:
    """Use OpenAI for richer natural-language answers."""
    try:
        import openai
    except ImportError:
        return "⚠️ OpenAI package not installed. Run `pip install openai` to enable AI-powered answers."
    client = openai.OpenAI(api_key=api_key)
    system = (
        "You are a helpful personal finance assistant. "
        "Answer questions using ONLY the spending data provided below. "
        "Be concise and direct. Use MXN currency. Format numbers with commas.\n\n"
        f"SPENDING DATA:\n{summary}"
    )
    msgs = [{"role": "system", "content": system}]
    for m in history[-6:]:
        msgs.append({"role": m["role"], "content": m["content"]})
    msgs.append({"role": "user", "content": question})
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=msgs,
            max_tokens=400,
            temperature=0.2,
        )
        return resp.choices[0].message.content
    except Exception as exc:
        return f"⚠️ OpenAI error: {exc}"


st.set_page_config(page_title="MX Personal Finance", page_icon="💸", layout="wide")
st.title("💸 MX Personal Finance")

# ── Load from parquet — no DuckDB connection needed ─────────────────────────
@st.cache_data
def load_data():
    if PARQUET_PATH.exists():
        try:
            return pd.read_parquet(PARQUET_PATH)
        except Exception:
            pass
    # Cloud-safe fallback when parquet/dbt artifacts are unavailable.
    return _build_from_csv(CSV_PATH)

df = load_data()

# ── Parse types ──────────────────────────────────────────────────────────────
df["transaction_date"] = pd.to_datetime(df["transaction_date"])
df["month_start"] = pd.to_datetime(df["month_start"])
df["month_label"] = df["month_start"].dt.strftime("%b %Y")
df["month_key"] = df["month_start"].dt.strftime("%Y-%m")

# ── Sidebar filters ──────────────────────────────────────────────────────────
months = sorted(df["month_key"].unique().tolist())
all_cats = sorted(df["category"].dropna().unique().tolist())

selected = st.sidebar.multiselect("Filter by month", months, default=months)
selected_cat = st.sidebar.selectbox("Drill into category (CAT)", ["All"] + all_cats)

st.sidebar.divider()
st.sidebar.subheader("🤖 AI Chat")
default_openai_key = (
    st.secrets.get("OPENAI_API_KEY", "")
    if hasattr(st, "secrets")
    else os.getenv("OPENAI_API_KEY", "")
)
openai_api_key = st.sidebar.text_input(
    "OpenAI API Key (optional)",
    type="password",
    placeholder="sk-…",
    value=default_openai_key,
    help="Enter an OpenAI key for richer answers. Leave blank to use the built-in analyser.",
)
if st.sidebar.button("🗑️ Clear chat history"):
    st.session_state.chat_messages = []
    st.rerun()

# ── Filter dataframe in pandas — no DB needed ────────────────────────────────
filt = df[df["month_key"].isin(selected)] if selected else df
if selected_cat != "All":
    filt = filt[filt["category"] == selected_cat]

# ── KPI row ──────────────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
col1.metric("Total Spend (MXN)", f"${filt['total_amount'].sum():,.0f}")
col2.metric("Transactions", len(filt))
col3.metric("Avg per Transaction", f"${filt['total_amount'].mean():,.0f}" if len(filt) else "$0")

st.divider()

# ── Row 1: Monthly trend + Category breakdown ─────────────────────────────────
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Monthly Spend")
    monthly = (filt.groupby(["month_key", "month_label"])["total_amount"]
               .sum().round(2).reset_index()
               .sort_values("month_key"))
    fig = px.bar(monthly, x="month_label", y="total_amount", text_auto=True,
                 color_discrete_sequence=["#7C3AED"])
    fig.update_traces(texttemplate='$%{y:,.0f}', textposition='outside')
    fig.update_layout(showlegend=False, yaxis_title="MXN", xaxis_title="")
    st.plotly_chart(fig, use_container_width=True)

with col_right:
    if selected_cat == "All":
        st.subheader("Spend by CAT → Sub-category")
        sun = (filt.dropna(subset=["category", "sub_category"])
               .groupby(["category", "sub_category"])["total_amount"]
               .sum().round(2).reset_index())
        fig2 = px.sunburst(sun, path=["category", "sub_category"], values="total_amount",
                           color="total_amount", color_continuous_scale="Purples")
        fig2.update_traces(textinfo="label+percent entry")
        fig2.update_layout(margin=dict(t=10, b=10, l=10, r=10))
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.subheader(f"Sub-categories in: {selected_cat}")
        sub = (filt.dropna(subset=["sub_category"])
               .groupby("sub_category")["total_amount"]
               .sum().round(2).reset_index()
               .sort_values("total_amount"))
        fig2 = px.bar(sub, x="total_amount", y="sub_category", orientation="h", text_auto=True,
                      color_discrete_sequence=["#7C3AED"])
        fig2.update_traces(texttemplate='$%{x:,.0f}')
        fig2.update_layout(showlegend=False, xaxis_title="MXN", yaxis_title="",
                           yaxis=dict(categoryorder="total ascending"))
        st.plotly_chart(fig2, use_container_width=True)

# ── Row 2: Top stores + Payment methods ──────────────────────────────────────
col_left2, col_right2 = st.columns(2)

with col_left2:
    st.subheader("Top 10 Stores")
    stores = (filt.dropna(subset=["store"])
              .groupby("store")["total_amount"]
              .sum().round(2).reset_index()
              .sort_values("total_amount", ascending=False).head(10))
    fig3 = px.bar(stores, x="total_amount", y="store", orientation="h", text_auto=True,
                  color_discrete_sequence=["#059669"])
    fig3.update_traces(texttemplate='$%{x:,.0f}')
    fig3.update_layout(showlegend=False, xaxis_title="MXN", yaxis_title="",
                       yaxis=dict(categoryorder="total ascending"))
    st.plotly_chart(fig3, use_container_width=True)

with col_right2:
    st.subheader("Payment Methods")
    payments = (filt.dropna(subset=["payment_method"])
                .groupby("payment_method")["total_amount"]
                .sum().round(2).reset_index()
                .sort_values("total_amount", ascending=False))
    fig4 = px.bar(payments, x="payment_method", y="total_amount", text_auto=True,
                  color_discrete_sequence=["#DC2626"])
    fig4.update_traces(texttemplate='$%{y:,.0f}', textposition='outside')
    fig4.update_layout(showlegend=False, yaxis_title="MXN", xaxis_title="")
    st.plotly_chart(fig4, use_container_width=True)

# ── Transactions + inline edit ────────────────────────────────────────────────
st.divider()
st.subheader("✏️ Transactions")
st.caption("Filter to find what you need, edit any cell, then click **Save & Rebuild**.")
if os.getenv("STREAMLIT_SERVER_HEADLESS", "").lower() == "true":
    st.caption("On Streamlit Cloud, edits are session-local and may not persist permanently.")

raw = pd.read_csv(CSV_PATH, dtype=str).fillna("")
raw = raw[raw.apply(lambda r: r.str.strip().ne("").any(), axis=1)].reset_index(drop=True)

fc1, fc2, fc3, fc4 = st.columns(4)
with fc1:
    f_text = st.text_input("Search item / store / note", placeholder="e.g. Walmart, taco...")
with fc2:
    all_csv_cats = sorted(raw["Cat"].dropna().unique().tolist())
    f_cat = st.selectbox("CAT", ["All"] + all_csv_cats, key="edit_cat")
with fc3:
    all_csv_months = sorted(set(
        pd.to_datetime(raw["date"], errors="coerce").dt.strftime("%Y-%m").dropna().tolist()
    ))
    f_month = st.selectbox("Month", ["All"] + all_csv_months, key="edit_month")
with fc4:
    all_cards = sorted(raw["Card"].dropna().unique().tolist())
    f_card = st.selectbox("Card", ["All"] + all_cards, key="edit_card")

mask = pd.Series([True] * len(raw))
if f_text:
    t = f_text.lower()
    mask &= (
        raw["Item"].str.lower().str.contains(t, na=False) |
        raw["Store"].str.lower().str.contains(t, na=False) |
        raw["Note - only FYI"].str.lower().str.contains(t, na=False)
    )
if f_cat != "All":
    mask &= raw["Cat"] == f_cat
if f_month != "All":
    mask &= pd.to_datetime(raw["date"], errors="coerce").dt.strftime("%Y-%m") == f_month
if f_card != "All":
    mask &= raw["Card"] == f_card

filtered_idx = raw[mask].index.tolist()
filtered_raw = raw.loc[filtered_idx].copy()

st.caption(f"Showing {len(filtered_raw)} of {len(raw)} rows — edit any cell below.")

edited_filtered = st.data_editor(
    filtered_raw,
    use_container_width=True,
    num_rows="dynamic",
    column_config={
        "date":  st.column_config.TextColumn("date"),
        "price": st.column_config.NumberColumn("price", format="%.2f"),
        "Tip":   st.column_config.NumberColumn("Tip", format="%.2f"),
    },
    key="raw_editor"
)

col_save, col_status = st.columns([1, 4])
with col_save:
    save_clicked = st.button("💾 Save & Rebuild", type="primary")

if save_clicked:
    merged = raw.copy()
    new_rows = edited_filtered.loc[~edited_filtered.index.isin(filtered_idx)]
    merged.loc[edited_filtered.index.intersection(filtered_idx)] = edited_filtered.loc[
        edited_filtered.index.intersection(filtered_idx)
    ]
    if len(new_rows) > 0:
        merged = pd.concat([merged, new_rows], ignore_index=True)
    deleted_idx = [i for i in filtered_idx if i not in edited_filtered.index]
    merged = merged.drop(index=deleted_idx).reset_index(drop=True)

    with col_status:
        with st.spinner("Saving data and refreshing analytics..."):
            merged.to_csv(CSV_PATH, index=False)
            # Keep dbt seed aligned with the editable root CSV.
            if CSV_PATH != SEED_CSV_PATH:
                merged.to_csv(SEED_CSV_PATH, index=False)

            dbt_cmd = _resolve_dbt_command()
            if dbt_cmd:
                result = subprocess.run(
                    [dbt_cmd, "build", "--profiles-dir", "."],
                    cwd=str(PROJECT_DIR),
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0:
                    import duckdb as _ddb
                    _c = _ddb.connect(str(DB_PATH), read_only=True)
                    _c.execute(f"COPY fct_expenses TO '{PARQUET_PATH}' (FORMAT PARQUET)")
                    _c.close()
                else:
                    st.error("❌ dbt build failed:")
                    st.code(result.stderr or result.stdout)
                    st.stop()
            else:
                _refresh_parquet_from_csv(CSV_PATH, PARQUET_PATH)
                st.info("dbt not found in this environment; refreshed analytics directly from CSV.")

            st.cache_data.clear()
            st.success("✅ Saved and refreshed! Refresh the page to see updated charts.")

# ── AI Chat ───────────────────────────────────────────────────────────────────
st.divider()
st.subheader("🤖 Chat with your finances")
st.caption(
    "Ask anything — e.g. *How much did I spend on food in January?* · "
    "*Show my top 5 stores* · *Compare months* · *What's my average spend?*"
)

if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": (
                "Hi! I'm your personal finance assistant 💸\n\n"
                "**Try asking me:**\n"
                "- How much did I spend in January?\n"
                "- What's my biggest spending category?\n"
                "- Show my top 5 most expensive transactions\n"
                "- How much did I spend on groceries?\n"
                "- Compare my monthly spending\n"
                "- How many times did I go to Walmart?"
            ),
        }
    ]

for msg in st.session_state.chat_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if user_input := st.chat_input("Ask about your finances…"):
    st.session_state.chat_messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            if openai_api_key and openai_api_key.strip().startswith("sk-"):
                reply = _openai_answer(
                    user_input,
                    _build_summary(df),
                    openai_api_key.strip(),
                    st.session_state.chat_messages[:-1],
                )
            else:
                reply = _smart_answer(user_input, df)
        st.markdown(reply)

    st.session_state.chat_messages.append({"role": "assistant", "content": reply})

