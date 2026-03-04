import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px

# --- Color utilities ---
def _hex_to_rgb(hex_str: str):
    hex_str = hex_str.lstrip('#')
    return tuple(int(hex_str[i:i+2], 16) for i in (0, 2, 4))

def _rgb_to_hex(rgb):
    return '#{:02x}{:02x}{:02x}'.format(*rgb)

def lighten_hex(hex_str: str, amount: float) -> str:
    """
    Lighten a hex color by `amount` in [0, 1], by blending toward white.
    amount = 0 -> original color; amount = 1 -> white.
    """
    r, g, b = _hex_to_rgb(hex_str)
    # blend toward white
    r = int(r + (255 - r) * amount)
    g = int(g + (255 - g) * amount)
    b = int(b + (255 - b) * amount)
    return _rgb_to_hex((r, g, b))

st.set_page_config(page_title="Visually confirmed equipment losses", layout="wide")
st.title("Visually confirmed equipment losses (Ukraine vs Russia)")

# --- Load data ---
@st.cache_data(show_spinner=False)
def load_data(file_or_buffer):
    df = pd.read_csv(file_or_buffer)
    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    df = df.dropna(subset=["date"])
    df = df[df["country"].isin(["Russia", "Ukraine"])]
    return df

raw_df = load_data("updated_war_losses.csv")
raw_df = raw_df[raw_df["date"] >= pd.Timestamp("2022-02-24")]

# --- Establish full-range defaults ---
INVASION_START = pd.Timestamp("2022-02-24")
min_dt = INVASION_START.to_pydatetime()
max_dt = raw_df["date"].max().to_pydatetime()

# Keep slider state across reruns
if "date_range" not in st.session_state:
    st.session_state.date_range = (min_dt, max_dt)

cur_start, cur_end = st.session_state.date_range

# -------------------------
# IMPORTANT EVENTS
# -------------------------
EVENTS = {
    "Battle of Kyiv": (pd.Timestamp("2022-02-24"), pd.Timestamp("2022-04-02")),
    "Kharkiv Counteroffensive": (pd.Timestamp("2022-09-01"), pd.Timestamp("2022-10-01")),
    "Battle of Bakhmut": (pd.Timestamp("2022-05-01"), pd.Timestamp("2023-05-21")),
    "Avdiivka Offensive": (pd.Timestamp("2023-10-01"), pd.Timestamp("2024-02-17")),
    "Russian 2024 Winter Offensive": (pd.Timestamp("2024-01-01"), pd.Timestamp("2024-04-01")),
}

# -------------------------
# LAYOUT
# -------------------------
chart_col, menu_col = st.columns([4, 1])

with menu_col:
    menu_container = st.container()

    st.markdown("""
        <style>
        .menu-box {
            background-color: #FFFFFF;
            padding: 16px 12px;
            height: 650px;
            box-sizing: border-box;
        }
        </style>
    """, unsafe_allow_html=True)

    with menu_container:

        # Aggregation choice
        agg_choice = st.radio(
            "Aggregation",
            ["Daily", "Weekly", "Monthly"],
            index=2,
        )

        # Important event highlighting
        st.markdown("### Important events")

        selected_events = st.multiselect(
            "Select events to highlight",
            options=list(EVENTS.keys()),
        )

        st.markdown("### Zoom to event")
        zoom_choice = st.selectbox(
            "",
            ["None"] + list(EVENTS.keys()),
        )

    st.markdown("</div>", unsafe_allow_html=True)

# ----------------------------
# AGGREGATION
# ----------------------------
if agg_choice == "Daily":
    grouped = (
        raw_df
        .groupby(["country", "date"])
        .size()
        .reset_index(name="count")
        .rename(columns={"date": "time"})
    )
elif agg_choice == "Weekly":
    grouped = (
        raw_df
        .groupby(["country", pd.Grouper(key="date", freq="W-MON")])
        .size()
        .reset_index(name="count")
        .rename(columns={"date": "time"})
    )
else:
    grouped = (
        raw_df
        .groupby(["country", pd.Grouper(key="date", freq="MS")])
        .size()
        .reset_index(name="count")
        .rename(columns={"date": "time"})
    )

