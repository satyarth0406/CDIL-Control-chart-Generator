import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Manual & Auto Control Chart Studio", layout="wide")

SPC_CONSTANTS = {
    2: {"A2": 1.880, "D3": 0.000, "D4": 3.267},
    3: {"A2": 1.023, "D3": 0.000, "D4": 2.574},
    4: {"A2": 0.729, "D3": 0.000, "D4": 2.282},
    5: {"A2": 0.577, "D3": 0.000, "D4": 2.114},
    6: {"A2": 0.483, "D3": 0.000, "D4": 2.004},
    7: {"A2": 0.419, "D3": 0.076, "D4": 1.924},
    8: {"A2": 0.373, "D3": 0.136, "D4": 1.864},
    9: {"A2": 0.337, "D3": 0.184, "D4": 1.816},
    10: {"A2": 0.308, "D3": 0.223, "D4": 1.777},
}


def sample_xbar_r_df() -> pd.DataFrame:
    rng = np.random.default_rng(101)
    rows = []
    for sg in range(1, 21):
        vals = rng.normal(loc=50.0, scale=1.1, size=5)
        if sg == 17:
            vals += 3.5
        row = {"Subgroup": sg}
        for idx, val in enumerate(vals, start=1):
            row[f"X{idx}"] = round(float(val), 3)
        rows.append(row)
    return pd.DataFrame(rows)


def load_uploaded_file(uploaded_file) -> pd.DataFrame | None:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        try:
            return pd.read_csv(uploaded_file, sep=None, engine="python")
        except Exception:
            uploaded_file.seek(0)
            return pd.read_csv(uploaded_file)
    elif name.endswith((".xlsx", ".xls")):
        try:
            return pd.read_excel(uploaded_file)
        except ImportError:
            st.error(
                "Is environment mein Excel (.xlsx/.xls) padhne ke liye `openpyxl` install nahi hai. "
                "Kripya apni file ko **CSV (.csv)** mein save/export karke upload karein."
            )
            return None
        except Exception as exc:
            st.error(f"Excel file read karte waqt error aaya: {exc}")
            return None
    else:
        st.error("Kripya `.csv` ya `.xlsx` file upload karein.")
        return None


def extract_numeric_columns(dataframe: pd.DataFrame) -> list[str]:
    valid_cols = []
    for col in dataframe.columns:
        cleaned = (
            dataframe[col]
            .astype(str)
            .str.replace(",", "", regex=False)
            .str.strip()
        )
        converted = pd.to_numeric(cleaned, errors="coerce")
        if converted.notna().sum() >= 2:
            dataframe[col] = converted
            valid_cols.append(col)
    return valid_cols


def estimate_sigma(lower_limit: float, center_line: float, upper_limit: float) -> float:
    upper_dist = abs(upper_limit - center_line)
    lower_dist = abs(center_line - lower_limit)
    if upper_dist > 0 and lower_dist > 0:
        return ((upper_dist + lower_dist) / 2.0) / 3.0
    if upper_dist > 0:
        return upper_dist / 3.0
    if lower_dist > 0:
        return lower_dist / 3.0
    if upper_limit > lower_limit:
        return (upper_limit - lower_limit) / 6.0
    return 0.0


