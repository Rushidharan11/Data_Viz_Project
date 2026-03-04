import dash
from dash import dcc, html, Input, Output
from dash.exceptions import PreventUpdate
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from functools import lru_cache
import math
from dash.exceptions import PreventUpdate  # ⬅ NEW

def nice_ticks(max_value, target_ticks=5):
    """
    Generate symmetric, round tick values for +/- max_value.
    """
    if max_value <= 0:
        return np.array([0])

    magnitude = 10 ** math.floor(math.log10(max_value))
    residual = max_value / magnitude

    if residual < 1.5:
        step = 0.2 * magnitude
    elif residual < 3:
        step = 0.5 * magnitude
    elif residual < 7:
        step = 1 * magnitude
    else:
        step = 2 * magnitude

    nice_max = math.ceil(max_value / step) * step

    ticks = np.arange(-nice_max, nice_max + step, step)
    return ticks

# ==========================================================
# ------------------ COLOR UTILITIES -----------------------
# ==========================================================

def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

def _rgb_to_hex(rgb):
    return '#{:02x}{:02x}{:02x}'.format(*rgb)

def lighten_hex(hex_str, amount):
    r, g, b = _hex_to_rgb(hex_str)
    r = int(r + (255 - r) * amount)
    g = int(g + (255 - g) * amount)
    b = int(b + (255 - b) * amount)
    return _rgb_to_hex((r, g, b))


UA_COLOR = "#6ebbff"
RU_COLOR = "#ffb26e"
COLOR_MAP = {"Ukraine": UA_COLOR, "Russia": RU_COLOR}

# ==========================================================
# -------------------- IMPORTANT EVENTS --------------------
# ==========================================================

EVENTS = {
    "Battle of Kyiv": (pd.Timestamp("2022-02-24"), pd.Timestamp("2022-04-02")),
    "Kharkiv Counteroffensive": (pd.Timestamp("2022-09-01"), pd.Timestamp("2022-10-01")),
    "Battle of Bakhmut": (pd.Timestamp("2022-05-01"), pd.Timestamp("2023-05-21")),
    "Avdiivka Offensive": (pd.Timestamp("2023-10-01"), pd.Timestamp("2024-02-17")),
    "Russian 2024 Winter Offensive": (pd.Timestamp("2024-01-01"), pd.Timestamp("2024-04-01")),
}

# ==========================================================
# ----------------------- DATA -----------------------------
# ==========================================================

@lru_cache
def load_data():
    df = pd.read_csv("updated_war_losses.csv")
    df["date"] = pd.to_datetime(df["date"], dayfirst=True, errors="coerce")
    df = df.dropna(subset=["date"])
    df = df[df["country"].isin(["Ukraine", "Russia"])]
    df = df[df["date"] >= pd.Timestamp("2022-02-24")]
    return df


raw_df = load_data()
MIN_DATE = raw_df["date"].min()
MAX_DATE = raw_df["date"].max()

# ==========================================================
# --------------------- AGGREGATION ------------------------
# ==========================================================

def aggregate(df, mode):
    if mode == "Daily":
        grouped = (
            df.groupby(["country", "date"])
              .size()
              .reset_index(name="count")
              .rename(columns={"date": "time"})
        )
    elif mode == "Weekly":
        grouped = (
            df.groupby(["country", pd.Grouper(key="date", freq="W-MON")])
              .size()
              .reset_index(name="count")
              .rename(columns={"date": "time"})
        )
    else:  # Monthly
        grouped = (
            df.groupby(["country", pd.Grouper(key="date", freq="MS")])
              .size()
              .reset_index(name="count")
              .rename(columns={"date": "time"})
        )

    pivot = (
        grouped
        .pivot(index="time", columns="country", values="count")
        .fillna(0)
        .sort_index()
    )
    return pivot

# Cache pivots per aggregation level
@lru_cache
def get_pivot(mode: str):
    return aggregate(raw_df, mode)

# ==========================================================
# ------------------- ACTIVE WINDOW ------------------------
# ==========================================================

