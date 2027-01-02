# Where this data comes from
Exported with `tools/extract_image.py` from the public **NIST CFReDS Data Leakage Case**, a staged office data theft made
for training. The people in it are invented.

Source: https://cfreds-archive.nist.gov/data_leakage_case/data-leakage-case.html

| Image | Downloaded files | Used for |
|---|---|---|
| PC | `cfreds_2015_data_leakage_pc.E01` to `.E04` | `file_listing.csv`, `web_history.csv`, `web_downloads.csv` |
| USB stick RM#2 | `cfreds_2015_data_leakage_rm#2.7z` | `usb_files.csv` |

All five downloads matched the SHA-1 values NIST publishes. Only user folders, the Recycle Bin, Prefetch and Chrome history
were exported from the PC. Internet Explorer history, email, the registry and the CD-R were not.
Times are UTC for the PC and Chrome. The USB times are the local times the device stored.
