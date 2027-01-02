"""Export evidence from a forensic disk image to CSV files that ForensicCopilot can import. Read-only.
Does a small part of what Autopsy does: file records (deleted ones too) and Chrome history. Times from Windows (NTFS)
drives and Chrome are UTC. FAT drives, such as most USB sticks, store local time without saying which zone, so those times are
shown exactly as the device wrote them.

Needs two extra packages:  pip install pytsk3 libewf-python
Run:  python tools/extract_image.py OUTPUT_FOLDER pc=image.E01 usb=image.dd"""
import csv, glob, os, re, sqlite3, sys, tempfile, time
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote_plus
import pyewf, pytsk3

os.environ["TZ"] = "UTC"; time.tzset()      # otherwise FAT times would shift by the time zone of this computer

SKIP = re.compile(r"/(AppData|Application Data|Local Settings|Cookies|ntuser[^/]*)(/|$)", re.I)
WANT = re.compile(r"^/(Users/(?!Default|All Users|Public)|\$Recycle\.Bin/|Windows/Prefetch/)", re.I)

# First bytes of a file -> (what it really is, endings that fit)
OFFICE = "doc xls ppt dot xlt pot msi msg db pps"; ZIP = "zip docx xlsx pptx dotx xps odt ods odp jar apk epub oxps gallerycab"
MAGIC = [(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "old Microsoft Office file (Word, Excel or PowerPoint)", OFFICE), (b"PK\x03\x04", "ZIP or new Microsoft Office file", ZIP),
         (b"\xff\xd8\xff", "JPEG picture", "jpg jpeg jpe"), (b"\x89PNG", "PNG picture", "png"), (b"GIF8", "GIF picture", "gif"), (b"%PDF", "PDF document", "pdf"),
         (b"BM", "BMP picture", "bmp"), (b"II*\x00", "TIFF picture", "tif tiff"), (b"7z\xbc\xaf", "7-Zip archive", "7z"), (b"MZ", "Windows program", "exe dll sys scr ocx cpl")]

def real_type(entry, name):
    """(type judged from the file's first bytes, warning if its name says something else). Blank if unknown."""
    try: head = entry.read_random(0, 8) if isinstance(entry, pytsk3.File) else entry.file.read_random(0, 8)
    except (OSError, AttributeError): return "", ""
    ending = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    for magic, what, fits in MAGIC:
        if head.startswith(magic): return what, "" if ending in fits.split() or not ending else "Name does not match content, possibly disguised"
    return "", ""

class EwfImage(pytsk3.Img_Info):
    """Lets The Sleuth Kit read an EnCase (.E01) image."""
    def __init__(self, handle): self.h = handle; super().__init__(url="", type=pytsk3.TSK_IMG_TYPE_EXTERNAL)
    def read(self, offset, size): self.h.seek(offset); return self.h.read(size)
    def get_size(self): return self.h.get_media_size()

def open_image(path):
    if not path.lower().endswith(".e01"): return pytsk3.Img_Info(path)
    h = pyewf.handle(); h.open(sorted(glob.glob(glob.escape(path[:-2]) + "[0-9][0-9]"))); return EwfImage(h)

def file_systems(img):
    """Every readable file system in the image."""
    try: starts = [p.start * 512 for p in pytsk3.Volume_Info(img) if p.len > 2048]
    except OSError: starts = [0]
    for s in starts:
        try: yield pytsk3.FS_Info(img, offset=s)
        except OSError: pass

def stamp(t): return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if t else ""

class Found:
    """A deleted file or folder opened by its number."""
    def __init__(self, f): self.info = f.info; self.file = f
    def as_directory(self): return self.file.as_directory()