def get_active_window(zoom_event, relayout_data):
    # 1) Zoom to event overrides everything
    if zoom_event != "None":
        return EVENTS[zoom_event]

    # 2) If user changed slider/zoom, use that
    if relayout_data:
        if "xaxis.range[0]" in relayout_data and "xaxis.range[1]" in relayout_data:
            start = pd.to_datetime(relayout_data["xaxis.range[0]"])
            end = pd.to_datetime(relayout_data["xaxis.range[1]"])
            return start, end
        if "xaxis.range" in relayout_data:
            start = pd.to_datetime(relayout_data["xaxis.range"][0])
            end = pd.to_datetime(relayout_data["xaxis.range"][1])
            return start, end

    # 3) Fallback to full range
    return MIN_DATE, MAX_DATE

# ==========================================================
# -------------------- MAIN CHART --------------------------
# ==========================================================

def build_main_chart(pivot, selected_events, initial_start, initial_end):
    ukr = pivot["Ukraine"] if "Ukraine" in pivot else pd.Series(0, index=pivot.index)
    rus = pivot["Russia"] if "Russia" in pivot else pd.Series(0, index=pivot.index)

    ukr_y = ukr.values
    rus_y = -rus.values

    fig = go.Figure()

    # Main mirrored areas
    fig.add_trace(go.Scatter(
        x=ukr.index,
        y=ukr_y,
        fill="tozeroy",
        line=dict(width=0, color=UA_COLOR),
        fillcolor=UA_COLOR,
        name="Ukraine",
    ))

    fig.add_trace(go.Scatter(
        x=rus.index,
        y=rus_y,
        fill="tozeroy",
        line=dict(width=0, color=RU_COLOR),
        fillcolor=RU_COLOR,
        name="Russia",
    ))

    ymax = max(abs(ukr_y).max(), abs(rus_y).max(), 1)

    # Fixed “UKRAINE” / “RUSSIA” labels on the left
    fig.add_annotation(
        xref="paper", yref="paper", x=0.03, y=0.82,
        text="<b>UKRAINE</b>", showarrow=False,
        font=dict(size=16), opacity=0.95
    )
    fig.add_annotation(
        xref="paper", yref="paper", x=0.03, y=0.18,
        text="<b>RUSSIA</b>", showarrow=False,
        font=dict(size=16), opacity=0.95
    )

    # ---------- lane assignment for stacked event labels ----------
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

    base_y = ymax * 1.05
    lane_step = ymax * 0.15

    # ---------- shaded bands + label annotations (with white background) ----------
    # (keep exactly your previous look)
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

    # ---------- nice symmetric Y ticks ----------
    ticks = nice_ticks(ymax)
    tick_text = [str(int(abs(v))) for v in ticks]
    nice_max = max(abs(ticks)) if len(ticks) else ymax

    top_label_y = base_y + lane_step * max(0, len(lane_last_end) - 1)

    upper_limit = max(nice_max * 1.15, top_label_y * 1.1)
    lower_limit = -nice_max * 1.15

    # ---------- invisible clickable regions for each event ----------
    # These sit ON TOP of the chart and vrects and capture clicks anywhere in the time band.
    for ev in selected_events:
        ev_start, ev_end = EVENTS[ev]

        fig.add_trace(go.Scatter(
            x=[ev_start, ev_start, ev_end, ev_end],
            y=[lower_limit, upper_limit, upper_limit, lower_limit],
            mode="lines",
            line=dict(width=0),
            fill="toself",
            fillcolor="rgba(0,0,0,0)",  # fully transparent but clickable
            customdata=[ev] * 4,        # event name for callback
            hoverinfo="skip",
            showlegend=False,
        ))

    fig.update_layout(
        yaxis=dict(
            tickmode="array",
            tickvals=ticks,
            ticktext=tick_text,
            range=[lower_limit, upper_limit],
            zeroline=True,
            zerolinewidth=1,
            zerolinecolor="black",
        ),
        showlegend=False,
        height=600,
        margin=dict(l=20, r=20, t=60, b=10),
        clickmode="event+select",  # ensure clickData is emitted
    )

    # X axis (range + slider, only horizontal gridlines)
    fig.update_xaxes(
        showgrid=False,
        range=[initial_start, initial_end],
        rangeslider=dict(visible=True, thickness=0.08),
    )
    fig.update_yaxes(showgrid=True, gridcolor="rgba(0, 0, 0, 0.08)")

    apply_common_font(fig)
    remove_chart_background(fig)
    return fig

