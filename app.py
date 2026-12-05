import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Control Chart Generator", layout="wide")

# Constants for X-bar & R (n = 2..8)
R_CONSTANTS = {
    2: {"A2": 1.880, "D3": 0.000, "D4": 3.267},
    3: {"A2": 1.023, "D3": 0.000, "D4": 2.574},
    4: {"A2": 0.729, "D3": 0.000, "D4": 2.282},
    5: {"A2": 0.577, "D3": 0.000, "D4": 2.114},
    6: {"A2": 0.483, "D3": 0.000, "D4": 2.004},
    7: {"A2": 0.419, "D3": 0.076, "D4": 1.924},
    8: {"A2": 0.373, "D3": 0.136, "D4": 1.864},
}

# Constants for X-bar & S (n >= 9) using sample std (ddof=1)
S_CONSTANTS = {
    9: {"A3": 1.032, "B3": 0.284, "B4": 1.716},
    10: {"A3": 0.975, "B3": 0.321, "B4": 1.679},
    11: {"A3": 0.927, "B3": 0.354, "B4": 1.646},
    12: {"A3": 0.886, "B3": 0.382, "B4": 1.618},
    13: {"A3": 0.850, "B3": 0.406, "B4": 1.594},
    14: {"A3": 0.817, "B3": 0.428, "B4": 1.572},
    15: {"A3": 0.789, "B3": 0.448, "B4": 1.552},
    16: {"A3": 0.763, "B3": 0.466, "B4": 1.534},
    17: {"A3": 0.739, "B3": 0.482, "B4": 1.518},
    18: {"A3": 0.718, "B3": 0.497, "B4": 1.503},
    19: {"A3": 0.698, "B3": 0.510, "B4": 1.490},
    20: {"A3": 0.680, "B3": 0.523, "B4": 1.477},
}

# Moving range (span = 2) constants for I-MR chart
MR_D2 = 1.128
MR_D3 = 0.000
MR_D4 = 3.267


def get_s_constants(n: int) -> dict[str, float]:
    if n in S_CONSTANTS:
        return S_CONSTANTS[n]
    c4 = np.sqrt(2.0 / (n - 1.0)) * np.exp(
        np.lgamma(n / 2.0) - np.lgamma((n - 1.0) / 2.0)
    )
    a3 = 3.0 / (c4 * np.sqrt(n))
    factor = 3.0 * np.sqrt(max(0.0, 1.0 - c4**2)) / c4
    b3 = max(0.0, 1.0 - factor)
    b4 = 1.0 + factor
    return {"A3": float(a3), "B3": float(b3), "B4": float(b4)}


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
        if converted.notna().sum() >= 1:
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
    vals = np.asarray(values, dtype=float)
    n_pts = len(vals)
    rules_hit: list[set[str]] = [set() for _ in range(n_pts)]
    sigma = estimate_sigma(lower_limit, center_line, upper_limit)

    if enabled_rules.get(1, True):
        for i, v in enumerate(vals):
            if v > upper_limit or v < lower_limit:
                rules_hit[i].add("Rule 1: Beyond Limit")

    if enabled_rules.get(2, True) and n_pts >= same_side_run:
        for start in range(n_pts - same_side_run + 1):
            window = vals[start : start + same_side_run]
            if np.all(window > center_line) or np.all(window < center_line):
                for idx in range(start, start + same_side_run):
                    rules_hit[idx].add(f"Rule 2: {same_side_run} Same Side of CL")

    if enabled_rules.get(3, True) and n_pts >= 6:
        diffs = np.diff(vals)
        for start in range(n_pts - 5):
            w_diffs = diffs[start : start + 5]
            if np.all(w_diffs > 0) or np.all(w_diffs < 0):
                for idx in range(start, start + 6):
                    rules_hit[idx].add("Rule 3: 6 Trending Points")

    if enabled_rules.get(4, True) and sigma > 0 and n_pts >= 3:
        upper_2s = center_line + 2.0 * sigma
        lower_2s = center_line - 2.0 * sigma
        above_2s = vals > upper_2s
        below_2s = vals < lower_2s
        for start in range(n_pts - 2):
            if np.sum(above_2s[start : start + 3]) >= 2:
                for offset in np.where(above_2s[start : start + 3])[0]:
                    rules_hit[start + int(offset)].add("Rule 4: 2 of 3 Beyond 2σ")
            if np.sum(below_2s[start : start + 3]) >= 2:
                for offset in np.where(below_2s[start : start + 3])[0]:
                    rules_hit[start + int(offset)].add("Rule 4: 2 of 3 Beyond 2σ")

    if enabled_rules.get(5, False) and sigma > 0 and n_pts >= 5:
        upper_1s = center_line + 1.0 * sigma
        lower_1s = center_line - 1.0 * sigma
        above_1s = vals > upper_1s
        below_1s = vals < lower_1s
        for start in range(n_pts - 4):
            if np.sum(above_1s[start : start + 5]) >= 4:
                for offset in np.where(above_1s[start : start + 5])[0]:
                    rules_hit[start + int(offset)].add("Rule 5: 4 of 5 Beyond 1σ")
            if np.sum(below_1s[start : start + 5]) >= 4:
                for offset in np.where(below_1s[start : start + 5])[0]:
                    rules_hit[start + int(offset)].add("Rule 5: 4 of 5 Beyond 1σ")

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
    x_axis_label,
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
        xaxis_title=x_axis_label,
        yaxis_title=y_axis_label,
        hovermode="closest",
        height=400,
        margin=dict(l=50, r=40, t=55, b=40),
    )
    return fig