def walk(fs, folder, path="", seen=None):
    """Yield (path, entry) for every file. Each folder is visited once, so loops cannot trap it."""
    seen = set() if seen is None else seen
    for e in folder:
        name = e.info.name.name.decode("utf-8", "replace")
        if name in (".", ".."): continue
        full = f"{path}/{name}"
        if not e.info.meta and path.startswith("/$OrphanFiles"):      # deleted, no parent folder left: look it up by number
            try: e = Found(fs.open_meta(inode=e.info.name.meta_addr))
            except OSError: pass
        meta = e.info.meta
        if meta and meta.type in (pytsk3.TSK_FS_META_TYPE_DIR, pytsk3.TSK_FS_META_TYPE_VIRT_DIR):
            if meta.addr not in seen:
                seen.add(meta.addr)
                try: yield from walk(fs, e.as_directory(), full, seen)
                except OSError: pass
        else: yield full, e

def searched(url):
    """The words typed into a search engine, taken from the web address. Empty if it is not a search."""
    found = re.findall(r"[?&#]q=([^&#]+)", url) if re.search(r"//[^/]*(google|bing|yahoo|duckduckgo)\.[^/]*/(search|webhp|#|news|images)", url) else []
    return unquote_plus(found[-1]) if found else ""

def chrome_rows(entry):
    """(visits, downloads) from a Chrome History file, read from a temporary copy."""
    size = entry.info.meta.size; data = b"".join(entry.read_random(o, min(1 << 20, size - o)) for o in range(0, size, 1 << 20))
    at = lambda t: (datetime(1601, 1, 1) + timedelta(microseconds=t)).strftime("%Y-%m-%d %H:%M:%S") if t else ""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "h.db")
        with open(p, "wb") as f: f.write(data)
        con = sqlite3.connect(p)
        try:
            visits = [(at(t), searched(u), n, u) for t, u, n in con.execute("SELECT v.visit_time,u.url,u.title FROM visits v JOIN urls u ON u.id=v.url ORDER BY v.visit_time,v.id")]
            got = [(at(t), u or "", p2) for t, p2, u in con.execute("SELECT d.start_time,d.target_path,(SELECT url FROM downloads_url_chains c WHERE c.id=d.id ORDER BY chain_index DESC LIMIT 1) FROM downloads d ORDER BY d.start_time")]
        finally: con.close()
    return visits, got

def save(folder, name, header, rows):
    with open(os.path.join(folder, name), "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(header); w.writerows(rows)
    print(f"{name}: {len(rows)} records")

def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); visits, downloads = [], []
    for arg in sys.argv[2:]:
        label, path = arg.split("=", 1); files = []
        for fs in file_systems(open_image(path)):
            is_windows = fs.info.ftype == pytsk3.TSK_FS_TYPE_NTFS
            for full, e in walk(fs, fs.open_dir("/")):
                meta = e.info.meta
                if full.endswith("/Chrome/User Data/Default/History") and meta and meta.size:
                    v, d = chrome_rows(e); visits += v; downloads += d
                if full.startswith("/$") and not full.startswith("/$Recycle.Bin") and not full.startswith("/$OrphanFiles"): continue
                if is_windows and (not WANT.match(full) or SKIP.search(full)): continue
                deleted = isinstance(e, Found) or bool(int(e.info.name.flags) & int(pytsk3.TSK_FS_NAME_FLAG_UNALLOC))
                kind = real_type(e, full) if meta and meta.size else ("", "")
                files.append((full, meta.size if meta else "", stamp(meta.crtime) if meta else "", stamp(meta.mtime) if meta else "", "Deleted" if deleted else "Allocated", *kind))
        save(out, "file_listing.csv" if label == "pc" else f"{label}_files.csv", ["path", "size_bytes", "created", "modified", "status", "real_type", "warning"], sorted(set(files), key=lambda r: [str(c) for c in r]))
    if visits: save(out, "web_history.csv", ["timestamp", "search_terms", "title", "url"], visits)
    if downloads: save(out, "web_downloads.csv", ["timestamp", "url", "path"], downloads)

if __name__ == "__main__": main()