def detect_all_7_rules(
    values: np.ndarray,
    lower_limit: float,
    center_line: float,
    upper_limit: float,
    enabled_rules: dict[int, bool],
    same_side_run: int = 9,
    alt_run: int = 14,
    within_1s_run: int = 15,
) -> tuple[list[list[str]], np.ndarray]:
    """
    Evaluates Rules 1 through 7:
      Rule 1: 1 point beyond lower/upper limit (3-sigma)
      Rule 2: N consecutive points on same side of CL (default 9, configurable 7-9)
      Rule 3: 6 consecutive points trending strictly up or down
      Rule 4: 2 of 3 consecutive points beyond 2-sigma on same side of CL
      Rule 5: 4 of 5 consecutive points beyond 1-sigma on same side of CL
      Rule 6: N consecutive points alternating up and down (default 14)
      Rule 7: N consecutive points within 1-sigma of CL on either side (default 15)
    """
    vals = np.asarray(values, dtype=float)
    n_pts = len(vals)
    rules_hit: list[set[str]] = [set() for _ in range(n_pts)]
    sigma = estimate_sigma(lower_limit, center_line, upper_limit)

    # Rule 1: Beyond lower/upper limit
    if enabled_rules.get(1, True):
        for i, v in enumerate(vals):
            if v > upper_limit or v < lower_limit:
                rules_hit[i].add("Rule 1: Beyond Limit")

    # Rule 2: Consecutive points on the same side of CL
    if enabled_rules.get(2, True) and n_pts >= same_side_run:
        for start in range(n_pts - same_side_run + 1):
            window = vals[start : start + same_side_run]
            if np.all(window > center_line) or np.all(window < center_line):
                for idx in range(start, start + same_side_run):
                    rules_hit[idx].add(f"Rule 2: {same_side_run} Same Side of CL")

    # Rule 3: 6 consecutive points strictly increasing or decreasing
    if enabled_rules.get(3, True) and n_pts >= 6:
        diffs = np.diff(vals)
        for start in range(n_pts - 5):
            w_diffs = diffs[start : start + 5]
            if np.all(w_diffs > 0) or np.all(w_diffs < 0):
                for idx in range(start, start + 6):
                    rules_hit[idx].add("Rule 3: 6 Trending Points")

    # Rule 4: 2 out of 3 consecutive points beyond 2-sigma (same side of CL)
    if enabled_rules.get(4, True) and sigma > 0 and n_pts >= 3:
        upper_2s = center_line + 2.0 * sigma
        lower_2s = center_line - 2.0 * sigma
        above_2s = vals > upper_2s
        below_2s = vals < lower_2s
        for start in range(n_pts - 2):
            w_above = above_2s[start : start + 3]
            w_below = below_2s[start : start + 3]
            if np.sum(w_above) >= 2:
                for offset in np.where(w_above)[0]:
                    rules_hit[start + int(offset)].add("Rule 4: 2 of 3 Beyond 2σ")
            if np.sum(w_below) >= 2:
                for offset in np.where(w_below)[0]:
                    rules_hit[start + int(offset)].add("Rule 4: 2 of 3 Beyond 2σ")

    # Rule 5: 4 out of 5 consecutive points beyond 1-sigma (same side of CL)
    if enabled_rules.get(5, False) and sigma > 0 and n_pts >= 5:
        upper_1s = center_line + 1.0 * sigma
        lower_1s = center_line - 1.0 * sigma
        above_1s = vals > upper_1s
        below_1s = vals < lower_1s
        for start in range(n_pts - 4):
            w_above = above_1s[start : start + 5]
            w_below = below_1s[start : start + 5]
            if np.sum(w_above) >= 4:
                for offset in np.where(w_above)[0]:
                    rules_hit[start + int(offset)].add("Rule 5: 4 of 5 Beyond 1σ")
            if np.sum(w_below) >= 4:
                for offset in np.where(w_below)[0]:
                    rules_hit[start + int(offset)].add("Rule 5: 4 of 5 Beyond 1σ")

    # Rule 6: Consecutive points alternating up and down
    if enabled_rules.get(6, False) and n_pts >= alt_run:
        diffs = np.diff(vals)
        signs = np.sign(diffs)
        needed_flips = alt_run - 1
        for start in range(len(signs) - needed_flips + 1):
            window_signs = signs[start : start + needed_flips]
            if np.all(window_signs != 0):
                is_alternating = all(
                    window_signs[k] != window_signs[k - 1] for k in range(1, len(window_signs))
                )
                if is_alternating:
                    for idx in range(start, start + alt_run):
                        rules_hit[idx].add(f"Rule 6: {alt_run} Alternating Up/Down")

    # Rule 7: Consecutive points within 1-sigma of CL
    if enabled_rules.get(7, False) and sigma > 0 and n_pts >= within_1s_run:
        within_1s = np.abs(vals - center_line) <= sigma
        for start in range(n_pts - within_1s_run + 1):
            if np.all(within_1s[start : start + within_1s_run]):
                for idx in range(start, start + within_1s_run):
                    rules_hit[idx].add(f"Rule 7: {within_1s_run} Within 1σ of CL")

    formatted = [sorted(list(s)) for s in rules_hit]
    any_mask = np.array([len(s) > 0 for s in rules_hit], dtype=bool)
    return formatted, any_mask


