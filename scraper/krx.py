"""KRX 정보데이터시스템 (data.krx.co.kr) with the user's own account.

The login is read from the macOS Keychain (service "krx-data"); it is never printed or stored
anywhere else. One session per process.
"""
import http.cookiejar
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request

BASE = "https://data.krx.co.kr"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
SERVICE = "krx-data"


class KrxError(Exception):
    pass


def _keychain():
    out = subprocess.run(["security", "find-generic-password", "-s", SERVICE], capture_output=True, text=True)
    m = re.search(r'"acct"<blob>="([^"]*)"', out.stdout)
    pw = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-w"], capture_output=True, text=True)
    if not m or pw.returncode != 0:
        raise KrxError("KRX login not found in Keychain (service %s)" % SERVICE)
    return m.group(1), pw.stdout.rstrip("\n")


class Session:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self._last = 0.0
        self.logged_in = False

    def _req(self, path, data=None, referer=None):
        wait = 1.0 - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        h = {"User-Agent": UA, "Referer": referer or BASE + "/contents/MDC/MDI/mdiLoader/index.cmd"}
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
            h["X-Requested-With"] = "XMLHttpRequest"
        r = self.op.open(urllib.request.Request(BASE + path, data=body, headers=h), timeout=90)
        return r.read().decode("utf-8", "replace")

    def login(self):
        uid, pw = _keychain()
        self._req("/contents/MDC/MDI/mdiLoader/index.cmd")
        self._req("/contents/MDC/COMS/client/view/login.jsp?site=mdc")
        form = {"mbrNm": "", "telNo": "", "di": "", "certType": "", "mbrId": uid, "pw": pw}
        ref = BASE + "/contents/MDC/COMS/client/view/login.jsp?site=mdc"
        res = json.loads(self._req("/contents/MDC/COMS/client/MDCCOMS001D1.cmd", form, ref) or "{}")
        code = res.get("_error_code")
        if code == "CD011":  # already logged in elsewhere: take over that session
            form["skipDup"] = "Y"
            res = json.loads(self._req("/contents/MDC/COMS/client/MDCCOMS001D1.cmd", form, ref) or "{}")
            code = res.get("_error_code")
        if code != "CD001":
            raise KrxError("KRX login failed: %s %s" % (code, res.get("_error_message", "")))
        self.logged_in = True

    def data(self, bld, **params):
        if not self.logged_in:
            self.login()
        p = {"bld": bld, "locale": "ko_KR"}
        p.update(params)
        txt = self._req("/comm/bldAttendant/getJsonData.cmd", p)
        if txt.strip() == "LOGOUT":
            raise KrxError("KRX session not logged in")
        return json.loads(txt)

    def get(self, path):
        if not self.logged_in:
            self.login()
        return self._req(path)
