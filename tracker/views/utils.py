import logging
from decimal import Decimal


def parse_amount(s):
    """Parse Swedish-formatted currency strings into Decimal.
    Handles values like '-6 000,00 kr', '10 000,00', '(1 234,56)'. Returns None for empty/invalid.
    """
    if s is None:
        return None
    s = str(s).strip()
    if s == "":
        return None
    # strip possible trailing semicolons and BOM
    s = s.strip(";").lstrip("\ufeff")
    # remove currency text and unicode non-breaking spaces/formatting
    s = s.replace("kr", "")
    s = s.replace("\xa0", " ")
    s = s.replace("\u200f", "")
    # handle parentheses as negative
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    # remove spaces (thousands separators) and normalize decimal comma
    s = s.replace(" ", "").replace("\t", "")
    s = s.replace(",", ".")
    # final cleanup
    try:
        return Decimal(s)
    except Exception:
        filtered = "".join(ch for ch in s if (ch.isdigit() or ch in "-."))
        if filtered == "":
            return None
        return Decimal(filtered)
