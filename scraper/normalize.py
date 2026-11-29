"""Turn heterogeneous holding identifiers into one key per company/security."""
import json
import os
import re
import time

from .net import fetch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIGI_CACHE = os.path.join(ROOT, "docs", "data", "isin_map.json")

# Non-stock lines: cash, derivatives, other ETFs/ETNs, leveraged products.
NONSTOCK = re.compile(
    r"(현금|예금|설정현금|원화|달러|증거금|미수|미지급|콜론|선물|옵션|스왑|지수|"
    r"\bUSD\b|\bKRW\b|\bCASH\b|\bFUTURES?\b|\bFUT\b|\bOPTIONS?\b|\bSWAP\b|\bREPO\b|"
    r"\bETF\b|\bETN\b|\bINDEX\b|\bKODEX\b|\bTIGER\b|\bACE\b|\bRISE\b|\bSOL\b|\bPLUS\b|"
    r"\bHANARO\b|\bKIWOOM\b|\bKOSEF\b|\bARIRANG\b|\bKBSTAR\b|\bKOACT\b|\bTIME\b|"
    r"DIREXION|PROSHARES|ISHARES|SPDR|INVESCO QQQ|VANGUARD|\b[23]X\b|\bBULL\b|\bBEAR\b)",
    re.I)

BBG = re.compile(r"^([A-Z0-9][A-Z0-9./\-]*)\s+([A-Z]{2})(?:\s+EQUITY)?$", re.I)
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
KR_ISIN = re.compile(r"^KR7([0-9A-Z]{6})[0-9A-Z]{3}$")
KR_CODE = re.compile(r"^(?=.*\d)[0-9A-Z]{6}$")

# Bloomberg composite exchange codes by ISIN country.
COUNTRY_TO_BBG = {"US": "US", "JP": "JP", "HK": "HK", "TW": "TT", "CN": "CH", "NL": "NA",
                  "FR": "FP", "DE": "GR", "GB": "LN", "CH": "SW", "CA": "CN", "IL": "US",
                  "SE": "SS", "DK": "DC", "IT": "IM", "ES": "SM", "AU": "AU", "IN": "IN",
                  "SG": "SP", "KY": "US", "IE": "US", "BM": "US", "JE": "US", "LU": "US"}


def is_stock(h):
    hid = (h.get("id") or "").upper()
    if hid.startswith(("CASH", "KRD")):
        return False
    nm = h.get("name") or ""
    if re.search(r"\bF\s+\d{6}\b", nm) or re.search(r"\d{1,2}/\d{1,2}/\d{2,4}\s+[CP]\s?\d", nm):
        return False  # futures / listed options
    return not NONSTOCK.search(h.get("name") or "")


def name_key(name):
    s = (name or "").upper()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[-,./&']", " ", s)
    s = re.sub(r"\b(INC|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|HOLDINGS?|GROUP|SA|AG|NV|"
               r"CLASS|CL|SHS|ADR|SPON|SPONSORED|THE|COM)\b", " ", s)
    return "N:" + re.sub(r"\s+", "", s)


class Normalizer:
    def __init__(self):
        self.figi = {}
        if os.path.exists(FIGI_CACHE):
            with open(FIGI_CACHE, encoding="utf-8") as f:
                self.figi = json.load(f)

    def save(self):
        os.makedirs(os.path.dirname(FIGI_CACHE), exist_ok=True)
        with open(FIGI_CACHE, "w", encoding="utf-8") as f:
            json.dump(self.figi, f, ensure_ascii=False, indent=0, sort_keys=True)

    def resolve_isins(self, isins):
        """Map foreign ISINs to Bloomberg-style 'TICKER EX' via OpenFIGI (cached)."""
        todo = [i for i in sorted(set(isins)) if i not in self.figi]
        for n in range(0, len(todo), 10):  # 10 jobs/request, 25 requests/min without a key
            chunk = todo[n:n + 10]
            jobs = [{"idType": "ID_ISIN", "idValue": i} for i in chunk]
            try:
                txt = fetch("https://api.openfigi.com/v3/mapping", data=jobs,
                            headers={"Content-Type": "application/json"}, gap=2.6)
                res = json.loads(txt)
            except Exception:
                time.sleep(5)
                continue
            for isin, r in zip(chunk, res):
                self.figi[isin] = _pick_figi(isin, r.get("data") or [])

    def key(self, h):
        hid = (h.get("id") or "").strip().upper()
        m = KR_ISIN.match(hid)
        if m:
            return "KR:" + m.group(1)
        if KR_CODE.match(hid):
            return "KR:" + hid
        m = BBG.match(hid)
        if m:
            return "%s %s" % (m.group(1).upper(), m.group(2).upper())
        if ISIN.match(hid) and self.figi.get(hid):
            return self.figi[hid]
        return name_key(h.get("name"))


def _pick_figi(isin, data):
    want = COUNTRY_TO_BBG.get(isin[:2])
    eq = [d for d in data if d.get("marketSector") == "Equity" and d.get("ticker")] or data
    if not eq:
        return None
    for d in eq:
        if want and d.get("exchCode") == want:
            return "%s %s" % (d["ticker"], want)
    d = eq[0]
    return "%s %s" % (d.get("ticker"), d.get("exchCode"))
