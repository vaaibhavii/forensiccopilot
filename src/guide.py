"""Plain-language help for the investigator: what a record is, what it cannot prove, and what to check next.
Fixed rules written by hand, not AI, so the same evidence always gives the same advice."""
import json, re, sqlite3

KINDS = {
    "message": ("Chat message", "Shows what one account sent to another, and when.",
                "It does not prove who was holding the phone, or that what was said is true."),
    "web": ("Web history entry", "Shows that a browser profile on this computer recorded this page.",
            "It does not prove who was at the keyboard, or why the page was opened."),
    "file": ("File record", "Shows a file's name, size, dates and whether it was deleted.",
             "It does not show what is inside the file, who made it, or that it was opened. Dates can be changed."),
    "other": ("Imported record", "One row from an exported evidence file.", "Check how the export was made before relying on it."),
}
# (what was seen, pattern, next steps)
RULES = [
    ("Files that may be disguised", r"possibly disguised",
     ["Open a copy of each file with the program that fits its real type, not its name.", "Compare file hashes with the organisation's confidential documents.",
      "Look for renaming records in the $UsnJrnl change journal."]),
    ("A USB or pen drive is mentioned", r"pen ?drive|\busb\b|thumb ?drive|removable|flash ?drive",
     ["Check the computer's USB history (registry key USBSTOR and setupapi.dev.log) for device serial numbers and dates.",
      "Look for shortcut (LNK) files and jump lists that point to a removable drive.", "If the drive is found, image it behind a write blocker and compare file hashes."]),
    ("Deleting or wiping", r"\bdelet|\beras|clean(er|up)|\bwip(e|ing)|\bclear (the |your )?(chat|history|log)|\bccleaner|recycle|anti.?forensic",
     ["Check the Recycle Bin, the $MFT and the $UsnJrnl change journal for deletion times.", "Try to recover deleted files from unallocated space.",
      "Check Prefetch, Amcache and UserAssist to see whether an erasing program was actually run."]),
    ("Email use", r"\bmail\b|gmail|outlook|e-?mail|\.(pst|ost)\b",
     ["Collect mailbox files (PST or OST) and browser cache.", "Ask for the provider's account records through the proper legal process."]),
    ("Cloud storage", r"drive\.google|google drive|dropbox|onedrive|icloud|\bcloud\b",
     ["Check the sync app's own logs and databases for uploaded file names and times.", "Ask the provider for the account's activity log through the proper legal process."]),
    ("Money", r"\bpaid\b|\bpay(ment|ing)?\b|\blakh\b|\bcrore\b|\btransfer your\b|\brupees?\b|\bbitcoin\b",
     ["Compare dates with bank or UPI records, requested through the proper legal process.", "Identify the other person from contacts and call records."]),
    ("Chat cleared, or asked to be cleared", r"clear the chat|delete (the )?(chat|messages)",
     ["Look for chat backups and database WAL files, which can still hold removed messages.", "Ask whether the other person's device can be collected."]),
]
RX = [(name, re.compile(p, re.I), steps) for name, p, steps in RULES]

def kind(record):
    """Which sort of record this is, judged from its columns."""
    names = {k.lower() for k in record}
    if {"sender", "message"} <= names: return "message"
    if "url" in names: return "web"
    if "path" in names or "file_name" in names: return "file"
    return "other"

def explain(record):
    """{title, shows, limits, steps} for one record."""
    title, shows, limits = KINDS[kind(record)]
    text = " ".join(record.values()); steps = [s for _, rx, todo in RX if rx.search(text) for s in todo]
    return {"title": title, "shows": shows, "limits": limits, "steps": steps or ["Compare its time with other records just before and after it on the timeline."]}

def next_steps(db, case_id):
    """[{seen, steps, evidence, count}] for the whole case, with the Evidence IDs that led to each suggestion."""
    con = sqlite3.connect(db)
    rows = con.execute("SELECT evidence_id,content FROM evidence WHERE case_id=? ORDER BY evidence_id", (case_id,)).fetchall(); con.close()
    records = [(eid, json.loads(c)) for eid, c in rows]; out = []
    for name, rx, steps in RX:
        ids = [eid for eid, r in records if rx.search(" ".join(r.values()))]
        # A file that is merely marked "Deleted" is common. Searches, messages and named tools say more, so they come first.
        routine = {eid for eid, r in records if not rx.search(" ".join(v for k, v in r.items() if k != "status" and not v.startswith("/$Recycle.Bin")))}
        ids.sort(key=lambda eid: eid in routine)
        if ids: out.append({"seen": name, "steps": steps, "evidence": ids[:5], "count": len(ids)})
    return out
