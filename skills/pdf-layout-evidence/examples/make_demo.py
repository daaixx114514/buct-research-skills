"""Create a synthetic two-column page. Requires PyMuPDF."""
from pathlib import Path
import sys
import fitz

out = Path(sys.argv[1])
out.parent.mkdir(parents=True, exist_ok=True)
with fitz.open() as pdf:
    page = pdf.new_page()
    page.insert_text((45, 57), "Results", fontsize=15)
    for i, line in enumerate(("Left column: sample A.", "Observed value: 5 mg/L.", "Condition: room temperature.")):
        page.insert_text((45, 95 + i * 20), line, fontsize=10)
    for i, line in enumerate(("Right column: sample B.", "Observed value: 8 mg/L.", "Same temperature as sample A.")):
        page.insert_text((320, 95 + i * 20), line, fontsize=10)
    pdf.save(out)
