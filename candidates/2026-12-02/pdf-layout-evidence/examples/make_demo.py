"""Generate a clearly synthetic PDF with columns, a grid table, an equation and a plotted figure."""
from pathlib import Path
import sys
import fitz

out = Path(sys.argv[1])
out.parent.mkdir(parents=True, exist_ok=True)

doc = fitz.open()
page = doc.new_page(width=612, height=792)
page.insert_text((45, 48), "Synthetic paper-reading fixture", fontsize=16)
page.insert_text((45, 67), "Illustrative data only; not a real experiment.", fontsize=9)

# Left column: short body and a vector-drawn table.
page.insert_text((45, 100), "Results", fontsize=13)
page.insert_text((45, 123), "The concentration decreases with time.", fontsize=9)
page.insert_text((45, 139), "Values in the table are synthetic.", fontsize=9)
page.insert_text((45, 173), "Table 1. Synthetic concentration measurements.", fontsize=8)

x_edges = (45, 135, 205, 285)
y_edges = (185, 207, 229, 251, 273)
for x in x_edges:
    page.draw_line((x, y_edges[0]), (x, y_edges[-1]), color=(0, 0, 0), width=0.7)
for y in y_edges:
    page.draw_line((x_edges[0], y), (x_edges[-1], y), color=(0, 0, 0), width=0.7)
observations = ((0, 10, "start"), (5, 7, "sample"), (10, 5, "end"))
rows = (("Time (min)", "C (mg/L)", "Condition"),) + tuple(
    (str(time), str(concentration), condition)
    for time, concentration, condition in observations
)
for r, row in enumerate(rows):
    for c, value in enumerate(row):
        page.insert_text((x_edges[c] + 5, y_edges[r] + 15), value, fontsize=8)
page.insert_text((45, 300), "Left column: sample A.", fontsize=9)
page.insert_text((45, 316), "Observed value: 5 mg/L.", fontsize=9)

# Right column: equation and a raster figure generated from the same synthetic table.
page.insert_text((320, 100), "Methods", fontsize=13)
page.insert_text((320, 123), "A simple decay model is shown below.", fontsize=9)
page.insert_text((320, 145), "C(t) = C_0 exp(-kt)", fontsize=10)
page.insert_text((320, 173), "The source table gives 10, 7 and 5 mg/L.", fontsize=9)

chart = fitz.open()
chart_page = chart.new_page(width=480, height=280)
left, top, right, bottom = 54, 28, 452, 218
chart_page.draw_line((left, top), (left, bottom), color=(0, 0, 0), width=1)
chart_page.draw_line((left, bottom), (right, bottom), color=(0, 0, 0), width=1)
points = tuple(
    (left + time / 10 * (right - left - 12), top + (10 - concentration) / 10 * (bottom - top))
    for time, concentration, _ in observations
)
chart_page.draw_polyline(points, color=(0.05, 0.25, 0.75), width=2)
for x, y in points:
    chart_page.draw_circle((x, y), 4, color=(0.75, 0.1, 0.1), fill=(0.75, 0.1, 0.1))
for text, pos in (("0", (left - 4, bottom + 16)), ("5", (left + 184, bottom + 16)), ("10", (right - 18, bottom + 16))):
    chart_page.insert_text(pos, text, fontsize=10)
for text, pos in (("10", (left - 30, top + 4)), ("5", (left - 24, top + 108)), ("0", (left - 24, bottom + 3))):
    chart_page.insert_text(pos, text, fontsize=10)
chart_page.insert_text((190, 258), "Time (min)", fontsize=11)
chart_page.insert_text((5, 20), "C (mg/L)", fontsize=10)
chart_png = chart_page.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False).tobytes("png")
chart.close()
page.insert_image(fitz.Rect(320, 200, 560, 340), stream=chart_png)
page.insert_text((320, 358), "Figure 1. Synthetic concentration decay.", fontsize=8)
page.insert_text((320, 390), "Right column: sample B.", fontsize=9)
page.insert_text((320, 406), "Observed value: 8 mg/L.", fontsize=9)

doc.save(out)
doc.close()
print(out)
