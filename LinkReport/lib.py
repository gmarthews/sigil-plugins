#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import re
import json
import os

DASHBOARD_DIR = '/home/greg/Microcozm Choose Life/dashboard'
CACHE_DIR = os.path.join(DASHBOARD_DIR, '.cache')
NAV_FILES = ['CoverPage.xhtml', 'TableOfContents.xhtml', 'navtoc.xhtml',
             'OPS/CoverPage.xhtml', 'OPS/TableOfContents.xhtml', 'OPS/navtoc.xhtml']

STOP_WORDS = set([
    'a', 'an', 'the', 'it', 'this', 'that', 'there', 'here',
    'click', 'next', 'back', 'previous', 'continue', 'go',
    'read', 'more', 'page', 'link', 'see', 'find', 'come',
    'get', 'make', 'take', 'and', 'or', 'but', 'not', 'if',
    'then', 'than', 'so', 'to', 'in', 'on', 'at', 'by', 'for',
    'with', 'from', 'up', 'about', 'into', 'over', 'after',
    'also', 'just', 'only', 'can', 'will', 'do', 'did', 'has',
    'have', 'had', 'was', 'were', 'are', 'is', 'am', 'be',
])

def build_index(bk):
    """Scan all XHTML files for <a> tags, build term index and cache file contents."""
    term_index = {}
    file_contents = {}
    inbound_count = {}

    # First pass: count inbound links per target
    for (file_id, href, mime) in bk.manifest_iter():
        if mime != 'application/xhtml+xml':
            continue
        try:
            content = bk.readfile(file_id)
            file_contents[file_id] = content
        except Exception:
            continue

    for file_id, content in file_contents.items():
        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>', content)
        for link in links:
            clean = link.split('#')[0]
            if clean.startswith('../'):
                clean = clean[3:]
            elif clean.startswith('./'):
                clean = clean[2:]
            if clean and not clean.startswith('http'):
                inbound_count[clean] = inbound_count.get(clean, 0) + 1

    # Second pass: extract anchor text and build term index
    for file_id, content in file_contents.items():
        matches = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', content, re.DOTALL)
        for link_href, anchor_text in matches:
            clean = link_href.split('#')[0]
            if clean.startswith('../'):
                clean = clean[3:]
            elif clean.startswith('./'):
                clean = clean[2:]
            if clean.startswith('http://') or clean.startswith('https://'):
                continue
            if not clean:
                continue

            # Strip inner tags from anchor text
            text = re.sub(r'<[^>]+>', '', anchor_text).strip()
            if not text:
                continue

            # Lowercase for indexing
            key = text.lower()

            # Filter stop words and length
            words = key.split()
            if len(words) == 0 or len(words) > 4:
                continue
            if key in STOP_WORDS:
                continue
            if len(key) < 2:
                continue

            if key not in term_index:
                term_index[key] = {
                    'target': clean,
                    'inbound': inbound_count.get(clean, 0),
                    'anchor_text': text,
                }
            else:
                # Keep highest inbound count
                if inbound_count.get(clean, 0) > term_index[key]['inbound']:
                    term_index[key] = {
                        'target': clean,
                        'inbound': inbound_count.get(clean, 0),
                        'anchor_text': text,
                    }

    return term_index, file_contents, inbound_count


def _get_section_targets(html):
    """Extract all unique href targets from <a> tags in this section."""
    targets = set()
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\']', html):
        clean = m.group(1).split('#')[0]
        if clean.startswith('../'):
            clean = clean[3:]
        elif clean.startswith('./'):
            clean = clean[2:]
        if clean and not clean.startswith('http'):
            targets.add(clean)
    return targets