def violations_table(labels: list[str], values: np.ndarray, rules_list: list[list[str]], metric_name: str, id_col: str = "Subgroup") -> pd.DataFrame:
    rows = []
    for idx, r_names in enumerate(rules_list):
        if r_names:
            rows.append(
                {
                    id_col: labels[idx],
                    metric_name: round(float(values[idx]), 4),
                    "Violated Rules": " | ".join(r_names),
                }
            )
    return pd.DataFrame(rows)


st.title("📊 SPC Control Chart Studio (n = 1: I-MR | n ≤ 8: X-bar & R | n > 8: X-bar & S)")
st.caption("Subgroup/observation column count ke hisaab se I-MR, X-bar & R, ya X-bar & S chart apne aap generate hota hai.")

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

if len(numeric_cols) < 1:
    st.error("Control chart ke liye kam se kam 1 numeric column chahiye.")
    st.stop()

default_cols = [c for c in numeric_cols if c.lower() not in {"subgroup", "sample", "batch", "id"}] or numeric_cols

with st.sidebar:
    st.header("2. Subgroup / Measurement Columns")
    selected_cols = st.multiselect(
        "Measurement columns chunein (n = 1: I-MR | 2–8: X̄-R | >8: X̄-S)",
        options=numeric_cols,
        default=default_cols[: min(5, len(default_cols))],
    )

n = len(selected_cols)
if n < 1:
    st.error("Kam se kam 1 numeric column chunein.")
    st.stop()

sub_df = df[selected_cols].apply(pd.to_numeric, errors="coerce").dropna()
if sub_df.empty:
    st.error("Selected columns mein valid numeric rows nahi mili.")
    st.stop()

# Determine chart mode based on n
if n == 1:
    chart_mode = "IMR"
    primary_name = "Individuals (I)"
    secondary_name = "Moving Range (MR)"
    primary_y_label = f"Individual Value ({selected_cols[0]})"
    secondary_y_label = "Moving Range (MR)"
    x_axis_label = "Observation"
    id_col = "Observation"

    ind_vals = sub_df.iloc[:, 0].to_numpy(dtype=float)
    if len(ind_vals) < 2:
        st.error("I-MR chart ke liye kam se kam 2 observations chahiye.")
        st.stop()

    mr_vals = np.abs(np.diff(ind_vals))
    primary_vals = ind_vals
    secondary_vals = mr_vals
    primary_labels = [f"Obs {i + 1}" for i in range(len(primary_vals))]
    secondary_labels = [f"MR {i + 2}" for i in range(len(secondary_vals))]

    auto_p_cl = float(np.mean(primary_vals))
    auto_s_cl = float(np.mean(secondary_vals))
    sigma_est = auto_s_cl / MR_D2
    auto_p_ucl = auto_p_cl + 3.0 * sigma_est
    auto_p_lcl = auto_p_cl - 3.0 * sigma_est
    auto_s_ucl = MR_D4 * auto_s_cl
    auto_s_lcl = max(0.0, MR_D3 * auto_s_cl)

    st.info("Selected column count **n = 1** → Active chart: **I-MR (Individuals & Moving Range)**.")