# ==========================================================
# ----------------- ICICLE ROLL-UP HELPERS -----------------
# ==========================================================

hierarchy_cols = ["country", "manufacturer", "supertype", "equipment", "model"]

# --- Fixed roll-up configuration (global, done once) ---
ROLLUP_ENABLED   = True
ROLLUP_LEVELS    = ["manufacturer", "supertype", "equipment", "model"]
ROLLUP_MODE      = "Min % of parent"
ROLLUP_MIN_PCT   = 10.0   # 10% of parent threshold
ROLLUP_MIN_COUNT = 0      # not used in this mode
ROLLUP_TOP_N     = 0      # not used in this mode

@lru_cache
def get_rolled_df():
    """
    Precompute the roll-up ONCE on the full dataset.
    Later, we only filter by date and aggregate.
    """
    df = raw_df.dropna(subset=hierarchy_cols)
    if ROLLUP_ENABLED:
        df = rollup_small_multi(
            df,
            levels=ROLLUP_LEVELS,
            mode=ROLLUP_MODE,
            min_count=ROLLUP_MIN_COUNT,
            min_pct=ROLLUP_MIN_PCT,
            top_n=ROLLUP_TOP_N,
        )
    return df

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

    agg = (
        df.groupby(hierarchy_cols)
          .size()
          .reset_index(name="count")
    )
    return agg

# ==========================================================
# --------------------- ICICLE ------------------------------
# ==========================================================

def build_icicle(df):
    # df is already rolled-up; just drop missing hierarchy levels
    df = df.dropna(subset=hierarchy_cols)

    # Aggregate counts per full path
    agg = (
        df.groupby(hierarchy_cols)
          .size()
          .reset_index(name="count")
    )

    if agg.empty:
        fig = go.Figure()
        fig.update_layout(
            height=650,
            margin=dict(l=10, r=10, t=10, b=10),
        )
        apply_common_font(fig)
        remove_chart_background(fig)
        return fig

    icicle_color_by  = "country"
    max_icicle_depth = 6

    # Build icicle chart
    fig = px.icicle(
        agg,
        path=hierarchy_cols,
        values="count",
        color=icicle_color_by,
        color_discrete_map=COLOR_MAP if icicle_color_by == "country" else None,
    )

    fig.update_traces(
        root_color="#B7B7B7",
        tiling={"pad": 2},
        textinfo="label+value",
        maxdepth=max_icicle_depth,
    )

    # ---- progressive lightening by depth (same as before) ----
    if fig.data:
        trace = fig.data[0]
        ids = list(getattr(trace, "ids", []))
        parents = list(getattr(trace, "parents", []))

        if not ids:
            ids = list(trace.labels)
            parents = list(trace.parents)

        n = len(ids)
        if n > 0 and len(parents) == n:
            id_to_idx = {ids[i]: i for i in range(n)}

            # compute depths
            depths = [0] * n
            for i in range(n):
                d = 0
                p = parents[i]
                while p not in (None, ""):
                    j = id_to_idx.get(p)
                    if j is None:
                        break
                    d += 1
                    p = parents[j]
                depths[i] = d

            # base colors from country roots
            base_colors = ["#888888"] * n
            for i in range(n):
                if depths[i] == 0 and icicle_color_by == "country":
                    base_colors[i] = COLOR_MAP.get(ids[i], "#888888")

            # propagate base colors down the tree
            for i in range(n):
                if base_colors[i] == "#888888":
                    p = parents[i]
                    while p not in (None, ""):
                        j = id_to_idx.get(p)
                        if j is None:
                            break
                        if base_colors[j] != "#888888":
                            base_colors[i] = base_colors[j]
                            break
                        p = parents[j]

            # lightening per depth
            step = 0.14
            cap = 0.70
            light_amount = [min(step * d, cap) for d in depths]
            new_colors = [lighten_hex(base_colors[i], light_amount[i]) for i in range(n)]

            fig.update_traces(marker=dict(colors=new_colors))

    fig.update_layout(
        height=650,
        margin=dict(l=10, r=10, t=10, b=10),
    )
    apply_common_font(fig)
    remove_chart_background(fig)

    return fig

