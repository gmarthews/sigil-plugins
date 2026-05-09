#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import json
import os
from datetime import datetime


def run(bk):
    import lib

    print("=== LinkReport: Scan All Pages ===")
    print("Building term index from existing links...")
    term_index, file_contents, _ = lib.build_index(bk)
    print("  %d terms in index" % len(term_index))
    print("  %d files scanned" % len(file_contents))

    all_suggestions = []
    total_files_with_suggestions = 0

    for file_id in sorted(file_contents.keys()):
        html = file_contents[file_id]
        suggestions = lib.find_suggestions(file_id, html, term_index)
        if suggestions:
            total_files_with_suggestions += 1
            all_suggestions.extend(suggestions)
            print("  %s: %d suggestions" % (file_id, len(suggestions)))

    print()
    print("=" * 50)
    print("SCAN COMPLETE")
    print("  Files with suggestions: %d" % total_files_with_suggestions)
    print("  Total suggestions: %d" % len(all_suggestions))

    if not all_suggestions:
        print("No suggestions found anywhere.")
        write_json([])
        return 0

    write_json(all_suggestions)
    print("Saved %d suggestions to: suggestions.json" % len(all_suggestions))
    print("Run Mode 4 (Apply Suggestions) to insert these links.")
    return 0


def write_json(suggestions):
    """Write suggestions to dashboard/suggestions.json"""
    import lib

    data = {
        "source_mode": "suggest_all",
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