elif n <= 8:
    chart_mode = "XBAR_R"
    primary_name = "X-bar"
    secondary_name = "R-bar"
    primary_y_label = "Subgroup Mean (X̄)"
    secondary_y_label = "Subgroup Range (R)"
    x_axis_label = "Subgroup"
    id_col = "Subgroup"

    primary_vals = sub_df.mean(axis=1).to_numpy(dtype=float)
    secondary_vals = (sub_df.max(axis=1) - sub_df.min(axis=1)).to_numpy(dtype=float)
    primary_labels = [f"SG {i + 1}" for i in range(len(primary_vals))]
    secondary_labels = primary_labels

    r_const = R_CONSTANTS[n]
    auto_p_cl = float(np.mean(primary_vals))
    auto_s_cl = float(np.mean(secondary_vals))
    auto_p_ucl = auto_p_cl + r_const["A2"] * auto_s_cl
    auto_p_lcl = auto_p_cl - r_const["A2"] * auto_s_cl
    auto_s_ucl = r_const["D4"] * auto_s_cl
    auto_s_lcl = max(0.0, r_const["D3"] * auto_s_cl)

    st.info(f"Selected subgroup size **n = {n}** (n ≤ 8) → Active chart: **X-bar & R**.")

else:
    chart_mode = "XBAR_S"
    primary_name = "X-bar"
    secondary_name = "S-bar"
    primary_y_label = "Subgroup Mean (X̄)"
    secondary_y_label = "Subgroup Std Dev (S)"
    x_axis_label = "Subgroup"
    id_col = "Subgroup"

    primary_vals = sub_df.mean(axis=1).to_numpy(dtype=float)
    secondary_vals = sub_df.std(axis=1, ddof=1).to_numpy(dtype=float)
    primary_labels = [f"SG {i + 1}" for i in range(len(primary_vals))]
    secondary_labels = primary_labels

    s_const = get_s_constants(n)
    auto_p_cl = float(np.mean(primary_vals))
    auto_s_cl = float(np.mean(secondary_vals))
    auto_p_ucl = auto_p_cl + s_const["A3"] * auto_s_cl
    auto_p_lcl = auto_p_cl - s_const["A3"] * auto_s_cl
    auto_s_ucl = s_const["B4"] * auto_s_cl
    auto_s_lcl = max(0.0, s_const["B3"] * auto_s_cl)

    st.info(f"Selected subgroup size **n = {n}** (n > 8) → Active chart: **X-bar & S**.")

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
    use_manual_p = True
    use_manual_s = True
elif limit_mode == "Auto-Calculated (SPC)":
    use_manual_p = False
    use_manual_s = False
else:
    use_manual_p = st.sidebar.checkbox(f"Manual limits for {primary_name}", value=True)
    use_manual_s = st.sidebar.checkbox(f"Manual limits for {secondary_name}", value=True)

st.subheader(f"Limits Setup ({primary_name} & {secondary_name})")
col_p, col_s = st.columns(2)

with col_p:
    st.markdown(f"### {primary_name} Limits")
    if use_manual_p:
        p_lsl = st.number_input(f"{primary_name} LSL / LCL", value=round(auto_p_lcl, 4), format="%.4f", key=f"{chart_mode}_p_lsl")
        p_cl = st.number_input(f"{primary_name} CL (Center Line)", value=round(auto_p_cl, 4), format="%.4f", key=f"{chart_mode}_p_cl")
        p_usl = st.number_input(f"{primary_name} USL / UCL", value=round(auto_p_ucl, 4), format="%.4f", key=f"{chart_mode}_p_usl")
    else:
        p_lsl, p_cl, p_usl = auto_p_lcl, auto_p_cl, auto_p_ucl
        st.info(f"Auto SPC -> LCL: `{p_lsl:.4f}` | CL: `{p_cl:.4f}` | UCL: `{p_usl:.4f}`")