pivot_full = (
    grouped
    .pivot(index="time", columns="country", values="count")
    .fillna(0)
    .sort_index()
)

# Current view (slider default)
pivot_view = pivot_full[(pivot_full.index >= cur_start) & (pivot_full.index <= cur_end)]

# Extract series
ukraine = pivot_view["Ukraine"] if "Ukraine" in pivot_view.columns else pd.Series(0, index=pivot_view.index)
russia  = pivot_view["Russia"]  if "Russia" in pivot_view.columns else pd.Series(0, index=pivot_view.index)

ukr_y = ukraine.values
rus_y = -russia.values  # mirror

# ----------------------------
# HOVER TEXT
# ----------------------------
if agg_choice == "Weekly":
    iso_ukr = ukraine.index.isocalendar() if len(ukraine) else None
    iso_rus = russia.index.isocalendar() if len(russia) else None

    ukr_hover_text = [
        f"Week {w}, {y}<br>Ukraine: {int(v)}"
        for w, y, v in zip(iso_ukr.week, iso_ukr.year, ukr_y)
    ] if iso_ukr is not None else []

    rus_hover_text = [
        f"Week {w}, {y}<br>Russia: {int(abs(v))}"
        for w, y, v in zip(iso_rus.week, iso_rus.year, rus_y)
    ] if iso_rus is not None else []

elif agg_choice == "Monthly":
    ukr_hover_text = [
        f"{ts.strftime('%B %Y')}<br>Ukraine: {int(v)}"
        for ts, v in zip(ukraine.index, ukr_y)
    ]
    rus_hover_text = [
        f"{ts.strftime('%B %Y')}<br>Russia: {int(abs(v))}"
        for ts, v in zip(russia.index, rus_y)
    ]
else:
    ukr_hover_text = [
        f"{ts.strftime('%d-%m-%Y')}<br>Ukraine: {int(v)}"
        for ts, v in zip(ukraine.index, ukr_y)
    ]
    rus_hover_text = [
        f"{ts.strftime('%d-%m-%Y')}<br>Russia: {int(abs(v))}"
        for ts, v in zip(russia.index, rus_y)
    ]

# ----------------------------
# FIGURE CREATION
# ----------------------------
fig = go.Figure()

fig.add_trace(go.Scatter(
    x=ukraine.index, y=ukr_y,
    mode="lines",
    line=dict(width=0, color="#6ebbff"),
    fill="tozeroy",
    fillcolor="#6ebbff",
    name="Ukraine",
    text=ukr_hover_text,
    hovertemplate="%{text}<extra></extra>"
))

fig.add_trace(go.Scatter(
    x=russia.index, y=rus_y,
    mode="lines",
    line=dict(width=0, color="#ffb26e"),
    fill="tozeroy",
    fillcolor="#ffb26e",
    name="Russia",
    text=rus_hover_text,
    hovertemplate="%{text}<extra></extra>"
))

fig.add_annotation(xref="paper", yref="paper", x=0.03, y=0.82,
                   text="<b>UKRAINE</b>", showarrow=False,
                   font=dict(size=16), opacity=0.95)

fig.add_annotation(xref="paper", yref="paper", x=0.03, y=0.18,
                   text="<b>RUSSIA</b>", showarrow=False,
                   font=dict(size=16), opacity=0.95)

ymax = max(abs(ukr_y).max(), abs(rus_y).max(), 1)

# ----------------------------
# LANE ASSIGNMENT FOR LABELS
# ----------------------------
events_sorted = sorted(selected_events, key=lambda e: EVENTS[e][0])
lane_last_end = []
event_lane = {}

for ev in events_sorted:
    ev_start, ev_end = EVENTS[ev]
    placed = False
    for lane_idx, last_end in enumerate(lane_last_end):
        if ev_start > last_end:
            event_lane[ev] = lane_idx
            lane_last_end[lane_idx] = ev_end
            placed = True
            break
    if not placed:
        lane_idx = len(lane_last_end)
        event_lane[ev] = lane_idx
        lane_last_end.append(ev_end)

# ----------------------------
# EVENT SHADING + LABELS
# ----------------------------
base_y = ymax * 1.05
lane_step = ymax * 0.15

