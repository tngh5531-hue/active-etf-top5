"""HTTP helpers (stdlib only) with polite pacing and retries."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
KST = timezone(timedelta(hours=9))

_last_call = {}
_blocked = set()  # hosts that answered 429 (rate limit): not asked again in this run


class FetchError(Exception):
    pass


def now_kst():
    return datetime.now(KST)


def _pace(host, gap):
    t = _last_call.get(host, 0)
    wait = gap - (time.time() - t)
    if wait > 0:
        time.sleep(wait)
    _last_call[host] = time.time()


def fetch(url, data=None, headers=None, gap=0.4, retries=2, encoding=None, timeout=25):
    host = urllib.parse.urlparse(url).netloc
    if host in _blocked:
        raise FetchError("%s is rate-limiting us; skipped for this run" % host)
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "ko-KR,ko;q=0.9"}
    if headers:
        h.update(headers)
    body = None
    if data is not None:
        if isinstance(data, (dict, list)) and h.get("Content-Type") == "application/json":
            body = json.dumps(data).encode()
        elif isinstance(data, dict):
            body = urllib.parse.urlencode(data).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8")
        else:
            body = data.encode() if isinstance(data, str) else data
    last = None
    for attempt in range(retries + 1):
        _pace(host, gap)
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            if encoding:
                return raw.decode(encoding, errors="replace")
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return raw.decode("euc-kr", errors="replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 404, 500):
                break  # not transient
            if e.code == 429:
                _blocked.add(host)  # retrying only lengthens the block
                break
            time.sleep(3 * (attempt + 1))
        except Exception as e:  # timeouts, resets
            last = e
            time.sleep(3 * (attempt + 1))
    raise FetchError("%s -> %s" % (url, last))


def fetch_json(url, **kw):
    txt = fetch(url, **kw)
    try:
        return json.loads(txt)
    except ValueError:
        raise FetchError("not JSON from %s: %s" % (url, txt[:120]))
