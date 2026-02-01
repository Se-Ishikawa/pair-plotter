# pair-plotter.py
# Lightweight pair-plot generator (matplotlib + pandas only)
# - Lower triangle: scatter
# - Diagonal: histogram
# - Upper triangle: correlation coefficient
#
# Extra:
# - Robust settings reader (CSV utf-8/utf-8-sig/cp932 OR Excel xlsx even if misnamed .csv)
# - Robust input CSV reader (utf-8/utf-8-sig/cp932)
# - Optional: export each cell as individual PNGs (scatter/diag/corr-text)
# - Column-name normalization for robust use_columns matching
#
# Improvements (configurable):
# ① Annotate correlation on individual scatter plots
# ② Optional regression line on scatter plots
# ③ Optional shared axis limits (none / by_variable / global)
# ④ Optional outlier highlighting (z-score)
#
# Usage:
#   python pair-plotter.py
#
# Files:
#   settings.csv (key,value)  ※CSVでもExcelでもOK（中身判定）
#   input CSV specified by settings

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# -----------------------------
# Settings
# -----------------------------
@dataclass
class Settings:
    input_csv: str = "input data.csv"
    output_dir: str = "output"
    use_columns: Optional[List[str]] = None  # None -> auto numeric
    max_cols: int = 8
    dropna: str = "any"   # any / all / none
    sample_n: int = 0     # 0 -> use all
    diag: str = "hist"    # hist only for now
    show_corr: bool = True
    figsize: float = 12.0
    alpha: float = 0.5
    marker_size: float = 8.0
    dpi: int = 200
    export_corr_csv: bool = True
    corr_method: str = "pearson"  # pearson / spearman

    # --- individual export ---
    export_individual: bool = False
    export_scatter: bool = True
    export_diag: bool = True
    export_corr_text: bool = False
    individual_dir: str = "individual"

    # --- improvements (①〜④) ---
    annotate_scatter_corr: bool = True   # ①
    regression_line: bool = False        # ②
    share_axis_limits: str = "none"      # ③: none / by_variable / global
    axis_pad_frac: float = 0.05          # ③: padding fraction for limits
    outlier_mode: str = "none"           # ④: none / zscore
    outlier_z: float = 2.0               # ④: z-score threshold
    outlier_marker: str = "x"            # ④: marker for outliers
    outlier_size_mult: float = 2.0       # ④: size multiplier for outliers
    outlier_alpha: float = 1.0           # ④: alpha for outliers

    # --- outlier controls (NEW) ---
    show_outliers: bool = True           # show outlier markers
    exclude_outliers_from_corr: bool = False  # compute corr on data without outlier rows