def build_chart(
    labels,
    values,
    lower_limit,
    center_line,
    upper_limit,
    title,
    y_axis_label,
    violation_mask,
    rule_labels,
    lower_label="LSL / LCL",
    upper_label="USL / UCL",
):
    values = np.asarray(values, dtype=float)
    labels = list(labels)
    violation_mask = np.asarray(violation_mask, dtype=bool)

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=labels,
            y=values,
            mode="lines+markers",
            name="Observed",
            customdata=rule_labels,
            hovertemplate="<b>%{x}</b><br>Value: %{y:.4f}<br>Rules: %{customdata}<extra></extra>",
            line=dict(color="#1D4ED8", width=2),
            marker=dict(size=7, color="#1D4ED8"),
        )
    )

    if np.any(violation_mask):
        flagged_x = [labels[i] for i, flag in enumerate(violation_mask) if flag]
        flagged_y = values[violation_mask]
        flagged_rules = [rule_labels[i] for i, flag in enumerate(violation_mask) if flag]
        fig.add_trace(
            go.Scatter(
                x=flagged_x,
                y=flagged_y,
                mode="markers",
                name="Rule Violation",
                customdata=flagged_rules,
                hovertemplate="<b>%{x}</b><br>Value: %{y:.4f}<br>Violation: %{customdata}<extra></extra>",
                marker=dict(size=13, color="#DC2626", symbol="circle-open", line=dict(width=3)),
            )
        )

    fig.add_hline(
        y=upper_limit,
        line_dash="dash",
        line_color="#DC2626",
        annotation_text=f"{upper_label}: {upper_limit:.4f}",
        annotation_position="top right",
    )
    fig.add_hline(
        y=center_line,
        line_dash="solid",
        line_color="#15803D",
        annotation_text=f"CL: {center_line:.4f}",
        annotation_position="top right",
    )
    fig.add_hline(
        y=lower_limit,
        line_dash="dash",
        line_color="#DC2626",
        annotation_text=f"{lower_label}: {lower_limit:.4f}",
        annotation_position="bottom right",
    )

    fig.update_layout(
        title=title,
        xaxis_title="Subgroup",
        yaxis_title=y_axis_label,
        hovermode="closest",
        height=400,
        margin=dict(l=50, r=40, t=55, b=40),
    )
    return fig


def violations_table(labels: list[str], values: np.ndarray, rules_list: list[list[str]], metric_name: str) -> pd.DataFrame:
    rows = []
    for idx, r_names in enumerate(rules_list):
        if r_names:
            rows.append(
                {
                    "Subgroup": labels[idx],
                    metric_name: round(float(values[idx]), 4),
                    "Violated Rules": " | ".join(r_names),
                }
            )
    return pd.DataFrame(rows)


st.title("📊 X-bar & R Control Chart (Manual, Auto & 7 SPC Rules)")
st.caption("Apna process data table dein, limits set karein, aur sabhi 7 SPC rules ke violations check karein.")

with st.sidebar:
    st.header("1. Data Input")
    input_mode = st.radio("Data Source", ["Sample Data", "Upload CSV / Excel", "Edit / Paste Table"])

df = None
if input_mode == "Sample Data":
    df = sample_xbar_r_df()
elif input_mode == "Upload CSV / Excel":
    uploaded = st.sidebar.file_uploader("Upload .csv or .xlsx", type=["csv", "xlsx", "xls"])
    if uploaded is not None:
        df = load_uploaded_file(uploaded)
        if df is None:
            st.stop()
else:
    st.info("Neeche table mein values directly type ya paste karein.")
    df = st.data_editor(sample_xbar_r_df(), num_rows="dynamic", use_container_width=True)

if df is None or df.empty:
    st.warning("Kripya valid data table provide karein.")
    st.stop()

numeric_cols = extract_numeric_columns(df)

