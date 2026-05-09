#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import sys
import os
import re
import json

NAV_TITLES = [
    'cover page', 'table of contents', 'contents', 'toc',
    'glossary', 'index', 'about', 'copyright', 'credits',
]

def guess_category(title, content, file_size):
    title_lower = title.lower().strip()
    if not title_lower or title_lower == 'no title':
        return 'placeholder'
    if title_lower in NAV_TITLES:
        return 'nav'
    if file_size < 300:
        return 'placeholder'
    return 'content'

def run(bk):
    print("=== Categorize Sections ===")
    base_dir = '/home/greg/Microcozm Choose Life'
    output_path = os.path.join(base_dir, 'dashboard', 'categorization.json')
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    sections = {}
    counts = {'content': 0, 'nav': 0, 'placeholder': 0}
    
    for (file_id, href, mime) in bk.manifest_iter():
        if mime != 'application/xhtml+xml':
            continue
        try:
            content = bk.readfile(file_id)
            file_size = len(content.encode('utf-8'))
            title_match = re.search(r'<title>(.*?)</title>', content, re.DOTALL)
            title = title_match.group(1).strip() if title_match else 'No title'
            category = guess_category(title, content, file_size)
            counts[category] = counts.get(category, 0) + 1
            sections[href] = {'title': title, 'category': category, 'include': category != 'placeholder', 'size_kb': round(file_size / 1024, 1)}
        except Exception as e:
            print("Error reading %s: %s" % (href, str(e)))
    
    print("Scanned %d XHTML files" % len(sections))
    print("  Content: %d" % counts['content'])
    print("  Nav: %d" % counts['nav'])
    print("  Placeholder: %d" % counts['placeholder'])
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(sections, f, indent=2, ensure_ascii=False)
    print("Categorization saved to: %s" % output_path)
    return 0

def main():
    print("I reached main when I should not have")
    return -1

if __name__ == "__main__":
    sys.exit(main())
