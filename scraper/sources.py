"""Per-manager holdings (PDF) collectors.

Each source returns, for one ETF ticker:
    {"file_date": "YYYYMMDD" or None, "holdings": [{"id","name","w","q"}, ...]}
w = weight %, q = shares per creation unit (CU). get(ticker, day=None): day (a date) asks for
the file of that date (past files are used to measure what managers bought or sold).
Holdings are the full list as published (cash/futures filtered later).
"""
import html
import json
import os
import re
from datetime import timedelta

from .net import fetch, fetch_json, now_kst, FetchError


# ---------------------------------------------------------------- dates
def _weekdays_after(d, n):
    out = []
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            out.append(d)
    return out


def _weekdays_upto(d, n):
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


def date_candidates(back=8):
    """Newest first: next 2 weekdays, then today/earlier weekdays."""
    today = now_kst().date()
    return _weekdays_after(today, 2) + _weekdays_upto(today, back)


def _f(x):
    if x is None:
        return None
    s = str(x).replace("%", "").replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _sorted(rows):
    rows = [r for r in rows if r["w"] is not None]
    rows.sort(key=lambda r: -r["w"])
    return rows


# ---------------------------------------------------------------- KODEX
class Kodex:
    brands = ("KODEX",)
    base = "https://www.samsungfund.com"

    def __init__(self):
        self.ids = None

    def _hdr(self, fid=""):
        return {"Referer": self.base + "/etf/product/view.do?id=" + fid,
                "Accept": "application/json"}

    def _load_ids(self, fresh=False):
        cache = None if fresh else _load_cache("kodex")
        if cache:
            self.ids = cache
            return
        ids = {}
        for page in range(1, 40):  # the API caps page size at 20 whatever pageRows says
            d = fetch_json(self.base + "/api/v1/kodex/product.do?ordrColm=NAV&ordrSort=DESC"
                           "&pageNo=%d&pageRows=50" % page, headers=self._hdr(), gap=2.5)
            found = _find_pairs(d, "stkTicker", "fId")
            if not found or set(found) <= set(ids):
                break
            ids.update(found)
        self.ids = ids
        _save_cache("kodex", ids)

    def get(self, ticker, day=None):
        if self.ids is None:
            self._load_ids()
        if ticker not in self.ids and not getattr(self, "_refreshed", False):
            self._refreshed = True  # cached list may be partial or stale: rescan once per run
            self._load_ids(fresh=True)
        fid = self.ids.get(ticker)
        if not fid:
            raise FetchError("KODEX id not found for " + ticker)
        d2 = day or date_candidates()[1]
        d = fetch_json(self.base + "/api/v1/kodex/product-pdf/%s.do?gijunYMD=%s"
                       % (fid, d2.strftime("%Y.%m.%d")), headers=self._hdr(fid), gap=6)
        pdf = d.get("pdf") or {}
        rows = [{"id": x.get("itmNo"), "name": x.get("secNm"), "w": _f(x.get("ratio")), "q": _f(x.get("applyQ"))}
                for x in pdf.get("list") or []]
        return {"file_date": pdf.get("gijunYMD"), "holdings": _sorted(rows)}


_CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "data", "id_cache.json")


def _load_cache(name):
    try:
        with open(_CACHE, encoding="utf-8") as f:
            return json.load(f).get(name)
    except (OSError, ValueError):
        return None