# ==========================================================
# ------------------- STATS HELPERS ------------------------
# ==========================================================

def peak_loss_day(df, country):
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

def top_manufacturer(df, country):
    if df.empty or "manufacturer" not in df.columns:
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

def build_top5_fig(equip_counts, country, color):
    dfc = equip_counts[equip_counts["country"] == country]
    if dfc.empty:
        return go.Figure()

    top5 = dfc.nlargest(5, "count").sort_values("count")
    top5["bar_text"] = top5["supertype"].astype(str) + " — " + top5["count"].astype(str)

    fig = px.bar(
        top5,
        x="count",
        y="supertype",
        orientation="h",
        color_discrete_sequence=[color],
        text="bar_text",
    )

    fig.update_traces(
        textposition="auto",
        insidetextanchor="start",
        cliponaxis=False,
    )

    fig.update_yaxes(showticklabels=False)

    fig.update_layout(
        title=f"5 most commonly lost equipment — {country}",
        margin=dict(l=0, r=0, t=30, b=0),
        height=max(220, 30 * len(top5) + 50),
        xaxis_title="Count",
        yaxis_title=None,
        showlegend=False,
        font=dict(size=11),
    )
    apply_common_font(fig)
    remove_chart_background(fig)
    return fig


def fmt_date(d):
    return d.strftime("%d-%m-%Y") if d is not None else "-"

def build_stats_div(country, total, peak_day, peak_n, manu):
    return html.Div(
        [
            html.Div(f"Total losses for {country}", style={
                "fontSize": "13px",
                "fontWeight": "600",
                "marginBottom": "2px"
            }),

            html.Div(f"{total:,}", style={
                "fontSize": "26px",           # smaller than before
                "fontWeight": "700",
                "lineHeight": "1.1",
                "marginBottom": "8px"
            }),

            html.Div(f"Highest single-day losses — {country}", style={
                "fontSize": "11px",
                "fontWeight": "600",
                "marginBottom": "2px"
            }),

            html.Div([
                html.Span(str(peak_n) if peak_n else "-", style={
                    "fontSize": "18px",
                    "fontWeight": "600",
                }),
                html.Span(
                    f" on {fmt_date(peak_day)}" if peak_day else "",
                    style={
                        "fontSize": "10px",
                        "color": "#2f7e32",
                        "backgroundColor": "#e5f7e7",
                        "padding": "2px 6px",
                        "borderRadius": "999px",
                        "marginLeft": "6px",
                    }
                )
            ], style={"marginBottom": "10px"}),

            html.Div(f"Most common manufacturer for {country}", style={
                "fontSize": "11px",
                "fontWeight": "600",
                "marginBottom": "2px"
            }),

            html.Div(manu or "-", style={
                "fontSize": "16px",
                "fontWeight": "600",
                "lineHeight": "1.1"
            }),
        ]
    )

# ==========================================================
# ---------------------- DASH UI ---------------------------
# ==========================================================

app = dash.Dash(__name__)

app.index_string = """
<!DOCTYPE html>
<html>
<head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
        html, body {
            font-family: "Open Sans", "Helvetica Neue", Arial, sans-serif;
        }
    </style>
</head>
<body>
    {%app_entry%}
    <footer>
        {%config%}
        {%scripts%}
        {%renderer%}
    </footer>
</body>
</html>
"""

