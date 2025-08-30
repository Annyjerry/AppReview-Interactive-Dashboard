import os
import re
import pandas as pd
import plotly.express as px
import streamlit as st

# ==============================
# App Config
# ==============================
st.set_page_config(page_title="App Reviews Dashboard", layout="wide")

# Regex: app/name must start with a letter, followed by letters/numbers/spaces only
NAME_RULE = re.compile(r"^[A-Za-z][A-Za-z0-9 ]*$")

# ==============================
# Utilities
# ==============================
@st.cache_data(show_spinner=False)
def load_data(path_or_buffer) -> pd.DataFrame:
    """Load CSV once (cached), coerce common types, and return DataFrame.
    - Coerces date-like columns to datetime
    - Coerces star/rating columns to numeric
    """
    try:
        df = pd.read_csv(path_or_buffer)
    except Exception as e:
        st.error(f"Error loading file: {e}")
        return pd.DataFrame()

    # Coerce potential date columns
    for c in ["date", "created_at", "timestamp", "Date"]:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")

    # Coerce potential rating columns
    for c in ["stars", "rating", "score", "Ratings"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    # Normalize likely string columns
    for c in ["name", "app", "application", "country", "Country", "COUNTRY"]:
        if c in df.columns:
            df[c] = df[c].astype(str)

    return df


def first_existing(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def clean_options(series: pd.Series) -> list[str]:
    return sorted(series.dropna().astype(str).unique().tolist())


def drop_invalid_names(df: pd.DataFrame, name_col: str) -> tuple[pd.DataFrame, int]:
    if name_col is None or name_col not in df.columns:
        return df, 0
    s = df[name_col].astype(str)
    ok = s.str.match(NAME_RULE, na=False)
    removed = int((~ok).sum())
    return df.loc[ok].copy(), removed

# ==============================
# Data Source (Uploader + Fallback)
# ==============================
st.sidebar.title("Data Source & Filters")

uploaded = st.sidebar.file_uploader("Upload CSV", type=["csv"])

default_path = r"C:\\Users\\user\\Documents\\ML Project\\Lending App review\\reviews_for_classification.csv"

if uploaded is not None:
    data_src = uploaded
elif os.path.exists("reviews_for_classification.csv"):
    data_src = "reviews_for_classification.csv"
elif os.path.exists(default_path):
    data_src = default_path
else:
    st.error("No file uploaded and default file not found. Please upload a CSV.")
    st.stop()

with st.spinner("Loading data..."):
    df = load_data(data_src)

if df.empty:
    st.error("Loaded an empty DataFrame. Please check your file format.")
    st.stop()

# ==============================
# Column Detection (flexible to your CSV)
# ==============================
APP_COL = first_existing(df, ["name", "app", "application"])  # your file uses 'name'
COUNTRY_COL = first_existing(df, ["country", "Country", "COUNTRY"])  # your file uses 'country'
DATE_COL = first_existing(df, ["date", "created_at", "timestamp", "Date"])  # your file uses 'date'
RATING_COL = first_existing(df, ["stars", "rating", "score"])  # your file uses 'stars'

missing = [lbl for col, lbl in [(APP_COL, "App/Name"), (COUNTRY_COL, "Country"), (RATING_COL, "Rating/Stars")] if col is None]
if missing:
    st.error("Missing required columns: " + ", ".join(missing) + ". Make sure your CSV has columns like: name/app, country, stars/rating.")
    st.stop()

# ==============================
# Cleaning as requested (invalid names)
# ==============================
rows_before = len(df)
df, removed_bad = drop_invalid_names(df, APP_COL)

# Categories for memory/perf
for c in [APP_COL, COUNTRY_COL]:
    if c in df.columns:
        df[c] = df[c].astype("category")

# ==============================
# Performance Controls (optional)
# ==============================
with st.sidebar.expander("Performance Options"):
    sample_on = st.checkbox("Work on a sample (speed up big files)", value=False)
    sample_n = st.number_input("Sample size (rows)", min_value=100, value=5000, step=100)

if sample_on and len(df) > sample_n:
    df = df.sample(int(sample_n), random_state=42).reset_index(drop=True)

# ==============================
# Filters
# ==============================
app_opts = clean_options(df[APP_COL])
apps = st.sidebar.multiselect("App", options=app_opts, default=app_opts)

country_opts = clean_options(df[COUNTRY_COL])
countries = st.sidebar.multiselect("Country", options=country_opts, default=country_opts)

if DATE_COL in df.columns and pd.api.types.is_datetime64_any_dtype(df[DATE_COL]):
    dmin, dmax = pd.to_datetime(df[DATE_COL]).min(), pd.to_datetime(df[DATE_COL]).max()
    date_range = st.sidebar.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax)
    if isinstance(date_range, tuple) and len(date_range) == 2:
        dstart, dend = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    else:
        dstart, dend = dmin, dmax
else:
    dstart = dend = None

# Apply filters efficiently
mask = df[APP_COL].isin(apps) & df[COUNTRY_COL].isin(countries)
if dstart is not None:
    mask &= df[DATE_COL].between(dstart, dend)

with st.spinner("Applying filters and preparing results..."):
    f = df.loc[mask].copy()

# ==============================
# Header & KPIs
# ==============================
st.title("📱 App Reviews & Usage Dashboard")
st.caption("Analyze which apps have the most 5⭐ ratings, lowest ratings, and usage by country. Use the sidebar to filter.")

if f.empty:
    st.warning("No data for the selected filters.")
else:
    total_reviews = int(len(f))
    avg_rating = float(f[RATING_COL].mean()) if RATING_COL in f else 0.0
    five_star_count = int((f[RATING_COL] == 5).sum())
    most_used = f[APP_COL].value_counts().idxmax() if not f.empty else "-"

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Reviews", f"{total_reviews:,}")
    c2.metric("Average Rating", f"{avg_rating:.2f}")
    c3.metric("5⭐ Reviews", f"{five_star_count:,}")
    c4.metric("Most Used App", str(most_used))

with st.expander("Data quality note"):
    st.write(f"Rows removed due to invalid {APP_COL!r} (must start with a letter, only letters/numbers/spaces): **{removed_bad}** of **{rows_before}**.")

st.markdown("---")

# ==============================
# Tabs
# ==============================
tab1, tab2, tab3 = st.tabs(["Ratings Analysis", "Usage by Country", "Raw Data"])

# --- Tab 1: Ratings Analysis
with tab1:
    st.subheader("Which app has the most 5⭐ ratings, and which has the lowest average rating?")
    if f.empty:
        st.info("No data to display.")
    else:
        # Most 5-star ratings
        top5 = (
            f.loc[f[RATING_COL] == 5]
             .groupby(APP_COL, as_index=False)
             .size()
             .rename(columns={"size": "five_star_count"})
             .sort_values("five_star_count", ascending=False)
        )
        st.caption("Apps with most 5⭐ ratings")
        st.dataframe(top5, use_container_width=True)
        if not top5.empty:
            fig1 = px.bar(top5, x=APP_COL, y="five_star_count", title="Most 5⭐ Ratings by App")
            st.plotly_chart(fig1, use_container_width=True)

        # Lowest average rating
        avg_by_app = (
            f.groupby(APP_COL, as_index=False)[RATING_COL]
             .mean()
             .rename(columns={RATING_COL: "avg_rating"})
             .sort_values("avg_rating", ascending=True)
        )
        st.caption("Apps with lowest average rating")
        st.dataframe(avg_by_app, use_container_width=True)
        if not avg_by_app.empty:
            fig2 = px.bar(avg_by_app, x=APP_COL, y="avg_rating", title="Lowest Average Rating by App")
            st.plotly_chart(fig2, use_container_width=True)

# --- Tab 2: Usage by Country
with tab2:
    st.subheader("Most used apps based on country (review counts)")
    if f.empty:
        st.info("No data to display.")
    else:
        usage = (
            f.groupby([COUNTRY_COL, APP_COL], as_index=False)
             .size()
             .rename(columns={"size": "usage_count"})
             .sort_values([COUNTRY_COL, "usage_count"], ascending=[True, False])
        )
        st.dataframe(usage, use_container_width=True)
        if not usage.empty:
            fig = px.bar(usage, x=COUNTRY_COL, y="usage_count", color=APP_COL, barmode="group", title="App Usage by Country")
            st.plotly_chart(fig, use_container_width=True)

# --- Tab 3: Raw Data
with tab3:
    st.subheader("Filtered Raw Data")
    st.dataframe(f, use_container_width=True, height=420)
    csv_bytes = f.to_csv(index=False).encode("utf-8")
    st.download_button("Download filtered CSV", data=csv_bytes, file_name="filtered_reviews.csv", mime="text/csv")

st.markdown("---")
st.caption("Built with Streamlit · Plotly · Pandas — optimized with caching, safe filters, and spinners")
