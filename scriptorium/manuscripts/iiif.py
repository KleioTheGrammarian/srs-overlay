"""IIIF, the way libraries put manuscripts online. A manifest (JSON; Presentation API
version 2 or 3) lists a manuscript's pages, and each page's picture comes from the
library's image server (Image API 1, 2 or 3), which cuts out and sizes what it's asked
for: https://iiif.io/api/presentation/3.0/ and https://iiif.io/api/image/3.0/.

Here: reading manifests, the address of a page's picture, and fetching with a cache.
No tkinter, so maintenance/find_manuscripts.py uses it too."""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


# ---------------------------------------------------------------- manifests

def text_of(v) -> str:
    """A label or value as text: a string, a list of them, a version 3 language map
    ({"en": ["…"]}) or a version 2 {"@value": "…"}; English first when there's a choice."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "; ".join(t for t in (text_of(x) for x in v) if t)
    if isinstance(v, dict):
        if "@value" in v:
            return text_of(v["@value"])
        for lang in ("en", "none", *v.keys()):
            if lang in v:
                return text_of(v[lang])
    return str(v)


def plain(html: str) -> str:
    """Text without its HTML tags and with its spaces tidied."""
    text = re.sub(r"<[^>]+>", " ", html or "")
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&nbsp;", " ")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", text).strip()


def _id(obj) -> str:
    if isinstance(obj, str):
        return obj
    return (obj.get("id") or obj.get("@id") or "") if isinstance(obj, dict) else ""


def _type(obj) -> str:
    return str(obj.get("type") or obj.get("@type") or "") if isinstance(obj, dict) else ""


def _flatten(items):
    for c in items or []:
        if isinstance(c, list):
            yield from _flatten(c)
        elif isinstance(c, dict):
            yield c


def _number(v) -> int | None:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


class Page:
    """One page (canvas): its label, and where its picture comes from: an image server
    (`service`, its Image API version), or failing that a plain picture (`image`).
    width and height are the picture's, in pixels, when the manifest gives them."""

    __slots__ = ("id", "label", "service", "version", "image", "width", "height")

    def __init__(self, id_: str, label: str):
        self.id, self.label = id_, label
        self.service, self.version, self.image = "", 2, ""
        self.width: int | None = None
        self.height: int | None = None

    def __repr__(self):
        return f"Page({self.label!r}, {self.width}x{self.height}, {self.service or self.image})"


def service_base(url: str) -> str:
    """An image service's address without the /info.json or slash at its end, so pictures can be asked for
    under it."""
    url = url.strip()
    if url.endswith("/info.json"):
        url = url[:-len("/info.json")]
    return url.rstrip("/")


def _service(res: dict, default_version: int) -> tuple[str, int]:
    """The image server a picture comes from, and its Image API version."""
    services = res.get("service")
    services = [s for s in (services if isinstance(services, list) else [services]) if isinstance(s, dict)]
    for s in services:
        sid = _id(s)
        if not sid:
            continue
        kind = " ".join((_type(s), str(s.get("@context") or ""), str(s.get("profile") or "")))
        for version in (3, 2, 1):
            if (f"ImageService{version}" in kind or f"/image/{version}/" in kind
                    or f"image-api/{version}." in kind):           # (version 1: Stanford's address)
                return service_base(sid), version
    for s in services:                          # one that doesn't say: assume the manifest's
        if _id(s) and "auth" not in _type(s).lower() and "auth" not in str(s.get("profile") or ""):
            return service_base(_id(s)), default_version
    return "", default_version


def _picture(canvas: dict, version: int) -> dict | None:
    """The picture painted on a canvas."""
    if version == 3:
        for page in _flatten(canvas.get("items")):
            for anno in _flatten(page.get("items")):
                body = anno.get("body")
                body = body[0] if isinstance(body, list) and body else body
                if isinstance(body, dict) and _type(body) == "Choice":
                    body = next(_flatten(body.get("items")), None)
                if isinstance(body, dict):
                    return body
        return None
    for anno in _flatten(canvas.get("images")):
        res = anno.get("resource")
        if isinstance(res, dict) and _type(res) == "oa:Choice":
            res = res.get("default") or next(_flatten(res.get("item")), None)
        if isinstance(res, dict):
            return res
    return None


