# OverlapAtlas

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/yotam1001)

Find similar folder trees by **file content**, even when file names and subfolders differ. OverlapAtlas reads local files, ranks overlapping directories, and writes a standalone HTML report showing shared and unique files. It never moves or deletes source files.

**[Product page](https://yotam1001.github.io/overlapatlas/)** · [Example screenshot and workflow](https://yotam1001.github.io/overlapatlas/#report)

## Why this exists

People have repeatedly asked for a folder-level view of partial backups: [a request for near-duplicate folders and set differences](https://www.reddit.com/r/DataHoarder/comments/124o93z/does_czkawka_or_any_other_linux_tool_have_a/), [a request to identify duplicate folders before remediation](https://www.reddit.com/r/sysadmin/comments/1ebbvyc/tool_to_identify_duplicate_folders_and_remediate/), and [a request to compare similar folders across an 8 TB drive](https://www.reddit.com/r/DataHoarder/comments/1owekna/find_similar_folders_for_duplicates/). These are separate requests from 2023, 2024, and 2025, not one isolated post.

This is a specific, open-source approach to that workflow. It is **not** a claim that no software exists: [Nektony's Duplicate File Finder](https://nektony.com/duplicate-finder-free) has a similar-folders feature on Mac, and tools such as FreeFileSync compare chosen folders. OverlapAtlas is cross-platform, reports likely pairs across a scan automatically, and stays read-only.

## Requirements

- Python 3.10 or newer. No third-party packages, account, network connection, or API key.
- Read access to the directories being scanned.
- Enough time to read and SHA-256 hash each file. Multi-terabyte scans may take hours, especially on external drives.

## Use

Download or clone this repository, then run from a terminal:

```sh
python overlapatlas.py "/path/to/photos" "/path/to/backup" --output report.html
```

One scan root also works; OverlapAtlas compares its sibling subfolders:

```sh
python overlapatlas.py "/path/to/archive" --output report.html
```

On Windows, use Windows directory paths and `py -3` if `python` is not on your PATH:

```powershell
py -3 overlapatlas.py "D:\Photos" "E:\Backup" --output report.html
```

Open `report.html` in a browser. Expand a pair to inspect shared content and files unique to each side. The report is self-contained and works offline. **It includes full scanned directory paths; review it before sharing.**

Useful controls:

```sh
python overlapatlas.py /data --output report.html --min-shared 3 --min-score 0.35 --limit 200 --exclude cache
```

`--min-shared` is the minimum number of distinct matching file contents. `--min-score` is the minimum Jaccard similarity, from 0 to 1. `--limit` caps the ranked report. `--exclude` skips a directory name anywhere in the tree and can be repeated. `.git`, `node_modules`, `__pycache__`, and `.venv` are excluded by default.

## How matching works

OverlapAtlas hashes each readable regular file with SHA-256 and associates that hash with the file's folder and all ancestors up to the scan root. For each pair of folders that shares content, it computes:

```text
similarity = distinct shared hashes / distinct hashes in either folder
```

It does not compare a folder with its own ancestor or descendant. Matching is byte-exact; resized photos, transcoded video, and edited documents are considered different. Duplicate copies of identical bytes inside one folder count once for the similarity score, though their paths can appear in the unique lists. The report shows up to the configured number of highest-ranked pairs. Folder and file names do not influence the score.

Symbolic links are skipped to avoid loops or scanning outside a chosen root. Unreadable or changing files are skipped and listed as warnings in the report; the program returns exit code 2 in that case. The command rejects a report output path inside a scan root so its output cannot affect future scans. It reads source files only and writes just the requested report.

## Limits

- A similar pair is a review hint, **not** a safe-to-merge verdict. Two application folders can share files and still need to remain separate.
- ZIP and TAR archive contents are not inspected.
- Every file is fully hashed during each run; there is no persistent cache yet.
- Candidate comparison can use substantial memory if many folders share the same common files.
- The report is a snapshot. Files may change after scanning.

## Development

```sh
python -m unittest discover -s tests -v
python -m py_compile overlapatlas.py
```

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Security reports: [SECURITY.md](SECURITY.md).