if input_mode != "Edit / Paste Table":
    with st.expander("Input Data Table", expanded=False):
        st.dataframe(df, use_container_width=True)

if len(numeric_cols) < 2:
    st.error(
        "X-bar & R chart ke liye kam se kam 2 numeric subgroup columns chahiye. "
        f"Abhi sirf {len(numeric_cols)} numeric column mila: {numeric_cols}"
    )
    st.stop()

default_cols = [c for c in numeric_cols if c.lower() not in {"subgroup", "sample", "batch", "id"}] or numeric_cols

with st.sidebar:
    st.header("2. Subgroup Columns")
    selected_cols = st.multiselect(
        "Subgroup measurement columns (n = 2 se 10)",
        options=numeric_cols,
        default=default_cols[: min(5, len(default_cols))],
    )

n = len(selected_cols)
if n < 2 or n > 10:
    st.error(f"2 se 10 numeric subgroup columns chunein (abhi {n} selected hain).")
    st.stop()

sub_df = df[selected_cols].apply(pd.to_numeric, errors="coerce").dropna()
if sub_df.empty:
    st.error("Selected columns mein valid numeric rows nahi mili.")
    st.stop()

x_bar = sub_df.mean(axis=1).to_numpy()
r_vals = (sub_df.max(axis=1) - sub_df.min(axis=1)).to_numpy()
labels = [f"SG {i + 1}" for i in range(len(sub_df))]

# Auto-calculated baseline values
auto_x_cl = float(np.mean(x_bar))
auto_r_cl = float(np.mean(r_vals))
c_map = SPC_CONSTANTS[n]
auto_x_ucl = auto_x_cl + c_map["A2"] * auto_r_cl
auto_x_lcl = auto_x_cl - c_map["A2"] * auto_r_cl
auto_r_ucl = c_map["D4"] * auto_r_cl
auto_r_lcl = max(0.0, c_map["D3"] * auto_r_cl)

with st.sidebar:
    st.header("3. Limit Mode")
    limit_mode = st.radio(
        "Limits kaise set karni hain?",
        ["Manual Limits (Custom)", "Auto-Calculated (SPC)", "Mixed (Custom per Chart)"],
    )

    st.header("4. All 7 SPC Rules")
    r1_on = st.checkbox("Rule 1: 1 point beyond limits", value=True)
    r2_on = st.checkbox("Rule 2: Same side of CL", value=True)
    same_side_run = st.slider("Rule 2 run length", min_value=7, max_value=9, value=9)
    r3_on = st.checkbox("Rule 3: 6 points trending up/down", value=True)
    r4_on = st.checkbox("Rule 4: 2 of 3 beyond 2σ (same side)", value=True)
    r5_on = st.checkbox("Rule 5: 4 of 5 beyond 1σ (same side)", value=True)
    r6_on = st.checkbox("Rule 6: 14 alternating up & down", value=True)
    alt_run = st.slider("Rule 6 alternating length", min_value=12, max_value=15, value=14)
    r7_on = st.checkbox("Rule 7: 15 within 1σ of CL", value=True)
    within_1s_run = st.slider("Rule 7 within-1σ length", min_value=10, max_value=15, value=15)

enabled_rules = {
    1: r1_on,
    2: r2_on,
    3: r3_on,
    4: r4_on,
    5: r5_on,
    6: r6_on,
    7: r7_on,
}

if limit_mode == "Manual Limits (Custom)":
    use_manual_x = True
    use_manual_r = True
elif limit_mode == "Auto-Calculated (SPC)":
    use_manual_x = False
    use_manual_r = False
else:
    use_manual_x = st.sidebar.checkbox("Manual limits for X-bar", value=True)
    use_manual_r = st.sidebar.checkbox("Manual limits for R-bar", value=True)

st.subheader("🎯 Limits Setup (X-bar & R-bar)")
col_x, col_r = st.columns(2)

