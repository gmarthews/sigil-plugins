#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import json
import os
import re
import sys
import tempfile
import webbrowser
from datetime import datetime


def run(bk):
    import lib

    print("=== LinkReport: Apply Suggestions ===")

    # ── 1. Read suggestions.json ──────────────────────────────
    path = os.path.join(lib.DASHBOARD_DIR, 'suggestions.json')
    if not os.path.exists(path):
        print("ERROR: No suggestions file found.")
        print("Run Mode 2 (Scan a single page) or Mode 3 (Scan All Pages) first.")
        return 1

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    suggestions = data.get('suggestions', [])
    if not suggestions:
        print("ERROR: suggestions.json is empty.")
        return 1

    source_mode = data.get('source_mode', 'unknown')
    generated_at = data.get('generated_at', 'unknown')

    # ── 2. Build file-id to href mapping from manifest ───────
    file_id_to_href = {}
    href_to_file_id = {}
    for (file_id, href, mime) in bk.manifest_iter():
        if mime == 'application/xhtml+xml':
            file_id_to_href[file_id] = href
            href_to_file_id[href] = file_id

    # Build href → TOC title mapping from chapter-map.json
    MAP_PATH = '/home/greg/Microcozm Choose Life/chapter-map.json'
    href_to_toc_title = {}
    if os.path.exists(MAP_PATH):
        try:
            with open(MAP_PATH, 'r') as f:
                map_data = json.load(f)
            for entry in map_data:
                href = entry.get('target_file', '')
                title = entry.get('title', '')
                if href and title:
                    href_to_toc_title[href] = title
        except Exception:
            pass

    # ── 3. Group by file, sort by position descending ─────────
    by_file = {}
    for s in suggestions:
        fid = s['file']
        by_file.setdefault(fid, []).append(s)

    ordered_files = sorted(by_file.keys())

    ordered = []
    for fid in ordered_files:
        file_suggestions = sorted(by_file[fid], key=lambda s: -s['position'])
        for s in file_suggestions:
            ordered.append((fid, file_id_to_href.get(fid, fid), s))

    files_involved = len(by_file)
    total_suggestions = len(ordered)

    print("Loaded: %s" % path)
    print("  Source: %s" % source_mode)
    print("  Generated: %s" % generated_at)
    print("  Suggestions: %d" % total_suggestions)
    print("  Files involved: %d" % files_involved)
    print()

    # ── 4. Build Qt dialog ───────────────────────────────────
    try:
        from plugin_utils import get_qt_modules
        QtWidgets, QtGui, QtCore = get_qt_modules()
    except ImportError as e:
        print("Qt not available — cannot show apply dialog.")
        return 1

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)

    dialog = QtWidgets.QDialog()
    dialog.setWindowTitle("LinkReport — Apply Suggestions")
    dialog.resize(800, 500)
    dialog.setModal(False)

    layout = QtWidgets.QVBoxLayout(dialog)

    # Stale warning
    if generated_at != 'unknown':
        try:
            gen_time = datetime.strptime(generated_at, "%Y-%m-%dT%H:%M:%S")
            age_hours = (datetime.now() - gen_time).total_seconds() / 3600
            if age_hours > 1:
                stale_label = QtWidgets.QLabel(
                    "Suggestions are %.0f hours old — consider re-scanning." % age_hours
                )
                stale_label.setStyleSheet(
                    "background: #fff3e0; color: #e65100; font-weight: bold; padding: 8px; border-radius: 4px;"
                )
                stale_label.setWordWrap(True)
                layout.addWidget(stale_label)
        except Exception:
            pass

    # Summary label
    summary_label = QtWidgets.QLabel(
        "%d suggestions across %d file(s). Uncheck any you don't want to apply." % (total_suggestions, files_involved)
    )
    layout.addWidget(summary_label)

    # Table
    table = QtWidgets.QTableWidget()
    table.setColumnCount(5)
    table.setHorizontalHeaderLabels(["", "Term", "Target", "TOC Entry", "Inbound"])

    header = table.horizontalHeader()
    header.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
    header.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
    header.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
    header.setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
    header.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
    table.setColumnWidth(0, 35)

    table.setMaximumHeight(450)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)

    # Populate rows
    row = 0
    prev_file = None
    for fid, href, s in ordered:
        # File header row
        if fid != prev_file:
            table.insertRow(row)
            toc_title = href_to_toc_title.get(href, '')
            if toc_title:
                header_text = "── %s (%s) ──" % (toc_title, href)
            else:
                header_text = "── %s ──" % href
            header_item = QtWidgets.QTableWidgetItem(header_text)
            header_item.setFlags(QtCore.Qt.ItemIsEnabled)
            header_item.setFont(QtGui.QFont(header_item.font().family(), header_item.font().pointSize(), QtGui.QFont.Bold))
            for col in range(5):
                if col == 0:
                    table.setItem(row, col, header_item)
                else:
                    table.setItem(row, col, QtWidgets.QTableWidgetItem(""))
            table.setSpan(row, 0, 1, 5)
            row += 1
            prev_file = fid

        # Suggestion row
        table.insertRow(row)
        table.setRowHeight(row, 26)

        # Checkbox
        check = QtWidgets.QTableWidgetItem()
        check.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
        check.setCheckState(QtCore.Qt.Checked)
        table.setItem(row, 0, check)

        # Term
        term_item = QtWidgets.QTableWidgetItem(s['original_text'])
        term_item.setFlags(QtCore.Qt.ItemIsEnabled)
        table.setItem(row, 1, term_item)

        # Target
        target_item = QtWidgets.QTableWidgetItem(s['target'])
        target_item.setFlags(QtCore.Qt.ItemIsEnabled)
        table.setItem(row, 2, target_item)

        # TOC Entry
        toc_title = href_to_toc_title.get(s['target'], s.get('title', ''))
        toc_item = QtWidgets.QTableWidgetItem(toc_title)
        toc_item.setFlags(QtCore.Qt.ItemIsEnabled)
        table.setItem(row, 3, toc_item)

        # Inbound
        inbound_item = QtWidgets.QTableWidgetItem(str(s.get('inbound', 0)))
        inbound_item.setFlags(QtCore.Qt.ItemIsEnabled)
        inbound_item.setTextAlignment(QtCore.Qt.AlignCenter)
        table.setItem(row, 4, inbound_item)

        # Store data for apply phase
        check.setData(QtCore.Qt.UserRole, {
            'file_id': fid,
            'original_text': s['original_text'],
            'target': s['target'],
            'position': s['position'],
        })

        row += 1

    layout.addWidget(table)

    # Buttons
    button_layout = QtWidgets.QHBoxLayout()

    viewer_btn = QtWidgets.QPushButton("Open in e-book Viewer")

    preview_btn = QtWidgets.QPushButton("Preview Selected")

    apply_checked_btn = QtWidgets.QPushButton("Apply Checked")
    apply_checked_btn.setDefault(True)

    apply_all_btn = QtWidgets.QPushButton("Apply All")

    select_none_btn = QtWidgets.QPushButton("Select None")

    cancel_btn = QtWidgets.QPushButton("Cancel")

    button_layout.addWidget(viewer_btn)
    button_layout.addWidget(preview_btn)
    button_layout.addWidget(apply_checked_btn)
    button_layout.addWidget(apply_all_btn)
    button_layout.addWidget(select_none_btn)
    button_layout.addStretch()
    button_layout.addWidget(cancel_btn)
    layout.addLayout(button_layout)

    def do_open_viewer():
        epub_path = os.path.join('/home/greg', 'Microcozm Choose Life.epub')
        if os.path.exists(epub_path):
            import subprocess
            subprocess.Popen(['ebook-viewer', epub_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            print("EPUB not found at: %s" % epub_path)

    viewer_btn.clicked.connect(do_open_viewer)

    def get_selected_file_id():
        """Get the file_id of the currently selected row."""
        selected = table.selectedItems()
        if not selected:
            return None
        row = selected[0].row()
        # Walk up to find a checkbox with data
        while row >= 0:
            check = table.item(row, 0)
            if check is not None:
                data = check.data(QtCore.Qt.UserRole)
                if data is not None:
                    return data['file_id']
            row -= 1
        return None

    def do_preview():
        fid = get_selected_file_id()
        if not fid:
            return
        try:
            content = bk.readfile(fid)
            tmp = tempfile.NamedTemporaryFile(suffix='.html', delete=False, mode='w', encoding='utf-8')
            tmp.write(content)
            tmp.close()
            webbrowser.open('file://' + tmp.name)
        except Exception as e:
            print("  Preview error: %s" % str(e))

    # Signal handlers (Approach 2: just close dialog, apply after)
    result = {'action': None}
    event_loop = QtCore.QEventLoop()

    def do_apply_checked():
        result['action'] = 'checked'
        dialog.hide()
        event_loop.quit()

    def do_apply_all():
        result['action'] = 'all'
        dialog.hide()
        event_loop.quit()

    def do_cancel():
        result['action'] = 'cancel'
        dialog.hide()
        event_loop.quit()

    def do_select_none():
        for r in range(table.rowCount()):
            check = table.item(r, 0)
            if check is not None:
                check.setCheckState(QtCore.Qt.Unchecked)

    preview_btn.clicked.connect(do_preview)
    apply_checked_btn.clicked.connect(do_apply_checked)
    apply_all_btn.clicked.connect(do_apply_all)
    select_none_btn.clicked.connect(do_select_none)
    cancel_btn.clicked.connect(do_cancel)

    # Show dialog non-modally
    dialog.show()
    event_loop.exec()

    if result['action'] == 'cancel' or result['action'] is None:
        print("Apply cancelled by user.")
        return 0

    # ── 5. Collect suggestions to apply ──────────────────────
    to_apply = []

    if result['action'] == 'all':
        for fid, href, s in ordered:
            to_apply.append((fid, s))
    else:
        for r in range(table.rowCount()):
            check = table.item(r, 0)
            if check is not None and check.checkState() == QtCore.Qt.Checked:
                data = check.data(QtCore.Qt.UserRole)
                if data is not None:
                    to_apply.append((data['file_id'], data))

    if not to_apply:
        print("No suggestions selected for apply.")
        return 0

    print("Applying suggestions...")

    # ── 5.5 Backup files before modification ─────────────────
    backup_dir = os.path.join(lib.DASHBOARD_DIR, 'backups', datetime.now().strftime('%Y%m%d_%H%M%S'))
    try:
        os.makedirs(backup_dir, exist_ok=True)
        for fid in sorted(by_file_apply.keys()):
            try:
                content = bk.readfile(fid)
                backup_path = os.path.join(backup_dir, fid + '.bak')
                os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                with open(backup_path, 'w', encoding='utf-8') as f:
                    f.write(content)
            except Exception as e:
                print("  [WARN] Could not backup %s: %s" % (fid, str(e)))
        print("  Backups saved to: %s" % backup_dir)
    except Exception as e:
        print("  [WARN] Backup failed: %s" % str(e))

    # ── 6. Group by file ─────────────────────────────────────
    by_file_apply = {}
    for fid, s in to_apply:
        by_file_apply.setdefault(fid, []).append(s)

    # ── 7. Apply per file ────────────────────────────────────
    total_applied = 0
    total_skipped = 0

    for fid in sorted(by_file_apply.keys()):
        file_suggestions = by_file_apply[fid]

        # Sort by position DESCENDING (apply last-to-first so positions stay stable)
        file_suggestions.sort(key=lambda s: -s['position'])

        try:
            current_content = bk.readfile(fid)
        except Exception as e:
            print("  [SKIP] %s: cannot read file — %s" % (fid, str(e)))
            total_skipped += len(file_suggestions)
            continue

        applied_here = 0
        skipped_here = 0

        # Track applied positions to detect overlaps
        applied_positions = []

        # Find existing <a> tags to prevent nesting
        existing_links = [(m.start(), m.end()) for m in re.finditer(r'<a\b[^>]*>.*?</a>', current_content, re.DOTALL)]

        for s in file_suggestions:
            original = s['original_text']
            position = s['position']
            target = s['target']

            # Safety check: verify text matches exactly at recorded position
            if position < 0 or position + len(original) > len(current_content):
                print("  [SKIP] %s: '%s' position %d out of bounds (content changed?)" % (
                    fid, original, position))
                skipped_here += 1
                continue

            check_region = current_content[position:position + len(original)]

            if check_region != original:
                print("  [SKIP] %s: '%s' not found at position %d (content changed?)" % (
                    fid, original, position))
                skipped_here += 1
                continue

            # Check for overlapping with already-applied suggestions
            new_start = position
            new_end = position + len(original)
            overlap = False
            for (applied_start, applied_end) in applied_positions:
                if new_start < applied_end and new_end > applied_start:
                    overlap = True
                    break
            if overlap:
                print("  [SKIP] %s: '%s' overlaps with already-applied suggestion" % (fid, original))
                skipped_here += 1
                continue

            # Check if position is inside an existing <a> tag (nested link prevention)
            inside_link = False
            for (link_start, link_end) in existing_links:
                if link_start <= position < link_end:
                    inside_link = True
                    break
            if inside_link:
                print("  [SKIP] %s: '%s' is inside existing <a> tag" % (fid, original))
                skipped_here += 1
                continue

            # Position-aware replacement — only changes this exact occurrence
            replacement = '<a href="%s">%s</a>' % (target, original)
            current_content = current_content[:position] + replacement + current_content[position + len(original):]
            applied_here += 1
            total_applied += 1
            applied_positions.append((new_start, new_end))

        # Write modified content back to file once
        if applied_here > 0:
            try:
                bk.writefile(fid, current_content)
                print("  [OK] %s: %d applied" % (fid, applied_here))
            except Exception as e:
                print("  [ERROR] %s: failed to write file: %s" % (fid, str(e)))
                total_skipped += applied_here
        if skipped_here > 0:
            print("  [SKIP] %s: %d skipped" % (fid, skipped_here))

    # ── 8. Summary ───────────────────────────────────────────
    print()
    print("=" * 50)
    print("APPLY COMPLETE")
    print("  Applied: %d" % total_applied)
    if total_skipped > 0:
        print("  Skipped: %d (content changed or unchecked)" % total_skipped)
    print()
    print("Tip: Run Mode 2 on another page to scan for more suggestions.")
    return 0
