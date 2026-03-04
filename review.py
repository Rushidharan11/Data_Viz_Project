import os, glob, re
from pathlib import Path

import pandas as pd
from PIL import Image, ImageOps
import streamlit as st

# ----------------------------
# CONFIG — change if needed
# ----------------------------
CSV_PATH = "./Data/img_losses_metadata_russia_with_dates.csv"
IMAGE_ROOTS = ["./Data/img_russia_2023", "./Data/img_russia_2024", "./Data/img_russia_2025"]
THUMB_DIR = Path("./thumbs")

# Year-agnostic date regex (DD-MM-YYYY/YY, MM-DD-YYYY/YY, YYYY-MM-DD; supports / . -)
DATE_ANY = re.compile(
    r'(?<!\d)('
    r'(?:0?[1-9]|[12]\d|3[01])[-/.](?:0?[1-9]|1[0-2])[-/.](?:\d{4}|\d{2})'
    r'|'
    r'(?:0?[1-9]|1[0-2])[-/.](?:0?[1-9]|[12]\d|3[01])[-/.](?:\d{4}|\d{2})'
    r'|'
    r'(?:\d{4})[-/.](?:0?[1-9]|1[0-2])[-/.](?:0?[1-9]|[12]\d|3[01])'
    r')(?!\d)'
)

# ----------------------------
# Helpers
# ----------------------------
@st.cache_data(show_spinner=False)
def build_filename_index(roots):
    idx = {}
    for root in roots:
        for ext in ("*.png", "*.jpg", "*.jpeg", "*.JPG", "*.PNG", "*.JPEG"):
            for p in glob.glob(os.path.join(root, "**", ext), recursive=True):
                idx[os.path.basename(p)] = os.path.abspath(p)
    return idx

def ensure_thumb(src_path: str, max_px: int = 512) -> str:
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    name = os.path.basename(src_path)
    thumb_path = THUMB_DIR / name
    if not thumb_path.exists():
        try:
            img = Image.open(src_path)
            img = ImageOps.exif_transpose(img)
            img.thumbnail((max_px, max_px), Image.LANCZOS)
            img.save(thumb_path)
        except Exception:
            return src_path
    return str(thumb_path)

def date_from_filename(name: str):
    m = DATE_ANY.search(name or "")
    return m.group(0) if m else ""

def validate_date(s: str) -> bool:
    if not s:
        return True
    return DATE_ANY.fullmatch(s.strip()) is not None

