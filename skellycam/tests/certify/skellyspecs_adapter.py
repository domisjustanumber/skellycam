"""The adapter of skellycam for the suite `certify-reports` of skellyspecs (its implementer-guide.md)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HEADINGS = ("Codes of skellycam", "Notice codes")


def certify_templates():
    return ROOT / "certify-templates.toml"


def certify_reason_codes():
    """The first cell of each row of the two code tables. A code in "<" and ">" is the name of a class, not one code."""
    codes, heading = [], ""
    for line in (ROOT / "skellycam" / "REASON_CODES.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
        elif line.startswith("|") and heading in HEADINGS:
            code = line.strip()[1:-1].split("|")[0].strip().strip("`")
            if code not in ("Code", "") and not set(code) <= set("-:") and not code.startswith("<"):
                codes.append(code)
    return codes