for ev in selected_events:
    ev_start, ev_end = EVENTS[ev]

    fig.add_vrect(
        x0=ev_start,
        x1=ev_end,
        fillcolor="grey",
        opacity=0.18,
        layer="below",
        line_width=0,
    )

    mid_date = ev_start + (ev_end - ev_start) / 2
    lane_idx = event_lane.get(ev, 0)
    label_y = base_y + lane_step * lane_idx

    fig.add_annotation(
        x=mid_date,
        y=label_y,
        text=ev,
        showarrow=False,
        font=dict(size=12),
        bgcolor="rgba(255,255,255,0.75)",
        borderwidth=0,
    )

    tick_gap = ymax * 0.05
    tick_len = ymax * 0.04
    tick_top = label_y - tick_gap
    tick_bottom = tick_top - tick_len

    for x_edge in (ev_start, ev_end):
        fig.add_shape(
            type="line",
            xref="x",
            yref="y",
            x0=x_edge,
            x1=x_edge,
            y0=tick_bottom,
            y1=tick_top,
            line=dict(color="rgba(0,0,0,0.4)", width=1),
            layer="above"
        )

# ----------------------------
# ZOOM TO EVENT
# ----------------------------
if zoom_choice != "None":
    z_start, z_end = EVENTS[zoom_choice]
    fig.update_xaxes(range=[z_start, z_end])
else:
    fig.update_xaxes(range=[cur_start, cur_end])

# ----------------------------
# AXES + LAYOUT
# ----------------------------
yticks = np.linspace(-ymax, ymax, 9)
yticktext = [str(int(abs(t))) for t in yticks]
top_label_y = base_y + lane_step * max(0, len(lane_last_end) - 1)
upper_limit = max(ymax * 1.1, top_label_y * 1.1)

fig.update_layout(
    yaxis=dict(
        tickvals=yticks,
        ticktext=yticktext,
        range=[-ymax * 1.1, upper_limit],
        zeroline=True,
        zerolinewidth=1,
        zerolinecolor="black",
    ),
    showlegend=False,
    height=600,
    margin=dict(l=20, r=20, t=60, b=10),
)

fig.update_xaxes(rangeslider=dict(visible=True, thickness=0.08))
fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.08)")

# ----------------------------
# DISPLAY CHART
# ----------------------------
with chart_col:
    chart = st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

# ============================================================
# NEW PART → READ CURRENT X-AXIS RANGE AND UPDATE STATS
# ============================================================
xrange = fig.layout.xaxis.range
stats_start = pd.to_datetime(xrange[0])
stats_end   = pd.to_datetime(xrange[1])

stats_view = pivot_full[(pivot_full.index >= stats_start) & (pivot_full.index <= stats_end)]

ukr = stats_view["Ukraine"] if "Ukraine" in stats_view.columns else pd.Series()
rus = stats_view["Russia"]  if "Russia" in stats_view.columns else pd.Series()

# --- use the SAME window for the icicle chart ---
active_start, active_end = stats_start, stats_end

st.divider()

# Filter to the active date range (same as visible main chart range)
icicle_df = raw_df[
    (raw_df["date"] >= active_start) &
    (raw_df["date"] <= active_end)
]


# --- DECIDE THE ACTIVE WINDOW, RELIABLY ---
if zoom_choice != "None":
    # If an event is selected, use its range for everything
    active_start, active_end = EVENTS[zoom_choice]
    # Also set the chart axes to the same range (keeps visuals consistent)
    fig.update_xaxes(range=[active_start, active_end])
else:
    # Fall back to your stored slider defaults (since there is no date widget, this is full range)
    active_start, active_end = pd.Timestamp(cur_start), pd.Timestamp(cur_end)
    fig.update_xaxes(range=[active_start, active_end])

# --- USE active_start/active_end EVERYWHERE BELOW ---
pivot_view = pivot_full[(pivot_full.index >= active_start) & (pivot_full.index <= active_end)]

# Extract series
ukraine = pivot_view["Ukraine"] if "Ukraine" in pivot_view.columns else pd.Series(0, index=pivot_view.index)
russia  = pivot_view["Russia"]  if "Russia"  in pivot_view.columns else pd.Series(0, index=pivot_view.index)
ukr_y = ukraine.values
rus_y = -russia.values  # mirror