app.layout = html.Div([
    html.H2("Visually confirmed equipment losses (Ukraine vs Russia)"),

    html.Div([
        # LEFT: main chart
        html.Div([
            dcc.Graph(id="main-chart", config={"displayModeBar": False}),
        ], style={"width": "78%", "display": "inline-block"}),

        # RIGHT: controls
        html.Div([
            html.Label("Aggregation"),
            dcc.RadioItems(
                id="agg",
                options=["Daily", "Weekly", "Monthly"],
                value="Monthly"
            ),
            html.Br(),
            html.Label("Important events"),
            dcc.Dropdown(
                id="events-select",
                options=[{"label": k, "value": k} for k in EVENTS],
                multi=True
            ),
            html.Br(),
            html.Label("Zoom to event"),
            dcc.Dropdown(
                id="zoom",
                options=[{"label": "None", "value": "None"}] +
                        [{"label": k, "value": k} for k in EVENTS],
                value="None"
            ),
        ], style={"width": "20%", "display": "inline-block",
                  "verticalAlign": "top", "padding": "12px"}),
    ]),

    html.Hr(),

    html.H3("Statistics for the visible date range"),

    html.Div(
        [
            # Left: Top 5 Russia
            html.Div(
                dcc.Graph(id="top5-rus", config={"displayModeBar": False}),
                style={
                    "flex": "1.1",
                    "minWidth": "0",     # prevent overflow
                },
            ),

            # Russia KPIs
            html.Div(
                id="rus-kpi",
                style={
                    "flex": "0.8",
                    "minWidth": "0",
                    "display": "flex",
                    "flexDirection": "column",
                    "justifyContent": "center",   # tighter than space-between
                    "padding": "4px 0",           # smaller vertical padding
                },
            ),

            # Donut in the middle
            html.Div(
                dcc.Graph(id="donut", config={"displayModeBar": False}),
                style={
                    "flex": "1.3",
                    "minWidth": "0",
                },
            ),

            # Ukraine KPIs
            html.Div(
                id="ukr-kpi",
                style={
                    "flex": "0.8",
                    "minWidth": "0",
                    "display": "flex",
                    "flexDirection": "column",
                    "justifyContent": "center",
                    "padding": "4px 0",
                },
            ),

            # Right: Top 5 Ukraine
            html.Div(
                dcc.Graph(id="top5-ukr", config={"displayModeBar": False}),
                style={
                    "flex": "1.1",
                    "minWidth": "0",
                },
            ),
        ],
        style={
            "display": "flex",
            "flexWrap": "nowrap",
            "gap": "16px",
            "alignItems": "stretch",
            "width": "100%",
        },
    ),

    html.Hr(),

    html.H3("Icicle breakdown of losses"),
    html.P("This icicle chart shows a breakdown of the losses in the order "
           "country of origin → manufacturer → super type → type → specific model."),
    dcc.Graph(id="icicle", config={"displayModeBar": False}),
])

def apply_common_font(fig):
    fig.update_layout(
        font=dict(
            family="Open Sans, Helvetica Neue, Arial, sans-serif"
        )
    )
    return fig

def remove_chart_background(fig):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig

# ==========================================================
# ------------------ CALLBACK: MAIN + ICICLE ---------------
# ==========================================================

@app.callback(
    Output("main-chart", "figure"),
    Input("agg", "value"),
    Input("events-select", "value"),
    Input("zoom", "value"),
)
def update_main(agg, selected_events, zoom_event):
    selected_events = selected_events or []

    # initial x-range: zoom-to-event or full dataset
    if zoom_event != "None":
        initial_start, initial_end = EVENTS[zoom_event]
    else:
        initial_start, initial_end = MIN_DATE, MAX_DATE

    pivot = get_pivot(agg)
    main_fig = build_main_chart(pivot, selected_events, initial_start, initial_end)
    return main_fig

@app.callback(
    Output("icicle", "figure"),
    Input("zoom", "value"),
    Input("main-chart", "relayoutData"),
)
def update_icicle(zoom_event, relayout_data):
    """
    Keep the icicle in sync with the visible date range of the main chart
    (slider / zoom), while using a globally pre-rolled dataset for speed.
    """
    active_start, active_end = get_active_window(zoom_event, relayout_data)

    base = get_rolled_df()
    window_df = base[
        (base["date"] >= active_start) &
        (base["date"] <= active_end)
    ]

    return build_icicle(window_df)

# ==========================================================
# ------------- CALLBACK: STATS (MIDDLE SECTION) -----------
# ==========================================================