class Manifest:
    """What the app needs from a IIIF Presentation manifest (version 2 or 3)."""

    def __init__(self, data: dict, url: str = ""):
        if not isinstance(data, dict):
            raise ValueError("not a IIIF manifest")
        self.url = url
        ctx = data.get("@context")
        self.version = 3 if any("presentation/3" in str(c) for c in (ctx if isinstance(ctx, list) else [ctx])) else 2
        self.label = text_of(data.get("label"))
        if self.version == 3:
            canvases = data.get("items") or []
            self.rights = str(data.get("rights") or "")
            self.credit = plain(text_of((data.get("requiredStatement") or {}).get("value")))
            home = data.get("homepage")
            self.homepage = _id(home[0] if isinstance(home, list) and home else home)
        else:
            canvases = ((data.get("sequences") or [{}])[0] or {}).get("canvases") or []
            lic = data.get("license") or ""
            self.rights = "; ".join(map(str, lic)) if isinstance(lic, list) else text_of(lic)
            self.credit = plain(text_of(data.get("attribution")))
            rel = data.get("related")
            self.homepage = _id(rel[0] if isinstance(rel, list) and rel else rel)
        self.metadata = [(text_of(m.get("label")), plain(text_of(m.get("value"))))
                         for m in data.get("metadata") or [] if isinstance(m, dict)]
        self.pages: list[Page] = []
        for i, c in enumerate(_flatten(canvases)):
            p = Page(_id(c).split("#")[0], text_of(c.get("label")) or f"#{i + 1}")
            pic = _picture(c, self.version)
            if pic:
                p.service, p.version = _service(pic, 3 if self.version == 3 else 2)
                p.image = _id(pic)
                p.width, p.height = _number(pic.get("width")), _number(pic.get("height"))
                if not (p.width and p.height) and not p.service:    # a plain picture: the canvas size
                    p.width, p.height = _number(c.get("width")), _number(c.get("height"))
            self.pages.append(p)
        self._at = {p.id: i for i, p in enumerate(self.pages)}
        self.ranges = [r for r in data.get("structures") or [] if isinstance(r, dict)]

    @classmethod
    def from_bytes(cls, data: bytes, url: str = "") -> "Manifest":
        """Read a manifest as it was downloaded. Raises ValueError, with a message to show, if it isn't JSON."""
        try:
            return cls(json.loads(data.decode("utf-8-sig")), url)
        except (UnicodeDecodeError, ValueError) as e:
            raise ValueError(f"the manifest can't be read ({e})") from None

    def find(self, name: str) -> tuple[int | None, str]:
        """The page (0-based) a list entry names: its label exactly, or "#n" for the nth
        page. Also why not, when it can't be found or more than one page has that label."""
        if re.fullmatch(r"#\d+", name or ""):
            i = int(name[1:]) - 1
            return (i, "") if 0 <= i < len(self.pages) else (None, f"there is no page {name}")
        hits = [i for i, p in enumerate(self.pages) if p.label == name]
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            return None, f'{len(hits)} pages are labelled "{name}": use "#n" (the nth page) instead'
        return None, f'no page is labelled "{name}"'

    def index_of(self, canvas_id: str) -> int | None:
        """Which page a canvas id is, counted from 0, or None if the manifest has no such page."""
        return self._at.get(canvas_id)

    def arrange(self, order) -> bool:
        """Only these pages, in this order, under these names: [[canvas id, name], …] (for a
        manifest that holds every photograph, in no useful order). Left as it was, and False,
        when many of them aren't in it (it changed since the order was made)."""
        chosen = [(self.pages[self._at[c]], str(n)) for c, n in
                  (x for x in order or [] if isinstance(x, list) and len(x) == 2) if c in self._at]
        if not chosen or len(chosen) < 0.9 * len(order):
            return False
        for page, name in chosen:
            page.label = name or page.label
        self.pages = [page for page, _ in chosen]
        self._at = {p.id: i for i, p in enumerate(self.pages)}
        return True

    def _first_page(self, r: dict) -> int | None:
        for key in ("canvases", "items", "members"):
            for m in r.get(key) or []:
                t = _type(m)
                if isinstance(m, str) or "Canvas" in t:
                    if _id(m).split("#")[0] in self._at:
                        return self._at[_id(m).split("#")[0]]
                elif t == "SpecificResource" and _id(m.get("source")).split("#")[0] in self._at:
                    return self._at[_id(m.get("source")).split("#")[0]]
                elif "Range" in t:
                    i = self._first_page(m)
                    if i is not None:
                        return i
        return None

    def contents(self) -> list[tuple[int, str, int | None]]:
        """The table of contents, if the library gave one: (depth, heading, first page)."""
        out: list[tuple[int, str, int | None]] = []

        def walk(r: dict, depth: int):
            label = text_of(r.get("label"))
            if label:
                out.append((depth, label, self._first_page(r)))
            for m in r.get("items") or []:
                if "Range" in _type(m):
                    walk(m, depth + 1)

        for r in self.ranges:
            walk(r, 0)
        return out