# ----------------------------
# STATISTICS SECTION
# ----------------------------
st.markdown("### Statistics for the visible date range")

#data points
total_ukr = int(ukr.sum())
total_rus = int(rus.sum())
difference = abs(total_rus - total_ukr)
peak_ukr_month = ukr.idxmax().strftime("%Y-%m") if len(ukr) else "-"
peak_rus_month = rus.idxmax().strftime("%Y-%m") if len(rus) else "-"
avg_ukr = round(ukr.mean(), 2) if len(ukr) else 0
avg_rus = round(rus.mean(), 2) if len(rus) else 0
ratio = round(total_rus / total_ukr, 2) if total_ukr > 0 else None

# Helper functions
stats_df = raw_df[
    (raw_df["date"] >= active_start) & (raw_df["date"] <= active_end)
].dropna(subset=["country"])

def peak_loss_day(df, country: str):
    """Return (day, count) for the heaviest-loss day for `country` within df."""
    if df.empty:
        return None, 0
    daily = (
        df.assign(day=df["date"].dt.normalize())
        .groupby(["country", "day"])
        .size()
        .reset_index(name="n")
    )
    d = daily[daily["country"] == country]
    if d.empty:
        return None, 0
    row = d.loc[d["n"].idxmax()]
    return row["day"], int(row["n"])

def top_manufacturer(df, country: str):
    """Return (manufacturer, count) for the most common manufacturer for `country`."""
    need_cols = {"manufacturer", "country"}
    if df.empty or not need_cols.issubset(df.columns):
        return None, 0
    counts = (
        df.dropna(subset=["manufacturer"])
        .groupby(["country", "manufacturer"])
        .size()
        .reset_index(name="n")
    )
    d = counts[counts["country"] == country]
    if d.empty:
        return None, 0
    row = d.loc[d["n"].idxmax()]
    return str(row["manufacturer"]), int(row["n"])

bar_col_rus, rus_kpi, donut_chart, ukr_kpi, bar_col_ukr = st.columns([1, 1, 1.2, 1, 1])

with donut_chart:
    if total_ukr == 0 and total_rus == 0:
        st.info("No losses in the selected date range.")
    else:
        donut_colors = ["#6ebbff", "#ffb26e"]  # Ukraine, Russia to match the theme
        st.markdown("Ratio of losses between Russia and Ukraine")
        fig_donut = go.Figure(
            go.Pie(
                labels=["Ukraine", "Russia"],
                values=[total_ukr, total_rus],
                hole=0.60,
                sort=False,
                direction="clockwise",
                marker=dict(colors=donut_colors, line=dict(color="white", width=1)),
                textinfo="label+percent",
                textposition="inside",
                hovertemplate="%{label}<br>Total: %{value:,}<br>%{percent}<extra></extra>",
                showlegend=False,
                pull=[0, 0]  # could set a small pull for the larger slice if desired
            )
        )
        fig_donut.update_layout(
            margin=dict(l=0, r=0, t=0, b=0),
            height=200,
            annotations=[
                dict(
                    text=f"{(total_ukr+total_rus):,}<br><span style='font-size:12px;color:#666'>Total</span>",
                    showarrow=False,
                    font=dict(size=16)
                )
            ]
        )
        st.plotly_chart(fig_donut, use_container_width=True, config={"displayModeBar": False})



ukr_peak_day, ukr_peak_n = peak_loss_day(stats_df[stats_df["country"] == "Ukraine"], "Ukraine")
rus_peak_day, rus_peak_n = peak_loss_day(stats_df[stats_df["country"] == "Russia"], "Russia")

ukr_top_manu, ukr_manu_n = top_manufacturer(stats_df[stats_df["country"] == "Ukraine"], "Ukraine")
rus_top_manu, rus_manu_n = top_manufacturer(stats_df[stats_df["country"] == "Russia"], "Russia")


# In case there is no data in the selected range
ukr_value = f"{ukr_peak_n:,}" if ukr_peak_n else "-"
rus_value = f"{rus_peak_n:,}" if rus_peak_n else "-"