def _save_cache(name, ids):
    try:
        with open(_CACHE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data[name] = ids
    os.makedirs(os.path.dirname(_CACHE), exist_ok=True)
    with open(_CACHE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=0, sort_keys=True)


def _find_pairs(obj, kkey, vkey):
    out = {}
    if isinstance(obj, dict):
        if kkey in obj and vkey in obj and obj[kkey]:
            out[str(obj[kkey])] = obj[vkey]
        for v in obj.values():
            out.update(_find_pairs(v, kkey, vkey))
    elif isinstance(obj, list):
        for v in obj:
            out.update(_find_pairs(v, kkey, vkey))
    return out


# ---------------------------------------------------------------- KoAct
class KoAct:
    brands = ("KoAct",)
    base = "https://www.samsungactive.co.kr"

    def __init__(self):
        self.ids = None

    def _load_ids(self):
        ids = {}
        for page in range(1, 6):
            d = fetch_json(self.base + "/api/v1/product/etf.do?graphTerm=week&sort=DESC"
                           "&orderType=YIELD_WEEK&pageNo=%d" % page, gap=4)
            found = _find_pairs(d.get("etfs") or [], "stkTicker", "fId")
            if not found or set(found) <= set(ids):
                break
            ids.update(found)
        self.ids = ids

    def get(self, ticker, day=None):
        if self.ids is None:
            self._load_ids()
        fid = self.ids.get(ticker)
        if not fid:
            raise FetchError("KoAct id not found for " + ticker)
        d2 = day or date_candidates()[1]
        d = fetch_json(self.base + "/api/v1/product/etf-pdf/%s.do?gijunYMD=%s"
                       % (fid, d2.strftime("%Y%m%d")), gap=6)  # same Cloudflare as KODEX: go slow
        pdf = d.get("pdf") or {}
        rows = [{"id": x.get("itmNo"), "name": x.get("secNm"), "w": _f(x.get("ratio")), "q": _f(x.get("applyQ"))}
                for x in pdf.get("list") or []]
        return {"file_date": pdf.get("gijunYMD"), "holdings": _sorted(rows)}


# ---------------------------------------------------------------- TIGER
def isin_from_ticker(t):
    body = "KR7" + t + "00"
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return body + str((10 - total % 10) % 10)


class Tiger:
    brands = ("TIGER",)
    base = "https://investments.miraeasset.com/tigeretf/ko/product/search/detail"

    def _rows(self, isin, day):
        txt = fetch(self.base + "/pdfListAjax.ajax", data={
            "ksdFund": isin, "pageIndex": "1", "firstIndex": "0", "listCnt": "300",
            "fixDate": day.strftime("%Y.%m.%d"), "prfPrd": "Week01", "order": "SRD"},
            headers={"Referer": self.base + "/index.do?ksdFund=" + isin,
                     "X-Requested-With": "XMLHttpRequest"}, gap=0.8)
        rows = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", txt, re.S):
            td = [_clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if len(td) >= 5:
                rows.append({"id": td[0], "name": td[1], "w": _f(td[4]), "q": _f(td[2])})
        return _sorted(rows)

    def get(self, ticker, day=None):
        isin = isin_from_ticker(ticker)
        if day:
            if day > now_kst().date():  # the site answers future dates with its latest file
                return {"file_date": None, "holdings": []}
            return {"file_date": day.strftime("%Y%m%d"), "holdings": self._rows(isin, day)}
        today = now_kst().date()
        nxt = _weekdays_after(today, 1)[0]
        last = _weekdays_upto(today, 1)[0]
        r_last = self._rows(isin, last)
        r_next = self._rows(isin, nxt)
        if r_next and r_next != r_last:
            return {"file_date": nxt.strftime("%Y%m%d"), "holdings": r_next}
        # On a weekend 'last' (Fri) may already point at Fri's own file; the
        # site maps weekend days to the next trading day, so compare with it.
        return {"file_date": last.strftime("%Y%m%d"), "holdings": r_last or r_next}


# ---------------------------------------------------------------- ACE
class Ace:
    brands = ("ACE",)
    base = "https://papi.aceetf.co.kr/api/funds"

    def get(self, ticker, day=None):
        cd = getattr(self, "_cd", {}).get(ticker)
        if cd:
            return self._pdf(cd, day)
        d = fetch_json(self.base + "?searchValue=%s&page=1&size=5" % ticker, gap=0.6)
        cd = None
        for f in _walk_dicts(d):
            if f.get("fundCd") and ticker in json.dumps(f, ensure_ascii=False):
                cd = f["fundCd"]
                break
        if not cd:
            raise FetchError("ACE fundCd not found for " + ticker)
        self._cd = getattr(self, "_cd", {})
        self._cd[ticker] = cd
        return self._pdf(cd, day)

    def _pdf(self, cd, day):
        q = "&std_dt=" + day.strftime("%Y%m%d") if day else ""
        p = fetch_json(self.base + "/%s/pdf?page=1&size=1000%s" % (cd, q), gap=0.6)
        rows = [{"id": x.get("jm_KSC_CD"), "name": x.get("sec_NM"), "w": _f(x.get("wg")), "q": _f(x.get("cu_ITEM_CNT"))}
                for x in p.get("pdfList") or []]
        label = (p.get("std_DT") or "").replace("-", "") if day else \
            (p.get("last_STD_DT") or p.get("std_DT") or "").replace("-", "")
        return {"file_date": label or None, "holdings": _sorted(rows)}


def _walk_dicts(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            for x in _walk_dicts(v):
                yield x
    elif isinstance(o, list):
        for v in o:
            for x in _walk_dicts(v):
                yield x


# ---------------------------------------------------------------- RISE
class Rise:
    brands = ("RISE",)
    base = "https://kbam.co.kr"

    def __init__(self):
        self.ids = None

    def _load_ids(self):
        ids = {}
        for page in range(1, 20):
            d = fetch_json(self.base + "/api/products/etfs?page=%d" % page, gap=1)
            for x in d.get("page_items") or []:
                if x.get("krx_cd"):
                    ids[x["krx_cd"]] = x["fund_cd"]
            if not (d.get("page_info") or {}).get("next_page"):
                break
        self.ids = ids

    def get(self, ticker, day=None):
        if self.ids is None:
            self._load_ids()
        code = self.ids.get(ticker)
        if not code:
            raise FetchError("RISE fund_cd not found for " + ticker)
        q = "?base_dt=" + day.strftime("%Y%m%d") if day else ""
        d = fetch_json(self.base + "/api/products/etfs/%s/holdings%s" % (code, q), gap=1)
        rows = [{"id": x.get("item_cd"), "name": x.get("item_nm"), "w": _f(x.get("ratio")), "q": _f(x.get("shares"))}
                for x in d.get("items") or []]
        return {"file_date": d.get("base_dt"), "holdings": _sorted(rows)}


def _norm_name(s):
    return re.sub(r"[\s()\[\]·&\-_.]", "", s or "").upper()


# ---------------------------------------------------------------- SOL
class Sol:
    brands = ("SOL",)
    base = "https://www.soletf.com"

    def __init__(self):
        self.ids = None

    def _load_ids(self):
        d = fetch_json(self.base + "/api/common/searchByEtfNameOrFilter",
                       data={"viewCount": "300"}, gap=1)
        self.ids = {x["ETF_CD6"]: x["FUND_CD"] for x in d.get("items") or [] if x.get("ETF_CD6")}

    def get(self, ticker, day=None):
        if self.ids is None:
            self._load_ids()
        cd = self.ids.get(ticker)
        if not cd:
            raise FetchError("SOL fund_cd not found for " + ticker)
        for day in ([day] if day else date_candidates()):
            ds = day.strftime("%Y%m%d")
            lst = fetch_json(self.base + "/api/fund/pdfList?fund_cd=%s&work_dt=%s" % (cd, ds), gap=0.8)
            if lst:
                rows = [{"id": x.get("STOCK_CODE"), "name": x.get("SEC_NM"), "w": _f(x.get("WT_DISP")), "q": _f(x.get("QTY"))}
                        for x in lst]
                return {"file_date": str(lst[0].get("WORK_DT") or ds), "holdings": _sorted(rows)}
        return {"file_date": None, "holdings": []}


# ---------------------------------------------------------------- TIME
class Time:
    brands = ("TIME",)
    base = "https://timeetf.co.kr"

    def __init__(self):
        self.ids = None

    def _load_ids(self, fresh=False):
        cache = None if fresh else _load_cache("time")
        if cache:
            self.ids = cache
            return
        ids = {}
        misses = 0
        for idx in range(1, 80):
            try:
                txt = fetch(self.base + "/m11_view.php?idx=%d" % idx, gap=0.5, retries=0)
            except FetchError:
                misses += 1
                if misses > 12:
                    break
                continue
            m = re.search(r"<title>[^<]*\(([0-9A-Z]{6})\)\s*</title>", txt)
            if m:
                ids[m.group(1)] = idx
                misses = 0
            else:
                misses += 1
                if misses > 12:
                    break
        self.ids = ids
        _save_cache("time", ids)

    def get(self, ticker, day=None):
        want = day
        if self.ids is None:
            self._load_ids()
        if ticker not in self.ids:  # new listing: rescan once
            self._load_ids(fresh=True)
        idx = self.ids.get(ticker)
        if not idx:
            raise FetchError("TIME idx not found for " + ticker)
        for day in ([want] if want else date_candidates()):
            txt = fetch(self.base + "/m11_view.php?idx=%d&pdfDate=%s" % (idx, day.strftime("%Y-%m-%d")), gap=0.6)
            i = txt.find('name="pdfForm"')
            seg = txt[i:] if i >= 0 else txt
            j = seg.find("<tbody")
            k = seg.find("</tbody>", j)
            rows = []
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", seg[j:k], re.S):
                td = [_clean(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                if len(td) >= 5:
                    rows.append({"id": td[0], "name": td[1], "w": _f(td[4]), "q": _f(td[2])})
            rows = _sorted(rows)
            if rows:
                return {"file_date": day.strftime("%Y%m%d"), "holdings": rows}
        return {"file_date": None, "holdings": []}


# ---------------------------------------------------------------- Naver (fallback, top-10 only)
_naver_cache = {}


def NAVER_JSON(ticker):
    if ticker not in _naver_cache:
        _naver_cache[ticker] = fetch_json(
            "https://m.stock.naver.com/api/stock/%s/etfAnalysis" % ticker,
            headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"}, gap=0.5)
    return _naver_cache[ticker]


class Naver:
    brands = ()

    def get(self, ticker, day=None):
        if day:
            return {"file_date": None, "holdings": []}  # no history on Naver
        d = NAVER_JSON(ticker)
        rows = [{"id": x.get("itemCode") or "", "name": x.get("itemName"), "w": _f(x.get("etfWeight")),
                 "q": _f(x.get("stockCount"))}
                for x in d.get("etfTop10MajorConstituentAssets") or []]
        return {"file_date": None, "holdings": _sorted(rows)}


class Funetf:
    """funetf.co.kr: the full KRX PDF (shares per CU, weight) of any Korean ETF, for any past date.
    Used for managers without their own feed, and as a fallback when a manager site fails."""
    brands = ()
    url = "https://www.funetf.co.kr/api/public/product/view/etfpdf?itemId=%s&etfPdfYmd=%s"

    def get(self, ticker, day=None):
        days = [day] if day else date_candidates(back=6)
        isin = isin_from_ticker(ticker)
        for d in days:
            if d > now_kst().date() + timedelta(days=3):
                continue
            label = d.strftime("%Y%m%d")
            rows = fetch_json(self.url % (isin, label), headers={"User-Agent": _UA}, gap=1.0) or []
            if rows:
                out = [{"id": x.get("ticker") or x.get("grpItmNo") or "", "name": x.get("citmNm"),
                        "w": _f(x.get("evP")), "q": _f(x.get("icuStkc"))} for x in rows]
                return {"file_date": label, "holdings": _sorted(out)}
        return {"file_date": None, "holdings": []}


_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
SOURCES = [Kodex(), KoAct(), Tiger(), Ace(), Rise(), Sol(), Time()]
NAVER = Naver()
FUNETF = Funetf()


def source_for(name):
    brand = name.split()[0]
    for s in SOURCES:
        if brand in s.brands:
            return s
    return FUNETF
