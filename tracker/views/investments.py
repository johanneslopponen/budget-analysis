import csv
import io
import os
from collections import defaultdict

from django.shortcuts import render


def investments(request):
    repo_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "fonder.csv")
    investments = []
    headers = []
    currency_totals = {}
    raw_bytes = None
    if request.method == "POST" and request.FILES.get("file"):
        raw_bytes = request.FILES["file"].read()
    else:
        try:
            with open(repo_path, "rb") as fh:
                raw_bytes = fh.read()
        except Exception:
            raw_bytes = None
    if raw_bytes:
        text = None
        for enc in ("utf-8-sig", "utf-8", "utf-16", "utf-16-le", "latin-1"):
            try:
                text = raw_bytes.decode(enc)
                break
            except Exception:
                text = None
                continue
        if text is None:
            text = raw_bytes.decode("latin-1", errors="ignore")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        delimiter = "\t"
        try:
            sample = "\n".join(text.splitlines()[:10])
            sd = csv.Sniffer()
            dialect = sd.sniff(sample)
            if dialect.delimiter:
                delimiter = dialect.delimiter
        except Exception:
            first = text.splitlines()[0] if text.splitlines() else ""
            if first.count(";") > first.count("\t"):
                delimiter = ";"
            elif first.count("\t") >= first.count(";"):
                delimiter = "\t"
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = list(reader)
        if rows:
            raw_headers = [h.strip().lstrip("\ufeff") for h in rows[0]]
            headers = raw_headers
            remaining_indices = [i for i, h in enumerate(raw_headers)]

            def norm(h):
                return "".join(ch for ch in h.lower() if ch.isalnum())

            def find_header(candidates):
                for i, h in enumerate(raw_headers):
                    nh = norm(h)
                    for cand in candidates:
                        if cand in nh:
                            return i
                return None

            market_idx = None
            for i, h in enumerate(raw_headers):
                hl = h.lower()
                if "värde" in hl and "sek" in hl:
                    market_idx = i
                    break
            if market_idx is None:
                market_idx = find_header(
                    [
                        "marknadsvarde",
                        "marknadsvärde",
                        "varde",
                        "value",
                        "totalt",
                        "belopp",
                    ]
                )
            currency_idx = find_header(["valuta", "currency"])

            def parse_num(s):
                if s is None:
                    return None
                s = str(s).strip()
                if s == "":
                    return None
                s = s.strip(";").lstrip("\ufeff")
                s = s.replace("\xa0", " ").replace("\u200f", "")
                s = s.replace("kr", "")
                if s.startswith("(") and s.endswith(")"):
                    s = "-" + s[1:-1]
                s = s.replace(" ", "").replace("\t", "")
                s = s.replace("\u202f", "")
                s = s.replace(",", ".")
                filtered = "".join(ch for ch in s if (ch.isdigit() or ch in "-."))
                if filtered == "":
                    return None
                try:
                    return float(filtered)
                except Exception:
                    return None

            for row in rows[1:]:
                if len(row) < len(raw_headers):
                    row += [""] * (len(raw_headers) - len(row))
                item = {}
                for orig_idx in remaining_indices:
                    key = raw_headers[orig_idx].strip()
                    item[key] = row[orig_idx].strip()
                investments.append(item)
            totals = defaultdict(float)
            for row in rows[1:]:
                if len(row) < len(raw_headers):
                    row += [""] * (len(raw_headers) - len(row))
                currency = None
                if currency_idx is not None and currency_idx < len(row):
                    currency = row[currency_idx].strip()
                value = None
                if market_idx is not None and market_idx < len(row):
                    value = parse_num(row[market_idx])
                else:
                    for ci in remaining_indices:
                        v = parse_num(row[ci])
                        if v is not None:
                            value = v
                            break
                if value is not None:
                    if not currency:
                        currency = "UNKNOWN"
                    totals[currency] += value
            currency_totals = {k: float(v) for k, v in totals.items()}
    return render(
        request,
        "tracker/investments.html",
        {
            "investments": investments,
            "headers": headers,
            "currency_totals": currency_totals,
        },
    )