def fmt_date(d):
    return d.strftime("%d-%m-%Y") if d is not None else "-"

#kpi for ukr
with ukr_kpi:
    #total losses
    st.metric("Total losses for Ukraine:", f"{total_ukr:,}")
    #heaviest loss day
    st.metric(
        "Highest single-day losses — Ukraine",
        ukr_value,
        delta=f"on {fmt_date(ukr_peak_day)}" if ukr_peak_day else None
    )
    #most common manufacturer
    st.metric("Most common manufacturer for Ukraine:", ukr_top_manu or "-")

#kpi for rus
with rus_kpi:
    #total losses
    st.metric("Total losses for Russia:", f"{total_rus:,}")
    #heaviest loss day
    st.metric(
        "Highest single-day losses — Russia",
        rus_value,
        delta=f"on {fmt_date(rus_peak_day)}" if rus_peak_day else None
    )
    #most common manufacturer
    st.metric("Most common manufacturer for Russia:", rus_top_manu or "-")



# Filter to the active date range (same window used elsewhere in the app)
equip_df = raw_df[
    (raw_df["date"] >= active_start) &
    (raw_df["date"] <= active_end)
]

# Count occurrences per (country, equipment)
equip_counts = (
    equip_df
    .dropna(subset=["country", "supertype"])
    .groupby(["country", "supertype"])
    .size()
    .reset_index(name="count")
)


def render_top5(country: str, color: str):
    dfc = equip_counts[equip_counts["country"] == country]
    if dfc.empty:
        st.caption("No equipment observations in the selected range.")
        return

    # Top 5 by count; sort ascending for a clean horizontal bar order
    top5 = dfc.nlargest(5, "count").sort_values("count")

    # Build the text we want to show inside each bar: "Equipment — Count"
    top5["bar_text"] = top5["supertype"].astype(str) + " — " + top5["count"].astype(str)

    fig_top5 = px.bar(
        top5,
        x="count",
        y="supertype",
        orientation="h",
        color_discrete_sequence=[color],
        text="bar_text",  # use the composed label
    )

    # Put text inside; horizontally center it, vertically middle (default for h-bar)
    fig_top5.update_traces(
        textposition="auto",
        insidetextanchor="start",   # "start" or "end" also work
        #textfont_color="white",      # better contrast on colored bars
        cliponaxis=False             # ensures long text isn't clipped at the axis edge
    )

    # Clean up: hide y-axis tick labels since we already draw them inside bars
    fig_top5.update_yaxes(showticklabels=False)

    fig_top5.update_layout(
        title="",
        margin=dict(l=0, r=0, t=6, b=0),
        height=max(220, 36 * len(top5) + 50),
        xaxis_title="Count",
        yaxis_title=None,
        showlegend=False,
        font=dict(size=11)
    )

    st.plotly_chart(fig_top5, use_container_width=True, config={"displayModeBar": False})


# Two columns: Ukraine (left) and Russia (right)
#bar_col_ukr, bar_col_rus = st.columns(2)

with bar_col_ukr:
    st.markdown("<h5 style='white-space:nowrap; font-size:12px;'>Top 5 most commonly lost equipment — Ukraine</h5>", unsafe_allow_html=True)
    render_top5("Ukraine", "#6ebbff")

with bar_col_rus:
    st.markdown("<h5 style='white-space:nowrap; font-size:12px;'>Top 5 most commonly lost equipment — Russia</h5>", unsafe_allow_html=True)
    render_top5("Russia", "#ffb26e")





# -------------------------------
# ICICLE CHART
# -------------------------------
st.divider()
st.markdown("### Icicle breakdown of losses")
st.caption("This icicle chart shows a break down of the losses in the order country of origin -> manufacturer -> super type -> type -> spicific model")

# Filter to selected date range
icicle_df = raw_df[
    (raw_df["date"] >= active_start) &
    (raw_df["date"] <= active_end)
]

# Ensure required hierarchy columns exist & drop rows with missing levels
hierarchy_cols = ["country", "manufacturer", "supertype", "equipment", "model"]
icicle_df = icicle_df.dropna(subset=hierarchy_cols)