@app.callback(
    Output("top5-rus", "figure"),
    Output("top5-ukr", "figure"),
    Output("donut", "figure"),
    Output("rus-kpi", "children"),
    Output("ukr-kpi", "children"),
    Input("agg", "value"),            # just to retrigger when agg changes
    Input("zoom", "value"),
    Input("main-chart", "relayoutData"),
)
def update_stats(agg, zoom_event, relayout_data):
    # Compute active window from slider / zoom
    active_start, active_end = get_active_window(zoom_event, relayout_data)

    stats_df = raw_df[(raw_df["date"] >= active_start) & (raw_df["date"] <= active_end)]

    # Totals
    total_rus = int((stats_df["country"] == "Russia").sum())
    total_ukr = int((stats_df["country"] == "Ukraine").sum())

    # Peak days
    ukr_peak_day, ukr_peak_n = peak_loss_day(stats_df, "Ukraine")
    rus_peak_day, rus_peak_n = peak_loss_day(stats_df, "Russia")

    # Top manufacturers
    ukr_top_manu, _ = top_manufacturer(stats_df, "Ukraine")
    rus_top_manu, _ = top_manufacturer(stats_df, "Russia")

    # Equipment counts for top-5 charts
    equip_df = stats_df.dropna(subset=["country", "supertype"])
    equip_counts = (
        equip_df.groupby(["country", "supertype"])
                .size()
                .reset_index(name="count")
    )

    top5_rus_fig = build_top5_fig(equip_counts, "Russia", RU_COLOR)
    top5_ukr_fig = build_top5_fig(equip_counts, "Ukraine", UA_COLOR)

    # Donut chart
    donut_fig = go.Figure()
    apply_common_font(donut_fig)
    remove_chart_background(donut_fig)

    if total_rus > 0 or total_ukr > 0:
        donut_fig.add_trace(go.Pie(
            labels=["Ukraine", "Russia"],
            values=[total_ukr, total_rus],
            hole=0.60,
            sort=False,
            direction="clockwise",
            marker=dict(colors=[UA_COLOR, RU_COLOR],
                        line=dict(color="white", width=1)),
            textinfo="label+percent",
            textposition="inside",
            hovertemplate="%{label}<br>Total: %{value:,}<br>%{percent}<extra></extra>",
            showlegend=False,
        ))
        donut_fig.update_layout(
            margin=dict(l=0, r=0, t=0, b=0),
            height=180,
            annotations=[
                dict(
                    text=f"{(total_ukr + total_rus):,}"
                         "<br><span style='font-size:12px;color:#666'>Total</span>",
                    showarrow=False,
                    font=dict(size=16),
                    align="center",
                )
            ],
        )
    else:
        donut_fig.update_layout(
            margin=dict(l=0, r=0, t=0, b=0),
            height=220,
        )

    # KPI blocks
    rus_kpi_children = build_stats_div("Russia", total_rus, rus_peak_day, rus_peak_n, rus_top_manu or "-")
    ukr_kpi_children = build_stats_div("Ukraine", total_ukr, ukr_peak_day, ukr_peak_n, ukr_top_manu or "-")

    return top5_rus_fig, top5_ukr_fig, donut_fig, rus_kpi_children, ukr_kpi_children

# ==========================================================
# ------------- NEW CALLBACK: CLICK EVENT TO ZOOM ----------
# ==========================================================

@app.callback(
    Output("zoom", "value"),
    Input("main-chart", "clickData"),
    prevent_initial_call=True,
)
def click_event_to_zoom(clickData):
    """
    When user clicks inside an event's time band, snap the 'zoom'
    dropdown to that event. Existing callbacks that depend on 'zoom'
    will then recompute main chart, stats, and icicle.
    """
    if not clickData or "points" not in clickData:
        raise PreventUpdate

    pt = clickData["points"][0]
    ev_name = pt.get("customdata")

    if not ev_name or ev_name not in EVENTS:
        raise PreventUpdate

    return ev_name

# ==========================================================
# ---------------------- RUN APP ---------------------------
# ==========================================================

if __name__ == "__main__":
    app.run()
