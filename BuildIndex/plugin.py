#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import sys
import os
import json

def run(bk):
    print("=== Build Index ===")
    base_dir = '/home/greg/Microcozm Choose Life'
    cat_path = os.path.join(base_dir, 'dashboard', 'categorization.json')
    map_path = os.path.join(base_dir, 'chapter-map.json')
    
    if not os.path.exists(cat_path):
        print("ERROR: categorization.json not found.")
        print("Run CategorizeSections plugin first.")
        return 1
    
    with open(cat_path, 'r', encoding='utf-8') as f:
        categorization = json.load(f)
    
    old_data = []
    if os.path.exists(map_path):
        with open(map_path, 'r', encoding='utf-8') as f:
            old_data = json.load(f)
    
    title_to_entry = {}
    for entry in old_data:
        title = entry.get('title', '').strip().lower()
        if title:
            title_to_entry[title] = entry
    
    max_ref = 0
    for entry in old_data:
        ref = entry.get('excel_ref', 0)
        if ref > max_ref:
            max_ref = ref
    next_ref = max_ref + 1
    
    new_map = []
    matched = 0
    added = 0
    skipped = 0
    
    for href, info in sorted(categorization.items()):
        if not info.get('include', False):
            skipped += 1
            continue
        
        title = info.get('title', 'Unknown')
        title_lower = title.lower()
        
        existing = title_to_entry.get(title_lower)
        if existing:
            entry = dict(existing)
            entry['target_file'] = href
            matched += 1
        else:
            entry = {
                'title': title,
                'excel_ref': next_ref,
                'target_file': href,
                'keywords': [],
                'inbound_links': [],
                'outbound_links': [],
            }
            next_ref += 1
            added += 1
        
        new_map.append(entry)
    
    new_map.sort(key=lambda x: x.get('title', '').lower())
    
    with open(map_path, 'w', encoding='utf-8') as f:
        json.dump(new_map, f, indent=2, ensure_ascii=False)
    
    print("Matched existing: %d" % matched)
    print("Added new: %d" % added)
    print("Skipped: %d" % skipped)
    print("Total entries: %d" % len(new_map))
    print("chapter-map.json updated: %s" % map_path)
    return 0

def main():
    print("I reached main when I should not have")
    return -1

if __name__ == "__main__":
    sys.exit(main())