# --- Fixed roll-up configuration ---
rollup_enabled = True
rollup_levels = ["manufacturer", "supertype", "equipment", "model"]
rollup_mode = "Min % of parent"
min_pct = 10.0  # locked to 10%
min_count = 0   # not used
top_n = 0       # not used
max_icicle_depth  = 6          # locked: max depth
icicle_color_by   = "country"  # locked: color by country


# Aggregate counts per full path to avoid duplicate rows
# (Each row is one observation; we count observations per branch)
@st.cache_data(show_spinner=False)
def icicle_agg(df):
    return (
        df.groupby(hierarchy_cols)
          .size()
          .reset_index(name="count")
    )



@st.cache_data(show_spinner=False)
def rollup_small(df: pd.DataFrame,
                 level: str,
                 mode: str = "Min count per parent",
                 min_count: int = 3,
                 min_pct: float = 1.0,
                 top_n: int = 10) -> pd.DataFrame:
    """
    Replace values at `level` with 'Other' when their size is below the chosen threshold.
    Threshold is evaluated PER PARENT PATH (i.e., for each combination of higher levels).
    Deeper labels are preserved; only `level` is remapped.
    """
    hierarchy_cols = ["country", "manufacturer", "supertype", "equipment", "model"]
    assert level in hierarchy_cols, f"Invalid level: {level}"

    # Parents = all levels above the chosen level, in order.
    level_idx = hierarchy_cols.index(level)
    parent_cols = hierarchy_cols[:level_idx]

    # Count nodes per (parents + level)
    counts = (
        df.groupby(parent_cols + [level])
          .size()
          .reset_index(name="n")
    )

    if mode == "Min count per parent":
        small = counts[counts["n"] < min_count]
    elif mode == "Min % of parent":
        # Compute percent per parent group
        totals = counts.groupby(parent_cols)["n"].transform("sum")
        counts["pct"] = counts["n"] / totals
        small = counts[counts["pct"] < (min_pct / 100.0)]
    else:  # "Keep top N per parent"
        counts["rank"] = counts.groupby(parent_cols)["n"].rank(method="first", ascending=False)
        small = counts[counts["rank"] > top_n]

    # Keys of small groups for a merge-based flag
    small_keys = small[parent_cols + [level]].drop_duplicates()

    # Flag rows that belong to a small group, then remap only the chosen level
    flagged = df.merge(small_keys.assign(__small=True),
                       on=parent_cols + [level],
                       how="left")
    df2 = df.copy()
    df2[level] = np.where(flagged["__small"].fillna(False), "Other", df[level])
    return df2

@st.cache_data(show_spinner=False)
def rollup_small_multi(df: pd.DataFrame,
                       levels: list,
                       mode: str,
                       min_count: int,
                       min_pct: float,
                       top_n: int) -> pd.DataFrame:
    """
    Apply roll-up on all requested levels (below 'country') IN SEQUENCE,
    from higher to lower levels: manufacturer → supertype → equipment → model.
    """
    ordered = ["manufacturer", "supertype", "equipment", "model"]
    to_apply = [lvl for lvl in ordered if lvl in levels]

    for lvl in to_apply:
        df = rollup_small(df, lvl, mode, min_count, min_pct, top_n)
    return df

# Apply multi-level roll-up with fixed settings
agg_df = rollup_small_multi(icicle_df, rollup_levels, rollup_mode, min_count, min_pct, top_n)
agg = agg_df.groupby(hierarchy_cols).size().reset_index(name="count")

@st.cache_data(show_spinner=False)
def icicle_prepare(df: pd.DataFrame,
                   rollup_enabled: bool,
                   rollup_levels: list,
                   rollup_mode: str,
                   min_count: int,
                   min_pct: float,
                   top_n: int) -> pd.DataFrame:
    """
    Filtered df → optional multi-level roll-up → aggregate for icicle.
    """
    if rollup_enabled and rollup_levels:
        df = rollup_small_multi(df, rollup_levels, rollup_mode, min_count, min_pct, top_n)

    hierarchy_cols = ["country", "manufacturer", "supertype", "equipment", "model"]
    agg = (
        df.groupby(hierarchy_cols)
          .size()
          .reset_index(name="count")
    )
    return agg

