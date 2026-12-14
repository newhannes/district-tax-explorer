### --- PDF export for District Mode --- ###
from io import BytesIO

import matplotlib
matplotlib.use("Agg")  # headless backend for Streamlit Cloud
import matplotlib.pyplot as plt
import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace

from helper_functions import df, rank_district_df, hunter, emerald, jade, pearl, gold

LOGO = "inputs/HBR_Logo_Primary.png"
SOURCE_NOTE = (
    "Source: IRS Statistics of Income, individual income tax returns processed in calendar year 2022 "
    "(tax year 2021), by congressional district. Amounts (not numbers) are in thousands of dollars. "
    "Rank is out of all districts, where 1 is the highest value."
)


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _latin1(text):
    """fpdf2 core fonts are latin-1 only; swap out anything else."""
    text = str(text)
    for a, b in {"—": "-", "–": "-", "‘": "'", "’": "'", "“": '"', "”": '"'}.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def _fmt_value(variable, value):
    if variable.startswith("Percentage"):
        return f"{value:.1f}%"
    return f"{value:,.0f}"


def _representative_line(district):
    row = df[df["District"] == district].iloc[0]
    rep, party = row["Representative"], row["Party"]
    if pd.isna(rep):
        return "Representative: none in data (vacancy or redistricting)"
    return f"Represented by {rep} ({party})"


def _district_chart_png(district, variable):
    """Static version of helper_functions.plot_district: highest / district / lowest + median."""
    hi_d, hi_v = df.loc[df[variable].idxmax(), "District"], df[variable].max()
    lo_d, lo_v = df.loc[df[variable].idxmin(), "District"], df[variable].min()
    d_v = df.loc[df["District"] == district, variable].values[0]
    median = df[variable].median()

    if district == hi_d:
        bars = [(f"{district}\n(District, highest)", d_v, gold), (f"{lo_d}\n(Lowest)", lo_v, jade)]
    elif district == lo_d:
        bars = [(f"{district}\n(District, lowest)", d_v, gold), (f"{hi_d}\n(Highest)", hi_v, emerald)]
    else:
        bars = [(f"{hi_d}\n(Highest)", hi_v, emerald), (f"{district}\n(District)", d_v, gold), (f"{lo_d}\n(Lowest)", lo_v, jade)]

    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=200)
    labels, values, colors = zip(*bars)
    ax.bar(labels, values, color=colors, width=0.6)
    for i, v in enumerate(values):
        ax.annotate(_fmt_value(variable, v), (i, v), ha="center", va="bottom", fontsize=8,
                    xytext=(0, 2), textcoords="offset points", zorder=5,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1))
    ax.axhline(median, color="grey", linewidth=2, linestyle="-.", label=f"Median ({_fmt_value(variable, median)})")
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: _fmt_value(variable, v)))
    ax.tick_params(labelsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_ylim(0, max(values + (median,)) * 1.15)
    fig.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


class _ReportPDF(FPDF):
    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7)
        self.set_text_color(120, 120, 120)
        self.cell(0, 5, f"Page {self.page_no()}/{{nb}}", align="R")


def build_district_pdf(district, variables=()):
    """Return PDF bytes: header, selected-variable charts, then the all-variables table."""
    pdf = _ReportPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(15, 15, 15)
    pdf.add_page()

    # Header
    logo_w = 100  # mm; logo is 1200x320 px, so ~26.7 mm tall
    pdf.image(LOGO, x=(pdf.w - logo_w) / 2, y=12, w=logo_w)
    pdf.set_y(12 + logo_w * 320 / 1200 + 5)
    pdf.set_text_color(*_hex_to_rgb(hunter))
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 9, _latin1(f"{district} Congressional District Tax Report"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(60, 60, 60)
    pdf.cell(0, 6, _latin1(_representative_line(district)), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, _latin1(SOURCE_NOTE), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Selected-variable charts (dedupe if the same variable was picked twice)
    district_df = rank_district_df(district)
    for var in dict.fromkeys(variables):
        if pdf.get_y() > 180:
            pdf.add_page()
        rank = int(district_df.loc[var, "Rank"])
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*_hex_to_rgb(emerald))
        pdf.multi_cell(0, 6, _latin1(var), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 5, _latin1(f"Rank: #{rank} of {len(df)}  ({district_df.loc[var, 'Percentile']} percentile)"),
                 new_x="LMARGIN", new_y="NEXT")
        pdf.image(_district_chart_png(district, var), x=15, w=pdf.epw)
        pdf.ln(2)

    # All-variables table
    if variables:
        pdf.add_page()
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*_hex_to_rgb(emerald))
    pdf.cell(0, 7, _latin1(f"{district}: All Variables, Sorted by Rank"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_draw_color(200, 200, 200)
    heading = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=_hex_to_rgb(emerald))
    with pdf.table(
        col_widths=(118, 18, 22, 28),
        text_align=("LEFT", "RIGHT", "RIGHT", "RIGHT"),
        headings_style=heading,
        cell_fill_color=_hex_to_rgb(pearl),
        cell_fill_mode="ROWS",
        line_height=4.2,
        repeat_headings=1,
    ) as table:
        table.row(["Variable", "Rank", "Percentile", "Value"])
        for var, r in district_df.iterrows():
            table.row([_latin1(var), str(int(r["Rank"])), str(r["Percentile"]), _fmt_value(var, r["Value"])])

    return bytes(pdf.output())