def image_url(page: Page, region: tuple[int, int, int, int] | None = None, width: int | None = None,
              fmt: str = "jpg") -> str:
    """The address of (part of) a page's picture from its image server: region (x, y, w, h)
    in the picture's pixels, or all of it; width in pixels, or as large as it comes."""
    reg = "full" if region is None else ",".join(str(int(v)) for v in region)
    size = ("max" if page.version == 3 else "full") if width is None else f"{int(width)},"
    quality = "native" if page.version == 1 else "default"
    return f"{page.service}/{reg}/{size}/0/{quality}.{fmt}"


def info_size(data: bytes) -> tuple[int, int]:
    """A picture's size in pixels, from its image server's info.json."""
    try:
        info = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as e:
        raise ValueError(f"the image server's description can't be read ({e})") from None
    w, h = (_number(info.get("width")), _number(info.get("height"))) if isinstance(info, dict) else (None, None)
    if not (w and h):
        raise ValueError("the image server doesn't say how large the picture is")
    return w, h


def fit_width(width: int, height: int, room_w: int, room_h: int) -> int:
    """How wide to ask for a whole picture so it fits the room (never wider than it is)."""
    f = min(room_w / width, room_h / height)
    return max(1, min(width, round(width * f)))


def page_picture(fetch: Fetcher, page: Page, room: tuple[int, int], fmt: str = "jpg") -> bytes:
    """A whole page's picture as a file's bytes, no larger than this room, from its image server; or the plain picture there
    is of it, if that's all."""
    if page.service:
        try:
            size = info_size(fetch.get(page.service + "/info.json"))
            return fetch.get(image_url(page, None, fit_width(*size, *room), fmt))
        except FetchError:
            if not page.image:
                raise
    if not page.image:
        raise FetchError("the library's list has no picture of this page")
    return fetch.get(page.image)


LICENCES = {"by": "CC BY", "by-sa": "CC BY-SA", "by-nc": "CC BY-NC", "by-nc-sa": "CC BY-NC-SA",
            "by-nd": "CC BY-ND", "by-nc-nd": "CC BY-NC-ND"}
RIGHTS_STATEMENTS = {"InC": "In copyright", "InC-EDU": "In copyright, educational use permitted",
                     "InC-NC": "In copyright, non-commercial use permitted", "NoC-NC": "No copyright, "
                     "non-commercial use only", "NoC-OKLR": "No copyright, other legal restrictions",
                     "NoC-US": "No copyright in the United States", "CNE": "Copyright not evaluated",
                     "UND": "Copyright undetermined", "NKC": "No known copyright"}


def licence_name(url: str) -> str:
    """A short name for a licence or rights statement address; the address itself if unknown."""
    m = re.search(r"creativecommons\.org/licenses/([a-z-]+)/(\d(?:\.\d)?)", url or "")
    if m and m.group(1) in LICENCES:
        return f"{LICENCES[m.group(1)]} {m.group(2)}"
    if re.search(r"creativecommons\.org/publicdomain/mark", url or ""):
        return "Public domain"
    if re.search(r"creativecommons\.org/publicdomain/zero", url or ""):
        return "CC0 (public domain)"
    m = re.search(r"rightsstatements\.org/(?:vocab|page)/([A-Za-z-]+)/", url or "")
    if m and m.group(1) in RIGHTS_STATEMENTS:
        return RIGHTS_STATEMENTS[m.group(1)]
    return url or ""


# ---------------------------------------------------------------- fetching

class FetchError(Exception):
    """A download that didn't work, said the way a reader would want it said."""

    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code                    # the server's HTTP status, when it answered


