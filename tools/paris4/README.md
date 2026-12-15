# Paris 4 selective acquisition

Windows 11, PowerShell 7, Python 3.12+ with SQLite. No pip dependencies. From this folder, if Python is missing run `uv python install 3.13`. The launcher uses uv to locate Python. Alternatively append `-Python C:\path\to\python.exe` to each invocation.

## Read-only checks

```powershell
.\Paris4.ps1 plan A
.\Paris4.ps1 plan C
Get-Volume -DriveLetter D
Get-Partition -DriveLetter D | Get-Disk
chkdsk D:
```

Plans use the network and print each URL, destination, byte count and Xet ID. No dataset writes. Check the drive letter, SSD label, hardware identity, reported size and free space. Run plain CHKDSK in an elevated terminal if necessary. Back up important files before proceeding. Stop on errors, disconnects or unresolved prior corruption. Do not run repairs as part of acquisition. Compare capacity with manufacturer records and use vendor read-only diagnostics if available. Read-only checks cannot prove writable capacity. For a limited check, safely disconnect after a small fetch, reconnect and audit it before scaling up. The launcher checks Windows health and label only. Direct Python bypasses that check.

## Save and audit

Run one command at a time. Stop on any error. Start with A, then C for the acquisition milestone.

```powershell
.\Paris4.ps1 fetch A
.\Paris4.ps1 audit A
.\Paris4.ps1 fetch C
.\Paris4.ps1 audit C
```

Replace the letter for other groups. A is meta.json, B is x/y/z TIFF geometry, C is ink labels and supervision TIFFs, D is the surface Zarr and E is the two annotation Zarrs. Predictions under preds are excluded. No independent validation mask was identified at the segment root. D and E can involve very large listings even in plan mode. Budget for exFAT allocation overhead on small files. The free-space guard estimates pending logical bytes plus 1 GiB, not exact allocation. Avoid concurrent jobs.

Data stays under `D:\Vesuvius_Research\ink-dataset\phercparis4\w00_20231016151002`. Group SQLite manifests and append-only run reports (.log) live under `D:\Vesuvius_Research\results\w00_20231016151002`. Inspect the files table for relative name, size, Xet version, local SHA-256 and status. Join names to BASE in paris4.py. The first successful listing freezes the inventory transactionally. Rerun fetch to resume that snapshot. Plan always queries live data. Audit reads the frozen inventory offline and returns nonzero on failure. Keep manifests with data. An interrupted initial listing restarts. Do not mix snapshots or remove unknown files. On mismatches or disk errors stop and investigate the named path, source version and drive before retrying.

Transfers check response ETag against Xet ID, size and disk readback against streamed SHA-256 before Windows rename. Xet IDs are not SHA-256 digests. The three observed A/C versions also have locally measured SHA-256 pins. Other versions rely on HTTPS and local consistency. Verified files are rehashed and preserved. Interrupted streams retry after 1, 2, 4 and 8 seconds with checked ranges. Across restarts unpinned incomplete objects restart from zero. A verified inventory establishes coverage of listed objects only. A sparse, changing or already incomplete upstream store can still pass. Check each array's dimensions, chunks, fill semantics and expected keys before scientific use. Never infer blank material from missing chunks.

## Evidence and testing

The [official tutorial](https://github.com/ScrollPrize/villa/blob/main/scrollprize.org/docs/07_tutorial5.md) gives the segment. [Hub sync](https://github.com/huggingface/huggingface_hub/blob/main/src/huggingface_hub/_buckets.py) uses bucket_info().total_files for progress and recursively enumerates a prefix before transfer. The counter cannot establish a bucket-wide scan. This tool uses the [Hub tree and resolve routes](https://github.com/huggingface/huggingface_hub/blob/main/src/huggingface_hub/hf_api.py) with nonrecursive segment listing for A–C and recursion confined to named stores for D/E.

Run `uv run --no-project --python 3.13 python -m unittest -v` here. Synthetic Windows tests cover short reads, audit, preservation, missing entries, scope, version and space. On 2026-12-15 live A–C listings, first D and ink-label Zarr pages, a TIFF range and complete in-memory A/C reads succeeded (554 + 11,221,538 + 11,152,900 bytes). No D: persistence, full Zarr transfer or inference was tested.

## Reader V3 gate

Review [code](https://github.com/DomRusso2/reader-v3), [weights](https://huggingface.co/domenicor046/reader-v3), upstream data rights and training overlap before reuse. Pin revisions, checkpoint hash and compatible dependencies on D:. Verify OME-Zarr axes, level, physical spacing, normal direction, depth window and transforms against the 9 µm model input and geometry landmarks. The tifxyz scale alone is insufficient. Locate the published purple passage independently before defining a control. Preserve raw predictions and compare two models on identical supervised pixels with precision, recall, false-positive rate and F1. Treat model-assisted labels as calibration only. Reserve independent regions for generalization. Keep ARGUS storage auditing separate. No reading or discovery follows from these tests.