with col_x:
    st.markdown("### X-bar Chart Limits")
    if use_manual_x:
        x_lsl = st.number_input("X-bar LSL / LCL", value=round(auto_x_lcl, 4), format="%.4f", key="x_lsl")
        x_cl = st.number_input("X-bar CL (Center Line)", value=round(auto_x_cl, 4), format="%.4f", key="x_cl")
        x_usl = st.number_input("X-bar USL / UCL", value=round(auto_x_ucl, 4), format="%.4f", key="x_usl")
    else:
        x_lsl, x_cl, x_usl = auto_x_lcl, auto_x_cl, auto_x_ucl
        st.info(f"Auto SPC -> LCL: `{x_lsl:.4f}` | CL: `{x_cl:.4f}` | UCL: `{x_usl:.4f}`")

with col_r:
    st.markdown("### R-bar (Range) Chart Limits")
    if use_manual_r:
        r_lsl = st.number_input("R-bar LSL / LCL", value=round(auto_r_lcl, 4), format="%.4f", key="r_lsl")
        r_cl = st.number_input("R-bar CL (Center Line)", value=round(auto_r_cl, 4), format="%.4f", key="r_cl")
        r_usl = st.number_input("R-bar USL / UCL", value=round(auto_r_ucl, 4), format="%.4f", key="r_usl")
    else:
        r_lsl, r_cl, r_usl = auto_r_lcl, auto_r_cl, auto_r_ucl
        st.info(f"Auto SPC -> LCL: `{r_lsl:.4f}` | CL: `{r_cl:.4f}` | UCL: `{r_usl:.4f}`")

if x_lsl > x_usl:
    st.warning("Dhyaan dein: X-bar ka LSL/LCL, USL/UCL se bada hai.")
if r_lsl > r_usl:
    st.warning("Dhyaan dein: R-bar ka LSL/LCL, USL/UCL se bada hai.")

x_rules, x_viol_mask = detect_all_7_rules(
    x_bar,
    x_lsl,
    x_cl,
    x_usl,
    enabled_rules=enabled_rules,
    same_side_run=same_side_run,
    alt_run=alt_run,
    within_1s_run=within_1s_run,
)
r_rules, r_viol_mask = detect_all_7_rules(
    r_vals,
    r_lsl,
    r_cl,
    r_usl,
    enabled_rules=enabled_rules,
    same_side_run=same_side_run,
    alt_run=alt_run,
    within_1s_run=within_1s_run,
)

x_hover = [", ".join(r) if r else "Normal" for r in x_rules]
r_hover = [", ".join(r) if r else "Normal" for r in r_rules]

m1, m2, m3, m4 = st.columns(4)
m1.metric("X-bar CL", f"{x_cl:.4f}")
m2.metric("X-bar Flagged Points", f"{int(np.sum(x_viol_mask))}")
m3.metric("R-bar CL", f"{r_cl:.4f}")
m4.metric("R-bar Flagged Points", f"{int(np.sum(r_viol_mask))}")

st.plotly_chart(
    build_chart(
        labels,
        x_bar,
        x_lsl,
        x_cl,
        x_usl,
        "X-bar Control Chart",
        "Subgroup Mean (X̄)",
        x_viol_mask,
        x_hover,
    ),
    use_container_width=True,
)
st.plotly_chart(
    build_chart(
        labels,
        r_vals,
        r_lsl,
        r_cl,
        r_usl,
        "R-bar Control Chart",
        "Subgroup Range (R)",
        r_viol_mask,
        r_hover,
    ),
    use_container_width=True,
)

st.subheader("🚨 Rule Violations Summary (Rules 1–7)")
c_vx, c_vr = st.columns(2)
with c_vx:
    st.markdown("**X-bar Chart Violations**")
    df_vx = violations_table(labels, x_bar, x_rules, "X-bar")
    if df_vx.empty:
        st.success("X-bar chart mein selected rules ke hisaab se koi violation nahi mila.")
    else:
        st.dataframe(df_vx, use_container_width=True, hide_index=True)

with c_vr:
    st.markdown("**R-bar Chart Violations**")
    df_vr = violations_table(labels, r_vals, r_rules, "R-bar")
    if df_vr.empty:
        st.success("R-bar chart mein selected rules ke hisaab se koi violation nahi mila.")
    else:
        st.dataframe(df_vr, use_container_width=True, hide_index=True)