# -----------------------------
# Robust file readers
# -----------------------------
def _is_xlsx_like(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm", ".xls"):
        return True
    try:
        with open(path, "rb") as f:
            head = f.read(2)
        return head == b"PK"  # xlsx is zip
    except Exception:
        return False


def read_settings_table(path: str) -> pd.DataFrame:
    if _is_xlsx_like(path):
        try:
            return pd.read_excel(path, sheet_name=0)
        except ImportError as e:
            raise ImportError(
                "Reading Excel settings requires openpyxl. Install it: pip install openpyxl"
            ) from e

    last_err: Optional[Exception] = None
    for enc in ("utf-8-sig", "utf-8", "cp932"):
        try:
            return pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError as e:
            last_err = e

    raise UnicodeDecodeError(
        "unknown", b"", 0, 1,
        f"Failed to decode settings as CSV (utf-8-sig/utf-8/cp932). Last error: {last_err}"
    )


def read_csv_fallback(path: str, **kwargs) -> pd.DataFrame:
    last_err: Optional[Exception] = None
    for enc in ("utf-8-sig", "utf-8", "cp932"):
        try:
            return pd.read_csv(path, encoding=enc, **kwargs)
        except UnicodeDecodeError as e:
            last_err = e
    raise UnicodeDecodeError(
        "unknown", b"", 0, 1,
        f"Failed to decode CSV with utf-8-sig/utf-8/cp932. Last error: {last_err}"
    )


# -----------------------------
# Column normalization (use_columns robustness)
# -----------------------------
def _norm_colname(x: str) -> str:
    s = "" if x is None else str(x)
    s = s.replace("\ufeff", "")      # BOM
    s = s.replace("\u200b", "")      # zero-width space
    s = s.replace("\u3000", " ")     # full-width space
    s = s.strip()
    s = re.sub(r"\s+", " ", s)
    return s.casefold()


def _safe_filename(x: str) -> str:
    return re.sub(r'[\\/:*?"<>| ]+', "_", str(x))


# -----------------------------
# Settings loader
# -----------------------------
def load_settings_csv(path: str) -> Settings:
    if not os.path.exists(path):
        raise FileNotFoundError(f"settings file not found: {path}")

    df = read_settings_table(path)

    cols = [str(c).strip().lower() for c in df.columns]
    df.columns = cols

    if "key" not in df.columns or "value" not in df.columns:
        if df.shape[1] >= 2:
            df = df.iloc[:, :2].copy()
            df.columns = ["key", "value"]
        else:
            raise ValueError("settings file must have columns: key,value (or at least 2 columns).")

    kv: Dict[str, str] = {}
    for _, row in df.iterrows():
        k = str(row["key"]).strip()
        v = "" if pd.isna(row["value"]) else str(row["value"]).strip()
        if k:
            kv[k] = v

    s = Settings()

    def get_str(key: str, default: str) -> str:
        return kv.get(key, default).strip()

    def get_int(key: str, default: int) -> int:
        val = kv.get(key, str(default)).strip()
        try:
            return int(float(val))
        except Exception:
            return default

    def get_float(key: str, default: float) -> float:
        val = kv.get(key, str(default)).strip()
        try:
            return float(val)
        except Exception:
            return default

    def get_bool(key: str, default: bool) -> bool:
        val = kv.get(key, "1" if default else "0").strip().lower()
        if val in ("1", "true", "yes", "y", "on"):
            return True
        if val in ("0", "false", "no", "n", "off"):
            return False
        return default

    # base
    s.input_csv = get_str("input_csv", s.input_csv)
    s.output_dir = get_str("output_dir", s.output_dir)

    use_cols_raw = get_str("use_columns", "")
    if use_cols_raw:
        parts = re.split(r"[;,]\s*|\s+", use_cols_raw.strip())
        parts = [p for p in parts if p]
        s.use_columns = parts if parts else None
    else:
        s.use_columns = None

    s.max_cols = max(1, get_int("max_cols", s.max_cols))
    s.dropna = get_str("dropna", s.dropna).lower()
    s.sample_n = max(0, get_int("sample_n", s.sample_n))
    s.diag = get_str("diag", s.diag).lower()
    s.show_corr = get_bool("show_corr", s.show_corr)
    s.figsize = get_float("figsize", s.figsize)
    s.alpha = get_float("alpha", s.alpha)
    s.marker_size = get_float("marker_size", s.marker_size)
    s.dpi = max(72, get_int("dpi", s.dpi))
    s.export_corr_csv = get_bool("export_corr_csv", s.export_corr_csv)
    s.corr_method = get_str("corr_method", s.corr_method).lower()

    # individual export
    s.export_individual = get_bool("export_individual", s.export_individual)
    s.export_scatter = get_bool("export_scatter", s.export_scatter)
    s.export_diag = get_bool("export_diag", s.export_diag)
    s.export_corr_text = get_bool("export_corr_text", s.export_corr_text)
    s.individual_dir = get_str("individual_dir", s.individual_dir)

    # improvements ①〜④
    s.annotate_scatter_corr = get_bool("annotate_scatter_corr", s.annotate_scatter_corr)
    s.regression_line = get_bool("regression_line", s.regression_line)
    s.share_axis_limits = get_str("share_axis_limits", s.share_axis_limits).lower()
    s.axis_pad_frac = get_float("axis_pad_frac", s.axis_pad_frac)
    s.outlier_mode = get_str("outlier_mode", s.outlier_mode).lower()
    s.outlier_z = get_float("outlier_z", s.outlier_z)
    s.outlier_marker = get_str("outlier_marker", s.outlier_marker)
    s.outlier_size_mult = get_float("outlier_size_mult", s.outlier_size_mult)
    s.outlier_alpha = get_float("outlier_alpha", s.outlier_alpha)
    s.show_outliers = get_bool("show_outliers", s.show_outliers)
    s.exclude_outliers_from_corr = get_bool("exclude_outliers_from_corr", s.exclude_outliers_from_corr)

    if s.corr_method not in ("pearson", "spearman"):
        s.corr_method = "pearson"
    if s.dropna not in ("any", "all", "none"):
        s.dropna = "any"
    if s.share_axis_limits not in ("none", "by_variable", "global"):
        s.share_axis_limits = "none"
    if s.outlier_mode not in ("none", "zscore"):
        s.outlier_mode = "none"
    if s.axis_pad_frac < 0:
        s.axis_pad_frac = 0.0
    if s.outlier_z <= 0:
        s.outlier_z = 2.0
    if s.outlier_size_mult <= 0:
        s.outlier_size_mult = 2.0

    return s


# -----------------------------
# Helpers for plotting ①〜④
# -----------------------------
def _compute_axis_limits(data: pd.DataFrame, cols: List[str], s: Settings) -> Tuple[Dict[str, Tuple[float, float]], Tuple[float, float]]:
    """
    Returns:
      per_var_limits: {col: (min,max)} with padding
      global_limits: (min,max) across all columns with padding
    """
    per_var: Dict[str, Tuple[float, float]] = {}
    all_vals: List[float] = []
    for c in cols:
        v = pd.to_numeric(data[c], errors="coerce").dropna().to_numpy(dtype=float)
        if v.size == 0:
            continue
        vmin = float(np.nanmin(v))
        vmax = float(np.nanmax(v))
        if vmin == vmax:
            pad = 1.0 if vmin == 0 else abs(vmin) * 0.05
            vmin -= pad
            vmax += pad
        else:
            pad = (vmax - vmin) * s.axis_pad_frac
            vmin -= pad
            vmax += pad
        per_var[c] = (vmin, vmax)
        all_vals.extend(list(v))

    if len(all_vals) == 0:
        return per_var, (0.0, 1.0)

    gmin = float(np.nanmin(all_vals))
    gmax = float(np.nanmax(all_vals))
    if gmin == gmax:
        pad = 1.0 if gmin == 0 else abs(gmin) * 0.05
        gmin -= pad
        gmax += pad
    else:
        pad = (gmax - gmin) * s.axis_pad_frac
        gmin -= pad
        gmax += pad

    return per_var, (gmin, gmax)


def _scatter_outlier_mask(x: np.ndarray, y: np.ndarray, s: Settings) -> np.ndarray:
    """
    Outliers by z-score per axis: outlier if abs(zx)>=thr OR abs(zy)>=thr
    """
    if s.outlier_mode != "zscore":
        return np.zeros_like(x, dtype=bool)

    def zscore(a: np.ndarray) -> np.ndarray:
        m = np.nanmean(a)
        sd = np.nanstd(a)
        if not np.isfinite(sd) or sd == 0:
            return np.zeros_like(a, dtype=float)
        return (a - m) / sd

    zx = zscore(x)
    zy = zscore(y)
    return (np.abs(zx) >= s.outlier_z) | (np.abs(zy) >= s.outlier_z)


def _row_outlier_mask(df: pd.DataFrame, cols: List[str], s: Settings) -> np.ndarray:
    """
    Row-level outlier flag:
    - if outlier_mode != 'zscore' -> all False
    - else: for each column, compute z-score; row is outlier if ANY column exceeds threshold.
    This is used for optionally excluding outlier rows from correlation computation.
    """
    if s.outlier_mode != "zscore":
        return np.zeros(len(df), dtype=bool)
    if not cols:
        return np.zeros(len(df), dtype=bool)

    mask = np.zeros(len(df), dtype=bool)
    for c in cols:
        if c not in df.columns:
            continue
        a = pd.to_numeric(df[c], errors="coerce").to_numpy(dtype=float)
        m = np.nanmean(a)
        sd = np.nanstd(a)
        if not np.isfinite(sd) or sd == 0:
            continue
        z = (a - m) / sd
        mask |= np.abs(z) >= s.outlier_z
    return mask


def _draw_scatter(ax, x: np.ndarray, y: np.ndarray, xcol: str, ycol: str, s: Settings, corr_df: Optional[pd.DataFrame] = None):
    """
    Scatter with optional:
      - outlier highlight (marker 'x' overlay)
      - regression line
      - correlation annotation
    """
    # Clean finite
    mask = np.isfinite(x) & np.isfinite(y)
    x2 = x[mask]
    y2 = y[mask]
    if x2.size == 0:
        ax.text(0.5, 0.5, "no data", ha="center", va="center")
        return

    out_mask = _scatter_outlier_mask(x2, y2, s) if s.show_outliers else np.zeros_like(x2, dtype=bool)
    normal_mask = ~out_mask

    # normal points
    ax.scatter(x2[normal_mask], y2[normal_mask], s=s.marker_size, alpha=s.alpha)

    # outliers overlay (no explicit color)
    if out_mask.any():
        ax.scatter(
            x2[out_mask], y2[out_mask],
            s=s.marker_size * s.outlier_size_mult,
            alpha=s.outlier_alpha,
            marker=s.outlier_marker
        )

    # regression line (simple linear)
    if s.regression_line and x2.size >= 2:
        try:
            x_fit = x2
            y_fit = y2
            # if outliers are present, fit using non-outlier points for robustness
            if out_mask.any() and (~out_mask).sum() >= 2:
                x_fit = x2[~out_mask]
                y_fit = y2[~out_mask]
            coef = np.polyfit(x_fit, y_fit, 1)
            xs = np.linspace(np.nanmin(x2), np.nanmax(x2), 100)
            ys = coef[0] * xs + coef[1]
            ax.plot(xs, ys)
        except Exception:
            pass

    # annotate correlation (uses corr_df if provided, otherwise compute quickly)
    if s.annotate_scatter_corr:
        r = None
        if corr_df is not None:
            try:
                r = float(corr_df.loc[ycol, xcol])
            except Exception:
                r = None
        if r is None:
            try:
                r = float(pd.Series(x2).corr(pd.Series(y2), method=s.corr_method))
            except Exception:
                r = float("nan")

        txt = f"r = {r:.3f}" if np.isfinite(r) else "r = NaN"
        # place in axes coords
        ax.text(0.98, 0.98, txt, ha="right", va="top", transform=ax.transAxes, fontsize=10)


# -----------------------------
# Core
# -----------------------------
def pick_columns(df: pd.DataFrame, s: Settings) -> List[str]:
    if s.use_columns:
        col_map = {_norm_colname(c): c for c in df.columns}
        matched: List[str] = []
        for c in s.use_columns:
            key = _norm_colname(c)
            if key in col_map:
                matched.append(col_map[key])

        if not matched:
            raise ValueError(
                "use_columns is specified but none matched columns in the CSV.\n"
                f"- use_columns: {s.use_columns}\n"
                f"- available columns: {list(df.columns)}\n"
                "Hint: set use_columns blank to auto-pick numeric columns, or copy-paste exact header names."
            )

        return matched[: s.max_cols]

    num_df = df.select_dtypes(include=[np.number])
    cols = list(num_df.columns)[: s.max_cols]
    if len(cols) < 2:
        raise ValueError(
            "Need at least 2 numeric columns for pair plot. "
            "Please specify use_columns or provide numeric columns."
        )
    return cols


def apply_dropna(df: pd.DataFrame, cols: List[str], s: Settings) -> pd.DataFrame:
    sub = df[cols].copy()
    if s.dropna == "none":
        return sub
    if s.dropna == "all":
        return sub.dropna(how="all")
    return sub.dropna(how="any")


def maybe_sample(df: pd.DataFrame, n: int) -> pd.DataFrame:
    if n and len(df) > n:
        return df.sample(n=n, random_state=0)
    return df


def corr_label(r: float) -> str:
    if np.isnan(r):
        return "r = NaN"
    return f"r = {r:.3f}"


def export_individual_plots(data: pd.DataFrame, cols: List[str], s: Settings) -> None:
    out_dir = os.path.join(s.output_dir, s.individual_dir)
    os.makedirs(out_dir, exist_ok=True)
    # correlation source (optionally exclude outlier rows)
    corr_source = data
    if s.exclude_outliers_from_corr and s.outlier_mode == "zscore":
        row_out = _row_outlier_mask(data, cols, s)
        if (~row_out).sum() >= 3:
            corr_source = data.loc[~row_out].copy()

    corr_df = corr_source[cols].corr(method=s.corr_method)
    per_var_limits, global_limits = _compute_axis_limits(data, cols, s)

    # Diagonal hist
    if s.export_diag:
        for c in cols:
            fig = plt.figure(figsize=(4, 4), dpi=s.dpi)
            ax = fig.add_subplot(111)
            x = pd.to_numeric(data[c], errors="coerce").to_numpy(dtype=float, copy=False)
            ax.hist(x[np.isfinite(x)], bins=30)
            ax.set_title(f"Hist: {c}")
            ax.set_xlabel(c)
            ax.set_ylabel("count")
            if s.share_axis_limits == "global":
                ax.set_xlim(global_limits)
            elif s.share_axis_limits == "by_variable" and c in per_var_limits:
                ax.set_xlim(per_var_limits[c])
            out = os.path.join(out_dir, f"diag__{_safe_filename(c)}.png")
            fig.savefig(out, bbox_inches="tight")
            plt.close(fig)

    # Lower triangle scatter (x=cols[j], y=cols[i])
    if s.export_scatter:
        for i in range(1, len(cols)):
            for j in range(0, i):
                ycol = cols[i]
                xcol = cols[j]
                fig = plt.figure(figsize=(4, 4), dpi=s.dpi)
                ax = fig.add_subplot(111)

                x = pd.to_numeric(data[xcol], errors="coerce").to_numpy(dtype=float, copy=False)
                y = pd.to_numeric(data[ycol], errors="coerce").to_numpy(dtype=float, copy=False)

                _draw_scatter(ax, x, y, xcol, ycol, s, corr_df=corr_df)

                ax.set_title(f"{ycol} vs {xcol}")
                ax.set_xlabel(xcol)
                ax.set_ylabel(ycol)

                # ③ shared axis limits
                if s.share_axis_limits == "global":
                    ax.set_xlim(global_limits)
                    ax.set_ylim(global_limits)
                elif s.share_axis_limits == "by_variable":
                    if xcol in per_var_limits:
                        ax.set_xlim(per_var_limits[xcol])
                    if ycol in per_var_limits:
                        ax.set_ylim(per_var_limits[ycol])

                out = os.path.join(out_dir, f"scatter__{_safe_filename(ycol)}_vs_{_safe_filename(xcol)}.png")
                fig.savefig(out, bbox_inches="tight")
                plt.close(fig)

    # Upper triangle correlation text (optional)
    if s.export_corr_text:
        for i in range(0, len(cols)):
            for j in range(i + 1, len(cols)):
                ycol = cols[i]
                xcol = cols[j]
                r = corr_df.loc[ycol, xcol]

                fig = plt.figure(figsize=(4, 4), dpi=s.dpi)
                ax = fig.add_subplot(111)
                ax.axis("off")
                ax.text(0.5, 0.55, f"r = {r:.3f}", ha="center", va="center", fontsize=24)
                ax.text(0.5, 0.40, f"{ycol} vs {xcol}", ha="center", va="center", fontsize=10)
                out = os.path.join(out_dir, f"corr__{_safe_filename(ycol)}_vs_{_safe_filename(xcol)}.png")
                fig.savefig(out, bbox_inches="tight")
                plt.close(fig)


def make_pairplot(df: pd.DataFrame, cols: List[str], s: Settings) -> Tuple[str, Optional[str]]:
    os.makedirs(s.output_dir, exist_ok=True)

    data = apply_dropna(df, cols, s)
    data = maybe_sample(data, s.sample_n)
    # correlation source (optionally exclude outlier rows)
    corr_source = data
    if s.exclude_outliers_from_corr and s.outlier_mode == "zscore":
        row_out = _row_outlier_mask(data, cols, s)
        if (~row_out).sum() >= 3:
            corr_source = data.loc[~row_out].copy()

    corr_df = corr_source[cols].corr(method=s.corr_method)
    per_var_limits, global_limits = _compute_axis_limits(data, cols, s)

    # Optional: export individual plots
    if s.export_individual:
        export_individual_plots(data, cols, s)

    n = len(cols)
    fig = plt.figure(figsize=(s.figsize, s.figsize), dpi=s.dpi)
    gs = fig.add_gridspec(nrows=n, ncols=n, wspace=0.08, hspace=0.08)

    for i, ycol in enumerate(cols):
        for j, xcol in enumerate(cols):
            ax = fig.add_subplot(gs[i, j])

            if i < n - 1:
                ax.set_xticklabels([])
            else:
                ax.set_xlabel(xcol, fontsize=9)

            if j > 0:
                ax.set_yticklabels([])
            else:
                ax.set_ylabel(ycol, fontsize=9)

            if i == j:
                x = pd.to_numeric(data[xcol], errors="coerce").to_numpy(dtype=float, copy=False)
                ax.hist(x[np.isfinite(x)], bins=30)
                ax.grid(False)

                # optional shared x limits for hist
                if s.share_axis_limits == "global":
                    ax.set_xlim(global_limits)
                elif s.share_axis_limits == "by_variable" and xcol in per_var_limits:
                    ax.set_xlim(per_var_limits[xcol])

            elif i > j:
                x = pd.to_numeric(data[xcol], errors="coerce").to_numpy(dtype=float, copy=False)
                y = pd.to_numeric(data[ycol], errors="coerce").to_numpy(dtype=float, copy=False)

                _draw_scatter(ax, x, y, xcol, ycol, s, corr_df=corr_df)
                ax.grid(False)

                # optional shared limits
                if s.share_axis_limits == "global":
                    ax.set_xlim(global_limits)
                    ax.set_ylim(global_limits)
                elif s.share_axis_limits == "by_variable":
                    if xcol in per_var_limits:
                        ax.set_xlim(per_var_limits[xcol])
                    if ycol in per_var_limits:
                        ax.set_ylim(per_var_limits[ycol])

            else:
                ax.axis("off")
                if s.show_corr:
                    r = corr_df.loc[ycol, xcol]
                    ax.text(0.5, 0.5, corr_label(r), ha="center", va="center", fontsize=11)

    title = f"Pair Plot (n={len(data)})"
    fig.suptitle(title, fontsize=12)
    out_png = os.path.join(s.output_dir, "pairplot.png")
    fig.savefig(out_png, bbox_inches="tight")
    plt.close(fig)

    out_corr = None
    if s.export_corr_csv:
        out_corr = os.path.join(s.output_dir, "correlation.csv")
        corr_df.to_csv(out_corr, encoding="utf-8-sig")

    return out_png, out_corr


def main():
    s = load_settings_csv("settings.csv")
    if not os.path.exists(s.input_csv):
        raise FileNotFoundError(f"input csv not found: {s.input_csv}")

    df = read_csv_fallback(s.input_csv)

    cols = pick_columns(df, s)
    out_png, out_corr = make_pairplot(df, cols, s)

    print(f"Columns used: {cols}")
    print(f"Pair plot written: {out_png}")
    if out_corr:
        print(f"Correlation CSV written: {out_corr}")
    if s.export_individual:
        print(f"Individual plots written to: {os.path.join(s.output_dir, s.individual_dir)}")


if __name__ == "__main__":
    main()
