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


def build_chart(
    labels,
    values,
    lower_limit,
    center_line,
    upper_limit,
    title,
    y_axis_label,
    lower_label="LSL / LCL",
    upper_label="USL / UCL",
):
    values = np.asarray(values, dtype=float)
    labels = list(labels)

    ooc_mask = np.zeros(len(values), dtype=bool)
    if upper_limit is not None:
        ooc_mask = ooc_mask | (values > upper_limit)
    if lower_limit is not None:
        ooc_mask = ooc_mask | (values < lower_limit)

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=labels,
            y=values,
            mode="lines+markers",
            name="Observed",
            line=dict(color="#1D4ED8", width=2),
            marker=dict(size=7, color="#1D4ED8"),
        )
    )

    if np.any(ooc_mask):
        fig.add_trace(
            go.Scatter(
                x=[labels[i] for i, flag in enumerate(ooc_mask) if flag],
                y=values[ooc_mask],
                mode="markers",
                name="Out of Limits",
                marker=dict(size=12, color="#DC2626", symbol="circle-open", line=dict(width=3)),
            )
        )

    if upper_limit is not None:
        fig.add_hline(
            y=upper_limit,
            line_dash="dash",
            line_color="#DC2626",
            annotation_text=f"{upper_label}: {upper_limit:.4f}",
            annotation_position="top right",
        )

    if center_line is not None:
        fig.add_hline(
            y=center_line,
            line_dash="solid",
            line_color="#15803D",
            annotation_text=f"CL: {center_line:.4f}",
            annotation_position="top right",
        )

    if lower_limit is not None:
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
        hovermode="x unified",
        height=400,
        margin=dict(l=50, r=40, t=55, b=40),
    )
    return fig


st.title("📊 X-bar & R Control Chart (Manual & Auto Limits)")
st.caption("Apna process data table dein aur X-bar tatha R-bar dono ke liye apni limits (LSL/LCL, CL, USL/UCL) set karein.")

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

m1, m2, m3, m4 = st.columns(4)
m1.metric("X-bar CL", f"{x_cl:.4f}")
m2.metric("X-bar Bounds", f"{x_lsl:.4f} to {x_usl:.4f}")
m3.metric("R-bar CL", f"{r_cl:.4f}")
m4.metric("R-bar Bounds", f"{r_lsl:.4f} to {r_usl:.4f}")

st.plotly_chart(
    build_chart(labels, x_bar, x_lsl, x_cl, x_usl, "X-bar Control Chart", "Subgroup Mean (X̄)"),
    use_container_width=True,
)
st.plotly_chart(
    build_chart(labels, r_vals, r_lsl, r_cl, r_usl, "R-bar Control Chart", "Subgroup Range (R)"),
    use_container_width=True,
)

ooc_x = (np.where((x_bar > x_usl) | (x_bar < x_lsl))[0] + 1).tolist()
ooc_r = (np.where((r_vals > r_usl) | (r_vals < r_lsl))[0] + 1).tolist()

st.subheader("📌 Out-of-Limits Summary")
st.write(f"- **X-bar Out-of-Limits Subgroups:** `{ooc_x or 'None'}`")
st.write(f"- **R-bar Out-of-Limits Subgroups:** `{ooc_r or 'None'}`")