def load_or_init_df(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "file" not in df.columns:
        st.stop()
    if "date" not in df.columns:
        df["date"] = pd.NA
    if "file_date_from_name" not in df.columns:
        df["file_date_from_name"] = df["file"].astype(str).apply(date_from_filename)
    df["has_file_date"] = df["file_date_from_name"].notna() & (df["file_date_from_name"].astype(str).str.strip() != "")
    return df


def persist_df(df: pd.DataFrame, path: str):
    df.to_csv(path, index=False)

# ----------------------------
# App
# ----------------------------
st.set_page_config(page_title="📅 Image Date Reviewer", layout="wide")
st.title("📅 Image Date Reviewer — edit & save directly to CSV")

with st.sidebar:
    st.header("Settings")
    CSV_PATH = st.text_input("Main CSV path", CSV_PATH)
    roots_text = st.text_area("Image roots (one per line)", "\n".join(IMAGE_ROOTS), height=120)
    IMAGE_ROOTS = [r.strip() for r in roots_text.splitlines() if r.strip()]
    n_per_page = st.number_input("Items per page", 10, 200, 60, 10)
    start_idx = st.number_input("Start index (0-based)", 0, step=1, value=0)
    autosave = st.checkbox("Autosave on edit", value=True)
    st.caption("When Autosave is ON, editing a date writes to the CSV immediately.")

# Keep df in session_state so edits persist across reruns
if "df" not in st.session_state:
    st.session_state.df = load_or_init_df(CSV_PATH)
    st.session_state.CSV_PATH = CSV_PATH
else:
    # if user changed path, reload
    if st.session_state.CSV_PATH != CSV_PATH:
        st.session_state.df = load_or_init_df(CSV_PATH)
        st.session_state.CSV_PATH = CSV_PATH

df = st.session_state.df
filename_index = build_filename_index(IMAGE_ROOTS)

# Filters
with st.sidebar:
    st.header("Filters")
    # NEW: one-click filter for your target set
    show_ready_not_from_name = st.checkbox(
        "Only: date present, not from filename, and not verified",
        value=True
    )
    only_missing = st.checkbox("Only missing `date`", value=False)
    only_mismatch = st.checkbox("Only mismatched (filename vs date)", value=False)
    only_no_file_date = st.checkbox("Only where filename has NO date", value=False)
    search = st.text_input("Search filename contains", "")
    hide_verified = st.checkbox("Hide verified rows", value=True)


view = df.copy()
if show_ready_not_from_name:
    view = view[
        (~view["verified"]) &
        (view["date"].astype(str).str.strip() != "") &
        (~view["date"].isna()) &
        (~view["has_file_date"])
    ]
if only_missing:
    view = view[view["date"].isna() | (view["date"].astype(str).str.strip() == "")]
if only_mismatch:
    def mismatch(row):
        a = ("" if pd.isna(row["date"]) else str(row["date"]).strip())
        b = ("" if pd.isna(row["file_date_from_name"]) else str(row["file_date_from_name"]).strip())
        return bool(a and b and a != b)
    view = view[view.apply(mismatch, axis=1)]
if only_no_file_date:
    view = view[~view["has_file_date"]]   # <-- notice the tilde ~ (negation)
if search:
    view = view[view["file"].astype(str).str.contains(search, case=False, na=False)]
if hide_verified:
    view = view[~view["verified"]]

total = len(view)
st.write(f"Showing **{total:,}** items.")

# Pagination
page = max(1, min((total + n_per_page - 1) // n_per_page or 1,
                  st.number_input("Page", 1, max(1, (total + n_per_page - 1) // n_per_page or 1), 1)))
start = (page - 1) * n_per_page
end = min(start + n_per_page, total)
page_df = view.iloc[start:end].copy()

left, right = st.columns([1,5])
with left:
    if not page_df.empty and st.button("✅ Verify ALL on this page"):
        mask_page = df.index.isin(page_df.index)
        n_new = ((~df["verified"].fillna(False)) & mask_page).sum()
        df.loc[mask_page, "verified"] = True
        persist_df(df, st.session_state.CSV_PATH)
        st.success(f"Verified {n_new} item(s) on this page.")
        st.rerun()
with right:
    st.caption("This marks every image currently visible as verified.")

# Inline editor callbacks
def commit_date(file_key: str):
    """Called when a date field changes and autosave is ON."""
    new_val = st.session_state[file_key].strip()
    if not validate_date(new_val):
        st.session_state[file_key + "_error"] = "Invalid date format."
        return
    # clear error
    st.session_state[file_key + "_error"] = ""
    # write to df + disk
    mask = df["file"].astype(str).eq(file_key.replace("date_", "", 1))
    df.loc[mask, "date"] = new_val if new_val else pd.NA
    persist_df(df, st.session_state.CSV_PATH)

# Grid
cols = st.columns(3, gap="large")
for i, (_, row) in enumerate(page_df.iterrows()):
    col = cols[i % 3]
    with col:
        file = str(row["file"])
        img_path = filename_index.get(file, "")
        st.subheader(file, help=img_path if img_path else "Image not found in roots.")
        current_verified = bool(row.get("verified", False))

        if img_path and os.path.exists(img_path):
            st.image(img_path, use_container_width=True)
        else:
            st.warning("Image not found in roots.")

        if current_verified:
            st.info("Verified ✔")
        else:
            if st.button("✅ Verify", key=f"verify_{file}"):
                mask = df["file"].astype(str).eq(file)
                df.loc[mask, "verified"] = True
                persist_df(df, st.session_state.CSV_PATH)
                st.success("Marked as verified ✔")
                st.rerun()  # instantly hide if "Hide verified rows" is on

        current_date = "" if pd.isna(row["date"]) else str(row["date"])
        from_name = "" if pd.isna(row["file_date_from_name"]) else str(row["file_date_from_name"])

        st.write(f"**From filename:** `{from_name or '—'}`")

        key = f"date_{file}"
        err_key = key + "_error"
        if key not in st.session_state:
            st.session_state[key] = current_date
        if err_key not in st.session_state:
            st.session_state[err_key] = ""

        if autosave:
            st.text_input(
                "Edit date (saves immediately)",
                key=key,
                on_change=commit_date,
                args=(key,),
                help="Formats: DD-MM-YYYY, MM-DD-YYYY, YYYY-MM-DD (also with / or .). YY allowed."
            )
            if st.session_state[err_key]:
                st.error(st.session_state[err_key])
        else:
            new_val = st.text_input(
                "Edit date",
                value=st.session_state[key],
                key=key,
                help="Formats: DD-MM-YYYY, MM-DD-YYYY, YYYY-MM-DD (also with / or .). YY allowed."
            )
            c1, c2 = st.columns([1,1])
            with c1:
                if st.button("Save to CSV", key=f"save_{file}"):
                    if not validate_date(new_val):
                        st.error("Invalid date format.")
                    else:
                        st.session_state[key] = new_val
                        mask = df["file"].astype(str).eq(file)
                        df.loc[mask, "date"] = new_val if new_val else pd.NA
                        persist_df(df, st.session_state.CSV_PATH)
                        st.success("Saved.")

# Global save/download
st.markdown("---")
c1, c2 = st.columns(2)
with c1:
    if st.button("💾 Save CSV now"):
        persist_df(df, st.session_state.CSV_PATH)
        st.success(f"Saved to {st.session_state.CSV_PATH}")
with c2:
    st.download_button(
        "⬇️ Download current CSV",
        data=df.to_csv(index=False),
        file_name=Path(st.session_state.CSV_PATH).name,
        mime="text/csv",
    )