agg = icicle_prepare(
    icicle_df,
    rollup_enabled=rollup_enabled,
    rollup_levels=rollup_levels,
    rollup_mode=rollup_mode,
    min_count=min_count,
    min_pct=min_pct,
    top_n=top_n
)

# Build icicle chart
# Palette: keep your existing theme (blue for Ukraine, orange for Russia) when coloring by country
color_map = {"Ukraine": "#6ebbff", "Russia": "#ffb26e"}

fig_icicle = px.icicle(
    agg,
    path=["country", "manufacturer", "supertype", "equipment", "model"],
    values="count",
    color=icicle_color_by,
    color_discrete_map=color_map if icicle_color_by == "country" else None
)

# Improve readability and match your layout style
fig_icicle.update_traces(
    root_color="#B7B7B7",
    tiling={"pad": 2},
    textinfo="label+value"  # show label and observation count
)
fig_icicle.update_traces(maxdepth=max_icicle_depth)

fig_icicle.update_layout(
    height=650,
    margin=dict(l=10, r=10, t=10, b=10),
    # Keep Streamlit vibe: no mode bar
)


# ---- NEW (robust): progressively lighten color per depth ----
if fig_icicle.data:  # ensure we have a trace
    trace = fig_icicle.data[0]

    # Prefer ids/parents (unique) over labels/parents (labels can repeat)
    ids = list(getattr(trace, "ids", []))
    parents = list(getattr(trace, "parents", []))

    # If ids are missing (shouldn't happen with px.icicle), fall back to labels
    if not ids:
        ids = list(trace.labels)  # fallback
        parents = list(trace.parents)

    n = len(ids)
    if n > 0 and len(parents) == n:
        # Build an index from id -> position
        id_to_idx = {ids[i]: i for i in range(n)}

        # Compute depths by walking parent chain
        depths = [0] * n
        for i in range(n):
            d = 0
            p = parents[i]
            # Parent values are "" for root; sometimes None—handle both
            while p not in (None, ""):
                j = id_to_idx.get(p)
                if j is None:
                    # Unexpected: parent not found; break to avoid infinite loop
                    break
                d += 1
                p = parents[j]
            depths[i] = d

        # Lightening parameters
        step = 0.14                      # how much to lighten per level
        cap = 0.70                       # never lighten beyond 70%
        light_amount = [min(step * d, cap) for d in depths]

        # Determine base colors: country hue at the top, propagated down
        color_map = {"Ukraine": "#6ebbff", "Russia": "#ffb26e"}
        base_colors = ["#888888"] * n

        # First pass: assign for roots (depth==0)
        for i in range(n):
            if depths[i] == 0 and icicle_color_by == "country":
                # ids for roots are the country names in your path
                base_colors[i] = color_map.get(ids[i], "#888888")

        # Second pass: propagate base color down the tree
        for i in range(n):
            if base_colors[i] == "#888888":
                # Walk up until we find an ancestor that has a non-default base
                p = parents[i]
                while p not in (None, ""):
                    j = id_to_idx.get(p)
                    if j is None:
                        break
                    if base_colors[j] != "#888888":
                        base_colors[i] = base_colors[j]
                        break
                    p = parents[j]

        # Utilities for lightening
        def _hex_to_rgb(hex_str: str):
            h = hex_str.lstrip("#")
            return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

        def _rgb_to_hex(rgb):
            return "#{:02x}{:02x}{:02x}".format(*rgb)

        def lighten_hex(hex_str: str, amount: float) -> str:
            """Blend the color toward white by `amount` in [0,1]."""
            r, g, b = _hex_to_rgb(hex_str)
            r = int(r + (255 - r) * amount)
            g = int(g + (255 - g) * amount)
            b = int(b + (255 - b) * amount)
            return _rgb_to_hex((r, g, b))

        new_colors = [
            lighten_hex(base_colors[i], light_amount[i]) for i in range(n)
        ]

        # Apply only if sizes match
        fig_icicle.update_traces(marker=dict(colors=new_colors))


# Render
st.plotly_chart(fig_icicle, use_container_width=True, config={"displayModeBar": False})