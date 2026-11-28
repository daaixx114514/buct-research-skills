"""Export one set of calculated values to editable TeX macros and a provenance ledger.

Copy this file alongside a manuscript's data-preparation script when that project
needs it. The generated project runs with Python 3.9+ and the standard library.
"""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import re


ESCAPE = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
          "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
          "^": r"\textasciicircum{}"}


class ManuscriptValues:
    def __init__(self):
        self.entries = {}

    def add(self, key, value, *, source, calculation=None, unit=None, places=None):
        """Use source to identify raw cells/rows, a paper locator, or a signed record."""
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]*", key) or key in self.entries:
            raise ValueError(f"invalid or duplicate manuscript value key: {key}")
        if not source or value is None:
            raise ValueError(f"provide a value and source locator for {key}")
        raw = str(value)
        if not raw.strip() or "\n" in raw or "\r" in raw:
            raise ValueError(f"{key}: use a single-line value")
        shown = raw
        if places is not None:
            d = Decimal(raw)
            if not d.is_finite() or type(places) is not int or not 0 <= places <= 16:
                raise ValueError(f"{key}: expected finite number and 0..16 decimal places")
            shown = format(d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP), "f")
        self.entries[key] = dict(value=raw, display=shown, unit=unit, source=source, calculation=calculation)

    def write(self, tex, ledger):
        """Write after validation so all uses of one key share the same displayed value."""
        if not self.entries:
            raise ValueError("no manuscript values")
        tex, ledger = Path(tex), Path(ledger)
        if tex.resolve() == ledger.resolve():
            raise ValueError("TeX and JSON need distinct paths")
        lines = [r"\newcommand{\ManuscriptValue}[1]{\ifcsname mval:#1\endcsname"
                 r"\csname mval:#1\endcsname\else\PackageError{manuscript-values}"
                 r"{Unknown value #1}{Check the preparation script and rerun it}\fi}"]
        for key, item in self.entries.items():
            safe = "".join(ESCAPE.get(ch, ch) for ch in item["display"])
            lines.append(r"\expandafter\def\csname mval:" + key + r"\endcsname{" + safe + "}")
        contents = [(tex, "\n".join(lines)+"\n"), (ledger, json.dumps(self.entries, ensure_ascii=False, indent=2)+"\n")]
        for path, data in contents:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")