class Fetcher:
    """Downloads, keeping what it fetched in a folder (up to `limit` bytes; the longest
    unused go first) so pages already seen come back without the network."""

    def __init__(self, folder: str | None, limit: int, user_agent: str, timeout: float = 30,
                 largest: int = 60 * 1024 * 1024):
        self.folder, self.limit, self.user_agent = folder, limit, user_agent
        self.timeout, self.largest = timeout, largest
        self._lock = threading.Lock()
        self._total: int | None = None

    def _path(self, url: str) -> str | None:
        if not self.folder:
            return None
        return os.path.join(self.folder, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".bin")

    def cached(self, url: str, max_age: float | None = None) -> bytes | None:
        """What was kept from this address before, or None. With max_age, something older than that many
        seconds counts as not there; without it, being used keeps a file from being thrown out soon."""
        path = self._path(url)
        if not path:
            return None
        try:
            if max_age is not None and time.time() - os.path.getmtime(path) > max_age:
                return None
            with open(path, "rb") as f:
                data = f.read()
            if max_age is None:
                os.utime(path)                  # used just now: kept longer
            return data
        except OSError:
            return None

    def get(self, url: str, max_age: float | None = None) -> bytes:
        """The file at url, from the folder if it's there (and no older than max_age
        seconds, when given), else downloaded. A file older than max_age is used when
        the download fails (offline)."""
        data = self.cached(url, max_age)
        if data is not None:
            return data
        try:
            data = self.download(url)
        except FetchError:
            stale = self.cached(url) if max_age is not None else None
            if stale is not None:
                return stale
            raise
        self.keep(url, data)
        return data

    def download(self, url: str) -> bytes:
        """Fetch an address from the network, whether or not it's kept already, and don't keep it. Anything
        that goes wrong is a FetchError whose message can be shown to the user."""
        host = urllib.parse.urlsplit(url).hostname or url
        if not url.startswith(("https://", "http://")):
            raise FetchError(f"{url} isn't a web address")
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = r.read(self.largest + 1)
        except urllib.error.HTTPError as e:
            raise FetchError(f"{host} answered {e.code} {e.reason}".rstrip(), e.code) from None
        except urllib.error.URLError as e:
            reason = e.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise FetchError(f"{host} didn't answer in time") from None
            if isinstance(reason, socket.gaierror):
                raise FetchError(f"Can't reach {host}: is the computer online?") from None
            if isinstance(reason, ConnectionError):
                raise FetchError(f"Can't reach {host}: it didn't take the connection") from None
            raise FetchError(f"Can't reach {host} ({reason})") from None
        except (socket.timeout, TimeoutError):
            raise FetchError(f"{host} didn't answer in time") from None
        except OSError as e:
            raise FetchError(f"Can't reach {host} ({e})") from None
        if len(data) > self.largest:
            raise FetchError(f"The file from {host} is too large (over {self.largest // 2 ** 20} MB)")
        return data

    def keep(self, url: str, data: bytes) -> None:
        """Save what came from an address for next time. When the folder goes over its limit, the files unused
        longest go, until it's at four fifths of it. A disk that can't be written to is no error."""
        path = self._path(url)
        if not path:
            return
        with self._lock:
            try:
                os.makedirs(self.folder, exist_ok=True)
                old = os.path.getsize(path) if os.path.exists(path) else 0
                tmp = path + ".part"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, path)
            except OSError:
                return
            if self._total is not None:
                self._total += len(data) - old
            if self._size_locked() > self.limit:
                self._prune_locked(int(self.limit * 0.8))

    def _files(self) -> list[os.DirEntry]:
        try:
            return [e for e in os.scandir(self.folder) if e.is_file() and e.name.endswith(".bin")]
        except OSError:
            return []

    def _size_locked(self) -> int:
        if self._total is None:
            self._total = sum(e.stat().st_size for e in self._files()) if self.folder else 0
        return self._total

    def _prune_locked(self, target: int) -> None:
        files = sorted(self._files(), key=lambda e: e.stat().st_mtime)
        total = sum(e.stat().st_size for e in files)
        for e in files:
            if total <= target:
                break
            try:
                size = e.stat().st_size
                os.remove(e.path)
                total -= size
            except OSError:
                pass
        self._total = total

    def size(self) -> int:
        """Bytes kept in the folder."""
        with self._lock:
            self._total = None
            return self._size_locked()

    def clear(self) -> None:
        """Throw away everything kept."""
        with self._lock:
            for e in self._files():
                try:
                    os.remove(e.path)
                except OSError:
                    pass
            self._total = None