with col_s:
    st.markdown(f"### {secondary_name} Limits")
    if use_manual_s:
        s_lsl = st.number_input(f"{secondary_name} LSL / LCL", value=round(auto_s_lcl, 4), format="%.4f", key=f"{chart_mode}_s_lsl")
        s_cl = st.number_input(f"{secondary_name} CL (Center Line)", value=round(auto_s_cl, 4), format="%.4f", key=f"{chart_mode}_s_cl")
        s_usl = st.number_input(f"{secondary_name} USL / UCL", value=round(auto_s_ucl, 4), format="%.4f", key=f"{chart_mode}_s_usl")
    else:
        s_lsl, s_cl, s_usl = auto_s_lcl, auto_s_cl, auto_s_ucl
        st.info(f"Auto SPC -> LCL: `{s_lsl:.4f}` | CL: `{s_cl:.4f}` | UCL: `{s_usl:.4f}`")

if p_lsl > p_usl:
    st.warning(f"Dhyaan dein: {primary_name} ka LSL/LCL, USL/UCL se bada hai.")
if s_lsl > s_usl:
    st.warning(f"Dhyaan dein: {secondary_name} ka LSL/LCL, USL/UCL se bada hai.")

p_rules, p_viol_mask = detect_all_7_rules(
    primary_vals,
    p_lsl,
    p_cl,
    p_usl,
    enabled_rules=enabled_rules,
    same_side_run=same_side_run,
    alt_run=alt_run,
    within_1s_run=within_1s_run,
)
s_rules, s_viol_mask = detect_all_7_rules(
    secondary_vals,
    s_lsl,
    s_cl,
    s_usl,
    enabled_rules=enabled_rules,
    same_side_run=same_side_run,
    alt_run=alt_run,
    within_1s_run=within_1s_run,
)

p_hover = [", ".join(r) if r else "Normal" for r in p_rules]
s_hover = [", ".join(r) if r else "Normal" for r in s_rules]

m1, m2, m3, m4 = st.columns(4)
m1.metric(f"{primary_name} CL", f"{p_cl:.4f}")
m2.metric(f"{primary_name} Flagged Points", f"{int(np.sum(p_viol_mask))}")
m3.metric(f"{secondary_name} CL", f"{s_cl:.4f}")
m4.metric(f"{secondary_name} Flagged Points", f"{int(np.sum(s_viol_mask))}")

st.plotly_chart(
    build_chart(
        primary_labels,
        primary_vals,
        p_lsl,
        p_cl,
        p_usl,
        f"{primary_name} Control Chart",
        x_axis_label,
        primary_y_label,
        p_viol_mask,
        p_hover,
    ),
    use_container_width=True,
)
st.plotly_chart(
    build_chart(
        secondary_labels,
        secondary_vals,
        s_lsl,
        s_cl,
        s_usl,
        f"{secondary_name} Control Chart",
        x_axis_label,
        secondary_y_label,
        s_viol_mask,
        s_hover,
    ),
    use_container_width=True,
)

st.subheader("Rule Violations Summary (Rules 1–7)")
c_vp, c_vs = st.columns(2)
with c_vp:
    st.markdown(f"**{primary_name} Chart Violations**")
    df_vp = violations_table(primary_labels, primary_vals, p_rules, primary_name, id_col=id_col)
    if df_vp.empty:
        st.success(f"{primary_name} chart mein selected rules ke hisaab se koi violation nahi mila.")
    else:
        st.dataframe(df_vp, use_container_width=True, hide_index=True)

with c_vs:
    st.markdown(f"**{secondary_name} Chart Violations**")
    df_vs = violations_table(secondary_labels, secondary_vals, s_rules, secondary_name, id_col=id_col)
    if df_vs.empty:
        st.success(f"{secondary_name} chart mein selected rules ke hisaab se koi violation nahi mila.")
    else:
        st.dataframe(df_vs, use_container_width=True, hide_index=True)
