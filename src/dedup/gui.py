"""Read-only Tkinter desktop GUI for reviewing duplicate file groups.

Strictly read-only: this interface never deletes, moves, or modifies scanned
files. Users can inspect duplicate groups, view non-destructive keep/review
recommendations, and export reports to Text, JSON, CSV, or HTML.
"""

from __future__ import annotations

import argparse
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from .cli import run_scan
from .models import DuplicateGroup, ScanConfig, ScanReport
from .recommend import VALID_STRATEGIES
from .reports import (
    export_csv,
    export_html,
    export_json,
    format_bytes,
    render_text_report,
)


def parse_comma_list(raw: str) -> tuple[str, ...]:
    """Parse a comma-separated input string into trimmed non-empty items."""
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def build_scan_config_from_inputs(
    directory: str,
    *,
    exclude_raw: str = "",
    ignore_raw: str = "",
    min_size_raw: str = "1",
    symlink_policy: str = "skip",
    verify_bytes: bool = True,
    recommend_strategy: str = "none",
) -> ScanConfig:
    """Validate GUI form inputs and construct an immutable ScanConfig."""
    cleaned_dir = directory.strip()
    if not cleaned_dir:
        raise ValueError("Please choose a directory to scan.")

    try:
        min_size = int(min_size_raw.strip() or "0")
    except ValueError as exc:
        raise ValueError("Min size must be a whole number of bytes.") from exc
    if min_size < 0:
        raise ValueError("Min size must be 0 or greater.")

    if symlink_policy not in ("skip", "follow"):
        raise ValueError(f"Invalid symlink policy: {symlink_policy!r}")
    if recommend_strategy not in VALID_STRATEGIES:
        raise ValueError(f"Invalid recommendation strategy: {recommend_strategy!r}")

    return ScanConfig(
        root=Path(cleaned_dir),
        exclude_dirs=parse_comma_list(exclude_raw),
        ignore_patterns=parse_comma_list(ignore_raw),
        min_size=min_size,
        follow_symlinks=symlink_policy == "follow",
        verify_bytes=verify_bytes,
        recommend_strategy=recommend_strategy,
    )


def format_summary_line(report: ScanReport) -> str:
    """Format a concise one-line status summary for the GUI header."""
    return (
        f"Scanned {report.stats.files_scanned:,} files "
        f"({report.stats.files_skipped:,} skipped) in "
        f"{report.stats.duration_seconds:.3f}s | "
        f"{len(report.groups):,} duplicate groups "
        f"({report.total_duplicate_files:,} redundant) | "
        f"Reclaimable: {format_bytes(report.total_reclaimable_bytes)} | "
        f"Warnings: {len(report.warnings):,}"
    )


def format_group_file_rows(
    group: DuplicateGroup,
    root: Path,
) -> list[tuple[str, str]]:
    """Build (recommendation_tag, display_path) rows for a duplicate group."""
    rows: list[tuple[str, str]] = []
    for file_path in group.files:
        if group.recommendation is None:
            tag = "-"
        elif file_path == group.recommendation.keep:
            tag = "KEEP"
        else:
            tag = "REVIEW"
        try:
            display = str(file_path.relative_to(root))
        except ValueError:
            display = str(file_path)
        rows.append((tag, display))
    return rows


def export_report_by_format(report: ScanReport, destination: Path) -> str:
    """Export a ScanReport based on destination file extension."""
    suffix = destination.suffix.lower()
    if suffix == ".json":
        export_json(report, destination)
        return "json"
    if suffix == ".csv":
        export_csv(report, destination)
        return "csv"
    if suffix in (".html", ".htm"):
        export_html(report, destination)
        return "html"
    if suffix in (".txt", ""):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_text_report(report), encoding="utf-8")
        return "text"
    raise ValueError(
        f"Unsupported export extension {suffix!r}. "
        "Use .txt, .json, .csv, or .html."
    )