def _get_text_regions(html):
    """Extract text regions outside <a>, <script>, <style>, <head> tags.
    Returns list of (start_pos, end_pos, text) tuples."""
    regions = []
    # Find all tag regions to skip
    skip_regions = []

    # Skip <head>...</head>
    for m in re.finditer(r'<head\b[^>]*>(.*?)</head>', html, re.DOTALL | re.IGNORECASE):
        skip_regions.append((m.start(), m.end()))

    # Skip <script>...</script>
    for m in re.finditer(r'<script\b[^>]*>(.*?)</script>', html, re.DOTALL | re.IGNORECASE):
        skip_regions.append((m.start(), m.end()))

    # Skip <style>...</style>
    for m in re.finditer(r'<style\b[^>]*>(.*?)</style>', html, re.DOTALL | re.IGNORECASE):
        skip_regions.append((m.start(), m.end()))

    # Skip content inside <a>...</a>
    for m in re.finditer(r'<a\b[^>]*>.*?</a>', html, re.DOTALL | re.IGNORECASE):
        skip_regions.append((m.start(), m.end()))

    # Also skip any unclosed <a> tags (edge case)
    for m in re.finditer(r'<a\b[^>]*>', html, re.IGNORECASE):
        # Check if this <a> is not part of a closed pair
        start = m.start()
        already_skipped = False
        for sr in skip_regions:
            if sr[0] <= start < sr[1]:
                already_skipped = True
                break
        if not already_skipped:
            # Find matching </a>
            close = html.find('</a>', start)
            if close >= 0:
                skip_regions.append((start, close + 4))
            else:
                skip_regions.append((start, len(html)))

    skip_regions.sort()

    # Merge overlapping skip regions
    merged = []
    for sr in skip_regions:
        if merged and sr[0] <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], sr[1]))
        else:
            merged.append(sr)

    # Extract text between skip regions
    pos = 0
    for sr in merged:
        if sr[0] > pos:
            text = html[pos:sr[0]]
            # Strip tags to get plain text
            plain = re.sub(r'<[^>]+>', '', text)
            if plain.strip():
                regions.append((pos, sr[0], plain))
        pos = sr[1]

    # Tail text
    if pos < len(html):
        text = html[pos:]
        plain = re.sub(r'<[^>]+>', '', text)
        if plain.strip():
            regions.append((pos, len(html), plain))

    return regions


def find_suggestions(file_id, html, term_index):
    """Find linkable terms in a section's HTML.
    Returns list of (term, target, title, inbound, position, original_text) tuples."""
    suggestions = []
    targets_already_linked = _get_section_targets(html)
    text_regions = _get_text_regions(html)

    # Sort terms by length descending for longest-match preference
    sorted_terms = sorted(term_index.keys(), key=lambda t: -len(t))

    for region_start, region_end, plain_text in text_regions:
        # Track positions already matched in this region (for proximity dedup)
        matched_positions = {}  # term -> last position

        for term in sorted_terms:
            info = term_index[term]

            # Word boundary match, case-insensitive
            pattern = r'\b' + re.escape(term) + r'\b'
            for m in re.finditer(pattern, plain_text, re.IGNORECASE):
                match_start = m.start()
                match_end = m.end()
                original = plain_text[match_start:match_end]

                # Absolute position in the full HTML
                abs_pos = region_start + match_start

                # Check proximity dedup (same term within 50 chars)
                if term in matched_positions:
                    last_pos = matched_positions[term]
                    if abs(last_pos - abs_pos) < 50:
                        continue
                matched_positions[term] = abs_pos

                # Check target not already linked in this section
                if info['target'] in targets_already_linked:
                    continue

                # Get title from term info (we'll use anchor_text as title proxy)
                title = info['anchor_text']

                suggestions.append({
                    'term': term,
                    'target': info['target'],
                    'title': title,
                    'inbound': info['inbound'],
                    'position': abs_pos,
                    'original_text': original,
                    'file_id': file_id,
                })

    # Sort by inbound count descending, then by position
    suggestions.sort(key=lambda s: (-s['inbound'], s['position']))

    # Cap at 5 per section
    return suggestions[:5]


def apply_suggestions(bk, file_id, suggestions):
    """Apply suggestions to a file. Sorts by position descending to avoid offset issues.
    Returns count of applied links."""
    # Sort descending by position (apply last-to-first)
    suggestions.sort(key=lambda s: -s['position'])

    applied = 0
    for s in suggestions:
        original = s['original_text']
        replacement = s.get('edited_text', original)
        target = s['target']
        new_html = '<a href="%s">%s</a>' % (target, replacement)

        try:
            bk.set_replaced(file_id, original, new_html)
            applied += 1
        except Exception as e:
            print("  Warning: could not apply link '%s' in %s: %s" % (original, file_id, str(e)))

    return applied
