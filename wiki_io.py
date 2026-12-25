"""Local inputs, offline output checks and restartable, single-writer updates."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit


def regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: wymagany zwykły plik")
    return path


def read(path, *, optional=False):
    if optional and not path.is_symlink() and not path.exists():
        return ""
    data = regular(path).read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        line = data.count(b"\n", 0, exc.start) + 1
        raise ValueError(f"{path}:{line}: niepoprawne UTF-8") from exc


class Document(HTMLParser):
    def __init__(self, name, content):
        super().__init__()
        self.name = name
        self.ids = set()
        self.links = []
        self.feed(content.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                if not value or value in self.ids:
                    raise ValueError(f"{self.name}:{self.getpos()[0]}: błędne id: {value}")
                self.ids.add(value)
            if key in ("href", "src"):
                self.links.append((self.getpos()[0], value or ""))


def check_html(files):
    docs = {name: Document(name, data) for name, data in files.items() if name.endswith(".html")}
    for name, doc in docs.items():
        for line, url in doc.links:
            try:
                parts = urlsplit(url)
            except ValueError as exc:
                raise ValueError(f"{name}:{line}: {url}: {exc}") from exc
            if parts.scheme in ("https", "http", "mailto", "tel"):
                continue
            dest = unquote(parts.path).removeprefix("./") or name
            anchor = unquote(parts.fragment)
            if (not url or parts.scheme or parts.netloc or dest not in files
                    or (anchor and dest in docs and anchor not in docs[dest].ids)):
                raise ValueError(f"{name}:{line}: błędny odsyłacz: {url}")


OUTPUT = re.compile(r"[a-z0-9][a-z0-9_-]*\.(?:html|css|svg|png|jpg|jpeg|webp)")


def publish(files, output):
    if output.is_symlink():
        raise ValueError(f"{output}: katalog wyjściowy jest dowiązaniem")
    output.mkdir(parents=True, exist_ok=True)
    manifest = output / ".slopwiki"
    old = set()
    recovering = False
    for line in read(manifest, optional=True).splitlines():
        name, _, digest = line.partition("\t")
        recovering |= bool(digest)
        if not OUTPUT.fullmatch(name) or name in old:
            raise ValueError(f"{manifest}: nieprawidłowa nazwa pliku")
        path = output / name
        if path.is_symlink() or path.exists():
            regular(path)
            if digest and digest != sha256(path.read_bytes()).hexdigest():
                raise ValueError(f"{path}: odmowa nadpisania pliku")
            old.add(name)
    for name in files:
        path = output / name
        if not OUTPUT.fullmatch(name) or path.is_symlink() or (path.exists() and name not in old):
            raise ValueError(f"{path}: odmowa nadpisania pliku")

    with TemporaryDirectory(dir=output) as temp:
        stage = Path(temp)
        for name, content in files.items():
            (stage / name).write_bytes(content)
        (stage / manifest.name).write_text("".join(f"{n}\n" for n in sorted(files)), encoding="utf-8")
        # Journal ownership before changing the file set. During recovery
        # accept new or retired names only if their bytes match this build.
        if recovering or files.keys() != old:
            records = []
            for name in sorted(files.keys() | old):
                if name in old and name in files:
                    records.append(name)
                else:
                    data = files[name] if name in files else (output / name).read_bytes()
                    records.append(name + "\t" + sha256(data).hexdigest())
            pending = stage / "pending"
            pending.write_text("\n".join(records) + "\n", encoding="utf-8")
            pending.replace(manifest)
        for name in files:
            (stage / name).replace(output / name)
        for name in old - files.keys():
            (output / name).unlink()
        (stage / manifest.name).replace(manifest)
