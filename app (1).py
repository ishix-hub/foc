"""
Flight Delay Root-Cause Dashboard
Reads directly from Airline_Delay_Cause_Top25_2022-2024.xlsx ('Data' sheet)
Run locally:  streamlit run app.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px

st.set_page_config(page_title="Flight Delay Root-Cause Dashboard", layout="wide")

DATA_FILE = "Airline_Delay_Cause_Top25_2022-2024.xlsx"

# ---------- Load data ----------
@st.cache_data
def load_data(file):
    df = pd.read_excel(file, sheet_name="Data")
    # keep only rows with usable ratios
    df = df[df["arr_del15"] > 0].copy()
    return df

uploaded = None
try:
    df = load_data(DATA_FILE)
except FileNotFoundError:
    st.warning("Couldn't find the Excel file next to app.py — upload it below.")
    uploaded = st.file_uploader("Upload Airline_Delay_Cause_Top25_2022-2024.xlsx", type="xlsx")
    if uploaded is None:
        st.stop()
    df = load_data(uploaded)

MIN_VOLUME = 50000  # threshold used to flag small-sample carriers, matches the Excel analysis

# ---------- Header ----------
st.title("✈️ Flight Delay Root-Cause Dashboard")
st.caption("Top 25 U.S. airports · 2022–2024 · Source: US DOT / Bureau of Transportation Statistics")

# ---------- Sidebar filters ----------
st.sidebar.header("Filters")
years = st.sidebar.multiselect("Year", sorted(df["year"].unique()), default=sorted(df["year"].unique()))
airports = st.sidebar.multiselect("Airport", sorted(df["airport_name"].unique()))
carriers_all = sorted(df["carrier_name"].unique())
carrier_sel = st.sidebar.selectbox("Focus airline (for detail views)", carriers_all,
                                    index=carriers_all.index("Southwest Airlines") if "Southwest Airlines" in carriers_all else 0)
only_major = st.sidebar.checkbox(f"Major carriers only (≥{MIN_VOLUME:,} delayed flights)", value=True)

fdf = df[df["year"].isin(years)]
if airports:
    fdf = fdf[fdf["airport_name"].isin(airports)]

# ---------- KPI row ----------
total_flights = fdf["arr_flights"].sum()
total_delayed = fdf["arr_del15"].sum()
total_controllable = fdf["controllable_ct"].sum()
pct_delayed = total_delayed / total_flights if total_flights else 0
pct_controllable = total_controllable / total_delayed if total_delayed else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total flights", f"{total_flights:,.0f}")
c2.metric("Total delayed (15+ min)", f"{total_delayed:,.0f}")
c3.metric("% of flights delayed", f"{pct_delayed:.1%}")
c4.metric("% of delay that's controllable", f"{pct_controllable:.1%}")

st.divider()

# ---------- Section 1: Airline ranking ----------
st.subheader("1. Which airlines have the most fixable delay problem?")

airline_summary = (
    fdf.groupby("carrier_name")
    .agg(controllable_ct=("controllable_ct", "sum"), arr_del15=("arr_del15", "sum"))
    .reset_index()
)
airline_summary["controllable_ratio"] = airline_summary["controllable_ct"] / airline_summary["arr_del15"]

if only_major:
    airline_summary = airline_summary[airline_summary["arr_del15"] >= MIN_VOLUME]

airline_summary = airline_summary.sort_values("controllable_ratio", ascending=False)

fig1 = px.bar(
    airline_summary, x="controllable_ratio", y="carrier_name", orientation="h",
    labels={"controllable_ratio": "% of delays that are controllable", "carrier_name": ""},
    text=airline_summary["controllable_ratio"].map(lambda x: f"{x:.1%}"),
)
fig1.update_layout(yaxis=dict(categoryorder="total ascending"), xaxis_tickformat=".0%", height=500)
st.plotly_chart(fig1, use_container_width=True)

if not airline_summary.empty:
    best = airline_summary.iloc[0]
    worst = airline_summary.iloc[-1]
    st.info(
        f"Among {'major ' if only_major else ''}carriers in the current filter, "
        f"**{best['carrier_name']}** has the highest controllable-delay share "
        f"({best['controllable_ratio']:.1%}), and **{worst['carrier_name']}** the lowest "
        f"({worst['controllable_ratio']:.1%}) — a {(best['controllable_ratio']-worst['controllable_ratio'])*100:.1f}-point gap."
    )

st.divider()

# ---------- Section 2: Airline x airport ----------
st.subheader(f"2. Is {carrier_sel}'s delay problem airline-wide or airport-specific?")

carrier_df = fdf[fdf["carrier_name"] == carrier_sel]
airport_summary = (
    carrier_df.groupby("airport_name")
    .agg(controllable_ct=("controllable_ct", "sum"), arr_del15=("arr_del15", "sum"))
    .reset_index()
)
airport_summary = airport_summary[airport_summary["arr_del15"] > 0]
airport_summary["controllable_ratio"] = airport_summary["controllable_ct"] / airport_summary["arr_del15"]
airport_summary = airport_summary.sort_values("controllable_ratio", ascending=False)

fig2 = px.bar(
    airport_summary, x="controllable_ratio", y="airport_name", orientation="h",
    labels={"controllable_ratio": "% controllable", "airport_name": ""},
    text=airport_summary["controllable_ratio"].map(lambda x: f"{x:.1%}"),
)
fig2.update_layout(yaxis=dict(categoryorder="total ascending"), xaxis_tickformat=".0%", height=550)
st.plotly_chart(fig2, use_container_width=True)

if not airport_summary.empty:
    spread = airport_summary["controllable_ratio"].max() - airport_summary["controllable_ratio"].min()
    st.info(
        f"{carrier_sel}'s controllable-delay ratio ranges from "
        f"{airport_summary['controllable_ratio'].min():.1%} at {airport_summary.iloc[-1]['airport_name']} "
        f"to {airport_summary['controllable_ratio'].max():.1%} at {airport_summary.iloc[0]['airport_name']} "
        f"— a {spread*100:.1f}-point spread across airports."
    )

st.divider()

# ---------- Section 3: Year trend ----------
st.subheader("3. Trend over time (2022–2024)")

trend_carriers = st.multiselect(
    "Compare carriers", carriers_all,
    default=[c for c in ["Southwest Airlines", "Republic Airline"] if c in carriers_all]
)

if trend_carriers:
    trend_df = df[df["carrier_name"].isin(trend_carriers)]
    yearly = (
        trend_df.groupby(["year", "carrier_name"])
        .agg(arr_del15=("arr_del15", "sum"), arr_flights=("arr_flights", "sum"))
        .reset_index()
    )
    yearly["pct_delayed"] = yearly["arr_del15"] / yearly["arr_flights"]

    fig3 = px.line(
        yearly, x="year", y="pct_delayed", color="carrier_name", markers=True,
        labels={"pct_delayed": "% of flights delayed", "year": "Year", "carrier_name": "Airline"},
    )
    fig3.update_layout(yaxis_tickformat=".0%", xaxis=dict(dtick=1))
    st.plotly_chart(fig3, use_container_width=True)

st.divider()

# ---------- Section 4: What-if slider ----------
st.subheader("4. What-if: controllable delay reduction")

whatif_carrier = st.selectbox("Airline for scenario", carriers_all,
                               index=carriers_all.index(carrier_sel) if carrier_sel in carriers_all else 0)
reduction_pct = st.slider("Reduction in controllable delay minutes", 0, 60, 20, step=5, format="%d%%")

wc_df = df[df["carrier_name"] == whatif_carrier]
total_controllable_min = wc_df["controllable_delay_min"].sum()
total_hours = total_controllable_min / 60
saved_hours = total_hours * (reduction_pct / 100)

c1, c2, c3 = st.columns(3)
c1.metric("Total controllable delay (hrs, 2022–24)", f"{total_hours:,.0f}")
c2.metric(f"Hours saved at {reduction_pct}% cut", f"{saved_hours:,.0f}")
c3.metric("Remaining controllable delay (hrs)", f"{total_hours - saved_hours:,.0f}")

st.caption(
    "This mirrors the Data Table / Goal Seek what-if analysis built in the Excel workbook — "
    "move the slider to test different reduction scenarios interactively."
)