def launch_gui(initial_dir: Path | None = None) -> int:
    """Start the Tkinter read-only duplicate reviewer window."""
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError as exc:
        print(f"Error: tkinter is not available ({exc}).", file=sys.stderr)
        return 1

    root = tk.Tk()
    root.title("dedup — Read-Only Duplicate File Reviewer")
    root.geometry("1040x680")
    root.minsize(780, 520)

    state: dict[str, object] = {"report": None, "scanning": False}

    dir_var = tk.StringVar(value=str(initial_dir) if initial_dir else "")
    exclude_var = tk.StringVar(value=".git, node_modules, .venv")
    ignore_var = tk.StringVar(value="")
    min_size_var = tk.StringVar(value="1")
    symlink_var = tk.StringVar(value="skip")
    recommend_var = tk.StringVar(value="shortest-path")
    verify_var = tk.BooleanVar(value=True)
    summary_var = tk.StringVar(
        value="Read-only mode: select a directory and click Scan."
    )
    detail_var = tk.StringVar(value="Select a duplicate group to inspect files.")

    # Top controls frame
    controls = ttk.Frame(root, padding=10)
    controls.pack(fill=tk.X)

    ttk.Label(controls, text="Directory:").grid(row=0, column=0, sticky=tk.W)
    dir_entry = ttk.Entry(controls, textvariable=dir_var)
    dir_entry.grid(row=0, column=1, columnspan=4, sticky=tk.EW, padx=6)

    def browse_dir() -> None:
        chosen = filedialog.askdirectory(initialdir=dir_var.get() or str(Path.home()))
        if chosen:
            dir_var.set(chosen)

    ttk.Button(controls, text="Browse...", command=browse_dir).grid(
        row=0, column=5, padx=(0, 6)
    )

    ttk.Label(controls, text="Exclude dirs:").grid(
        row=1, column=0, sticky=tk.W, pady=(6, 0)
    )
    ttk.Entry(controls, textvariable=exclude_var).grid(
        row=1, column=1, columnspan=2, sticky=tk.EW, padx=6, pady=(6, 0)
    )
    ttk.Label(controls, text="Ignore globs:").grid(
        row=1, column=3, sticky=tk.W, pady=(6, 0)
    )
    ttk.Entry(controls, textvariable=ignore_var).grid(
        row=1, column=4, columnspan=2, sticky=tk.EW, padx=6, pady=(6, 0)
    )

    ttk.Label(controls, text="Recommend:").grid(
        row=2, column=0, sticky=tk.W, pady=(6, 0)
    )
    ttk.Combobox(
        controls,
        textvariable=recommend_var,
        values=VALID_STRATEGIES,
        state="readonly",
        width=14,
    ).grid(row=2, column=1, sticky=tk.W, padx=6, pady=(6, 0))

    ttk.Label(controls, text="Symlinks:").grid(
        row=2, column=2, sticky=tk.E, pady=(6, 0)
    )
    ttk.Combobox(
        controls,
        textvariable=symlink_var,
        values=("skip", "follow"),
        state="readonly",
        width=10,
    ).grid(row=2, column=3, sticky=tk.W, padx=6, pady=(6, 0))

    ttk.Checkbutton(
        controls,
        text="Byte-verify matches",
        variable=verify_var,
    ).grid(row=2, column=4, sticky=tk.W, padx=6, pady=(6, 0))

    btn_frame = ttk.Frame(controls)
    btn_frame.grid(row=2, column=5, sticky=tk.E, pady=(6, 0))

    scan_btn = ttk.Button(btn_frame, text="Scan")
    scan_btn.pack(side=tk.LEFT, padx=(0, 6))
    export_btn = ttk.Button(btn_frame, text="Export...", state=tk.DISABLED)
    export_btn.pack(side=tk.LEFT)

    controls.columnconfigure(1, weight=1)
    controls.columnconfigure(4, weight=1)

    # Read-only safety banner + summary
    banner = ttk.Label(
        root,
        text=(
            "Read-only reviewer: dedup never deletes, moves, or modifies files. "
            "Review groups independently before any manual cleanup."
        ),
        padding=(10, 4),
    )
    banner.pack(fill=tk.X)

    summary_label = ttk.Label(
        root,
        textvariable=summary_var,
        padding=(10, 4),
        relief=tk.GROOVE,
    )
    summary_label.pack(fill=tk.X, padx=10, pady=(0, 6))

    # Main split pane: groups on left, files + warnings on right
    paned = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
    paned.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

    left_frame = ttk.Frame(paned)
    groups_tree = ttk.Treeview(
        left_frame,
        columns=("group", "files", "size", "reclaimable", "status"),
        show="headings",
        selectmode="browse",
    )
    for col, heading, width in (
        ("group", "#", 45),
        ("files", "Files", 55),
        ("size", "File Size", 95),
        ("reclaimable", "Reclaimable", 105),
        ("status", "Status", 100),
    ):
        groups_tree.heading(col, text=heading)
        groups_tree.column(col, width=width, anchor=tk.W)
    groups_scroll = ttk.Scrollbar(
        left_frame, orient=tk.VERTICAL, command=groups_tree.yview
    )
    groups_tree.configure(yscrollcommand=groups_scroll.set)
    groups_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    groups_scroll.pack(side=tk.RIGHT, fill=tk.Y)
    paned.add(left_frame, weight=2)

    right_frame = ttk.Frame(paned)
    ttk.Label(right_frame, textvariable=detail_var, padding=(0, 0, 0, 4)).pack(
        anchor=tk.W
    )

    files_tree = ttk.Treeview(
        right_frame,
        columns=("rec", "path"),
        show="headings",
    )
    files_tree.heading("rec", text="Recommendation")
    files_tree.heading("path", text="File Path")
    files_tree.column("rec", width=110, anchor=tk.W)
    files_tree.column("path", width=420, anchor=tk.W)
    files_scroll = ttk.Scrollbar(
        right_frame, orient=tk.VERTICAL, command=files_tree.yview
    )
    files_tree.configure(yscrollcommand=files_scroll.set)
    files_tree.pack(fill=tk.BOTH, expand=True)
    files_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    ttk.Label(right_frame, text="Warnings:", padding=(0, 8, 0, 2)).pack(anchor=tk.W)
    warnings_list = tk.Listbox(right_frame, height=5)
    warnings_list.pack(fill=tk.X)
    paned.add(right_frame, weight=3)

    def on_group_select(_event: object) -> None:
        report = state["report"]
        if not isinstance(report, ScanReport):
            return
        selection = groups_tree.selection()
        if not selection:
            return
        idx = int(selection[0])
        group = report.groups[idx]
        files_tree.delete(*files_tree.get_children())
        for rec_tag, display_path in format_group_file_rows(group, report.root):
            files_tree.insert("", tk.END, values=(rec_tag, display_path))
        detail = f"Group {idx + 1} | SHA-256: {group.sha256[:16]}..."
        if group.recommendation is not None:
            detail += f" | {group.recommendation.reason}"
        detail_var.set(detail)

    groups_tree.bind("<<TreeviewSelect>>", on_group_select)

    def populate_report(report: ScanReport) -> None:
        state["report"] = report
        state["scanning"] = False
        scan_btn.configure(state=tk.NORMAL)
        export_btn.configure(state=tk.NORMAL)
        summary_var.set(format_summary_line(report))

        groups_tree.delete(*groups_tree.get_children())
        files_tree.delete(*files_tree.get_children())
        warnings_list.delete(0, tk.END)

        for idx, group in enumerate(report.groups):
            status = "verified" if group.verified else "hashed"
            groups_tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    idx + 1,
                    len(group.files),
                    format_bytes(group.size),
                    format_bytes(group.reclaimable_bytes),
                    status,
                ),
            )

        for warning in report.warnings:
            warnings_list.insert(
                tk.END, f"[{warning.stage}] {warning.path}: {warning.message}"
            )

        if report.groups:
            groups_tree.selection_set("0")
            on_group_select(None)
        else:
            detail_var.set("No duplicate files found.")

    def on_scan_error(message: str) -> None:
        state["scanning"] = False
        scan_btn.configure(state=tk.NORMAL)
        summary_var.set(f"Scan failed: {message}")
        messagebox.showerror("Scan Error", message)

    def start_scan() -> None:
        if state["scanning"]:
            return
        try:
            config = build_scan_config_from_inputs(
                dir_var.get(),
                exclude_raw=exclude_var.get(),
                ignore_raw=ignore_var.get(),
                min_size_raw=min_size_var.get(),
                symlink_policy=symlink_var.get(),
                verify_bytes=verify_var.get(),
                recommend_strategy=recommend_var.get(),
            )
        except ValueError as exc:
            messagebox.showwarning("Invalid Settings", str(exc))
            return

        state["scanning"] = True
        scan_btn.configure(state=tk.DISABLED)
        export_btn.configure(state=tk.DISABLED)
        summary_var.set(f"Scanning {config.root}...")

        def worker() -> None:
            try:
                report = run_scan(config, show_progress=False)
            except Exception as exc:  # noqa: BLE001
                root.after(0, lambda msg=str(exc): on_scan_error(msg))
            else:
                root.after(0, lambda rep=report: populate_report(rep))

        threading.Thread(target=worker, daemon=True).start()

    def export_current() -> None:
        report = state["report"]
        if not isinstance(report, ScanReport):
            return
        chosen = filedialog.asksaveasfilename(
            title="Export Duplicate Report",
            defaultextension=".html",
            filetypes=[
                ("HTML Report", "*.html"),
                ("JSON Report", "*.json"),
                ("CSV Table", "*.csv"),
                ("Text Report", "*.txt"),
            ],
        )
        if not chosen:
            return
        try:
            fmt = export_report_by_format(report, Path(chosen))
        except (OSError, ValueError) as exc:
            messagebox.showerror("Export Error", str(exc))
            return
        messagebox.showinfo("Export Complete", f"Exported {fmt} report to:\n{chosen}")

    scan_btn.configure(command=start_scan)
    export_btn.configure(command=export_current)

    root.mainloop()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for launching the read-only desktop GUI."""
    parser = argparse.ArgumentParser(
        prog="dedup-gui",
        description="Launch the read-only Duplicate File Reviewer desktop GUI.",
    )
    parser.add_argument(
        "directory",
        nargs="?",
        type=Path,
        default=None,
        help="Optional initial directory to pre-fill in the GUI.",
    )
    args = parser.parse_args(argv)
    return launch_gui(initial_dir=args.directory)


if __name__ == "__main__":
    raise SystemExit(main())
