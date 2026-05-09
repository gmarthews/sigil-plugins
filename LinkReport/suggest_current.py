#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import json
import os
import re
import sys
from datetime import datetime


def run(bk):
    import lib

    print("=== LinkReport: Scan Current Page ===")

    # Build list of XHTML files for user to choose from
    text_files = []
    for (file_id, href, mime) in bk.manifest_iter():
        if mime != 'application/xhtml+xml':
            continue
        text_files.append((file_id, href))

    if not text_files:
        print("ERROR: No XHTML files found.")
        return 1

    try:
        from plugin_utils import get_qt_modules
        QtWidgets, _, _ = get_qt_modules()
        app = QtWidgets.QApplication.instance()
        if app is None:
            app = QtWidgets.QApplication(sys.argv)

        # Build display names
        item_list = []
        file_map = []
        for (file_id, href) in text_files:
            display = href
            try:
                content = bk.readfile(file_id)
                title_match = re.search(r'<title>(.*?)</title>', content, re.DOTALL)
                if title_match:
                    title = title_match.group(1).strip()
                    if title:
                        display = "%s (%s)" % (title, href)
            except Exception:
                pass
            item_list.append(display)
            file_map.append(file_id)

        item, ok = QtWidgets.QInputDialog.getItem(
            None,
            "LinkReport — Select Page",
            "Choose a section to scan:",
            item_list,
            0,
            False,
        )

        if not ok:
            return 0

        file_id = file_map[item_list.index(item)]
    except ImportError:
        print("Qt not available — scanning first XHTML file.")
        file_id = text_files[0][0]

    print("Scanning: %s" % file_id)
    term_index, file_contents, _ = lib.build_index(bk)
    print("  %d terms in index" % len(term_index))

    html = file_contents.get(file_id)
    if not html:
        print("ERROR: Could not read content for: %s" % file_id)
        return 1

    suggestions = lib.find_suggestions(file_id, html, term_index)
    if not suggestions:
        print()
        print("No link suggestions for this page.")
        write_json([])
        return 0

    print()
    print("Found %d suggestion(s) for: %s" % (len(suggestions), file_id))
    for i, s in enumerate(suggestions, 1):
        print("  [%d] \"%s\" → %s (%s) | %d inbound" % (
            i, s['original_text'], s['target'], s['title'], s.get('inbound', 0)))

    write_json(suggestions)
    print()
    print("Saved %d suggestions to: suggestions.json" % len(suggestions))
    print("Run Mode 4 (Apply Suggestions) to insert these links.")
    return 0


def write_json(suggestions):
    """Write suggestions to dashboard/suggestions.json"""
    import lib

    data = {
        "source_mode": "suggest_current",
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "suggestion_count": len(suggestions),
        "suggestions": [{
            "file": s['file_id'],
            "term": s['term'],
            "target": s['target'],
            "title": s.get('title', ''),
            "original_text": s['original_text'],
            "replacement_text": s['original_text'],
            "position": s['position'],
            "inbound_count": s.get('inbound', 0),
        } for s in suggestions],
    }

    path = os.path.join(lib.DASHBOARD_DIR, 'suggestions.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
