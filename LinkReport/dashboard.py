#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import os
import re
import json
from datetime import datetime

DASHBOARD_DIR = '/home/greg/Microcozm Choose Life/dashboard'
CACHE_DIR = os.path.join(DASHBOARD_DIR, '.cache')
MAP_PATH = '/home/greg/Microcozm Choose Life/chapter-map.json'
NAV_FILES = ['CoverPage.xhtml', 'TableOfContents.xhtml', 'navtoc.xhtml',
             'OPS/CoverPage.xhtml', 'OPS/TableOfContents.xhtml', 'OPS/navtoc.xhtml']

def run(bk):
    print("=== Link Report: Generate Dashboard ===")
    os.makedirs(DASHBOARD_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)

    # Load endings
    plugin_dir = os.path.dirname(os.path.abspath(__file__))
    endings_path = os.path.join(plugin_dir, 'endings.txt')
    endings_set = set()
    if os.path.exists(endings_path):
        with open(endings_path, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    endings_set.add(line)
        print("Loaded %d endings from endings.txt" % len(endings_set))

    # Load last-run snapshot
    last_run_path = os.path.join(CACHE_DIR, 'last-run.json')
    last_run = None
    if os.path.exists(last_run_path):
        try:
            with open(last_run_path, 'r') as f:
                last_run = json.load(f)
            print("Loaded last-run snapshot")
        except Exception as e:
            print("Could not load last-run: %s" % str(e))

    # Scan all XHTML files
    all_files = {}
    for (file_id, href, mime) in bk.manifest_iter():
        if mime != 'application/xhtml+xml':
            continue
        try:
            content = bk.readfile(file_id)
            title_match = re.search(r'<title>(.*?)</title>', content, re.DOTALL)
            title = title_match.group(1).strip() if title_match else 'No title'
            body_match = re.search(r'<body[^>]*>(.*?)</body>', content, re.DOTALL)
            body_text = body_match.group(1).strip() if body_match else ''
            plain_text = re.sub(r'<[^>]+>', '', body_text)[:300].strip()
            all_files[href] = {
                'title': title,
                'content': content,
                'plain_text': plain_text,
                'size_kb': round(len(content.encode('utf-8')) / 1024, 1),
            }
        except Exception as e:
            print("Error reading %s: %s" % (href, str(e)))

    print("Scanned %d XHTML files" % len(all_files))

    # Extract links
    internal_links = []
    external_urls = []
    broken_links = []
    inbound_count = {h: 0 for h in all_files}
    outbound_targets = {h: set() for h in all_files}
    all_hrefs = set(all_files.keys())

    for href, info in sorted(all_files.items()):
        content = info.get('content', '')
        if not content:
            try:
                content = bk.readfile(href)
            except Exception:
                content = ''
        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\']', content)
        for link in links:
            clean = link.split('#')[0]
            if clean.startswith('../'):
                clean = clean[3:]
            elif clean.startswith('./'):
                clean = clean[2:]
            if clean.startswith('http://') or clean.startswith('https://'):
                external_urls.append({'source': href, 'source_title': info['title'], 'url': link})
            elif clean:
                if clean in all_hrefs:
                    inbound_count[clean] = inbound_count.get(clean, 0) + 1
                    outbound_targets[href].add(clean)
                    internal_links.append({
                        'source': href,
                        'source_title': info['title'],
                        'target': clean,
                        'target_title': all_files[clean]['title'] if clean in all_files else 'Unknown',
                    })
                else:
                    broken_links.append({'source': href, 'source_title': info['title'], 'target': clean})

    # Build chapters list with categories
    chapters = []
    for href, info in sorted(all_files.items()):
        is_nav = href in NAV_FILES
        is_ending = href in endings_set
        out_count = len(outbound_targets[href])
        in_count = inbound_count.get(href, 0)

        if is_nav:
            category = 'navigation'
        elif is_ending:
            category = 'ending'
        elif in_count == 0 and out_count > 0:
            category = 'orphan'
        elif out_count == 0 and in_count > 0:
            category = 'deadend'
        else:
            category = 'content'

        chapters.append({
            'href': href,
            'title': info['title'],
            'size_kb': info['size_kb'],
            'outbound_count': out_count,
            'inbound_count': in_count,
            'preview': info['plain_text'],
            'category': category,
        })

    chapters.sort(key=lambda x: x['inbound_count'], reverse=True)

    # Graph data
    graph_nodes = []
    graph_links = []
    href_to_index = {}
    for i, ch in enumerate(chapters):
        graph_nodes.append({
            'id': ch['href'], 'title': ch['title'],
            'inbound': ch['inbound_count'], 'outbound': ch['outbound_count'],
            'category': ch['category'],
        })
        href_to_index[ch['href']] = i
    for link in internal_links:
        if link['source'] in href_to_index and link['target'] in href_to_index:
            graph_links.append({'source': href_to_index[link['source']], 'target': href_to_index[link['target']]})

    # Totals
    total_files = len(all_files)
    total_internal = len(internal_links)
    total_external = len(external_urls)
    total_broken = len(broken_links)
    orphans = [c for c in chapters if c['inbound_count'] == 0 and c['href'] not in NAV_FILES and c['category'] != 'ending']
    total_orphans = len(orphans)
    hubs = [c for c in chapters if c['inbound_count'] > 5][:10]
    deadends = [c for c in chapters if c['outbound_count'] == 0 and c['inbound_count'] > 0][:10]

    # External URLs grouped by chapter
    external_by_chapter = {}
    for u in external_urls:
        key = '%s (%s)' % (u['source_title'], u['source'])
        if key not in external_by_chapter:
            external_by_chapter[key] = []
        external_by_chapter[key].append(u['url'])

    # Compute diff
    diff = compute_diff(last_run, all_files, inbound_count, outbound_targets, broken_links, orphans)

    # Build last-run snapshot
    last_run_data = {
        'timestamp': datetime.now().isoformat(),
        'sections': {},
        'totals': {
            'internal': total_internal, 'external': total_external,
            'broken': total_broken, 'orphans': total_orphans,
        },
    }
    for href in sorted(all_files.keys()):
        last_run_data['sections'][href] = {
            'inbound_count': inbound_count.get(href, 0),
            'outbound_targets': sorted(list(outbound_targets[href])),
            'broken_targets': sorted(list(set(b['target'] for b in broken_links if b['source'] == href))),
            'is_orphan': href in [o['href'] for o in orphans],
            'external_urls': [u['url'] for u in external_urls if u['source'] == href],
        }

    # Clear and rebuild chapter-map.json
    try:
        with open(MAP_PATH, 'r') as f:
            chapter_map = json.load(f)
        href_map = {}
        for entry in chapter_map:
            href_map[entry.get('target_file', '')] = entry
            entry['inbound_links'] = []
            entry['outbound_links'] = []
            entry['external_urls'] = []

        for link in internal_links:
            if link['source'] in href_map:
                src = href_map[link['source']]
                src['outbound_links'].append({'target_file': link['target'], 'title': link['target_title']})
            if link['target'] in href_map:
                tgt = href_map[link['target']]
                tgt['inbound_links'].append({'source_file': link['source'], 'title': link['source_title']})

        for u in external_urls:
            if u['source'] in href_map:
                href_map[u['source']]['external_urls'].append({'url': u['url']})

        with open(MAP_PATH, 'w') as f:
            json.dump(chapter_map, f, ensure_ascii=False, indent=2)
        print("Rebuilt chapter-map.json (replaced, not appended)")
    except Exception as e:
        print("Error updating chapter-map.json: %s" % str(e))

    # Save last-run snapshot
    try:
        with open(last_run_path, 'w') as f:
            json.dump(last_run_data, f, ensure_ascii=False, indent=2)
        print("Saved last-run snapshot to .cache/")
    except Exception as e:
        print("Error saving last-run: %s" % str(e))

    # Build dashboard data
    data_obj = {
        'total_files': total_files,
        'total_internal': total_internal,
        'total_external': total_external,
        'total_broken': total_broken,
        'total_orphans': total_orphans,
        'chapters': chapters,
        'internal_links': internal_links,
        'external_urls': external_urls,
        'external_by_chapter': external_by_chapter,
        'broken_links': broken_links,
        'hubs': hubs,
        'deadends': deadends,
        'orphans': orphans,
        'endings_set': sorted(list(endings_set)),
    }

    html = generate_dashboard(data_obj, graph_nodes, graph_links, diff)

    output_path = os.path.join(DASHBOARD_DIR, 'index.html')
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

    # Build category counts
    cat_counts = {}
    for c in chapters:
        cat = c['category']
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    print("Dashboard generated: %s" % output_path)
    print("=" * 60)
    print("MICROCOZM LINK REPORT")
    print("=" * 60)
    print()
    print("SECTIONS: %d scanned" % total_files)
    print()
    print("LINK STATISTICS:")
    print("  Internal links: %d" % total_internal)
    print("  External URLs:  %d" % total_external)
    print("  Broken links:   %d" % total_broken)
    print("  Orphan pages:   %d" % total_orphans)
    print()
    print("CATEGORY BREAKDOWN:")
    for cat in sorted(cat_counts.keys()):
        print("  %-12s %d" % (cat, cat_counts[cat]))
    print()
    if hubs:
        print("TOP HUBS (by inbound links):")
        for h in hubs[:5]:
            print("  %d inbound: %s" % (h['inbound_count'], h['title']))
        print()
    if deadends:
        print("DEAD ENDS (0 outbound, >0 inbound):")
        for d in deadends[:5]:
            print("  %d inbound: %s" % (d['inbound_count'], d['title']))
        print()
    if diff and diff['has_changes']:
        print("CHANGES SINCE LAST RUN:")
        if diff['gained_inbound']:
            for c in diff['gained_inbound'][:3]:
                print("  + %d inbound: %s" % (c['delta'], c['title']))
            if len(diff['gained_inbound']) > 3:
                print("  ... and %d more" % (len(diff['gained_inbound']) - 3))
        if diff['lost_inbound']:
            for c in diff['lost_inbound'][:3]:
                print("  - %d inbound: %s" % (abs(c['delta']), c['title']))
            if len(diff['lost_inbound']) > 3:
                print("  ... and %d more" % (len(diff['lost_inbound']) - 3))
        if diff['new_broken']:
            for b in diff['new_broken'][:3]:
                print("  ! broken: %s -> %s" % (b['source_title'], b['target']))
            if len(diff['new_broken']) > 3:
                print("  ... and %d more" % (len(diff['new_broken']) - 3))
        if diff['resolved_broken']:
            for b in diff['resolved_broken'][:3]:
                print("  fixed: %s -> %s" % (b['source_title'], b['target']))
            if len(diff['resolved_broken']) > 3:
                print("  ... and %d more" % (len(diff['resolved_broken']) - 3))
        if diff['new_orphans']:
            for o in diff['new_orphans'][:3]:
                print("  ? new orphan: %s" % o['title'])
        if diff['resolved_orphans']:
            for o in diff['resolved_orphans'][:3]:
                print("  orphan resolved: %s" % o['title'])
        print()
    elif diff:
        print("CHANGES: None since last run")
        print()
    else:
        print("CHANGES: First run - no baseline to compare")
        print()
    print("Open %s in browser to view full dashboard" % output_path)
    return 0

def compute_diff(last_run, all_files, inbound_count, outbound_targets, broken_links, orphans):
    if not last_run or 'sections' not in last_run:
        return None

    old = last_run.get('sections', {})

    gained_inbound = []
    lost_inbound = []
    outbound_changed = []
    new_broken = []
    resolved_broken = []
    new_orphans = []
    resolved_orphans = []

    current_broken_set = set()
    for b in broken_links:
        current_broken_set.add('%s->%s' % (b['source'], b['target']))

    for href in sorted(all_files.keys()):
        in_now = inbound_count.get(href, 0)
        out_now = sorted(list(outbound_targets[href]))
        is_orphan_now = href in [o['href'] for o in orphans]

        if href in old:
            s = old[href]
            in_old = s.get('inbound_count', 0)
            out_old = s.get('outbound_targets', [])
            was_orphan = s.get('is_orphan', False)

            if in_now != in_old:
                delta = in_now - in_old
                entry = {'href': href, 'title': all_files[href]['title'], 'old': in_old, 'new': in_now, 'delta': delta}
                if delta > 0:
                    gained_inbound.append(entry)
                else:
                    lost_inbound.append(entry)

            if set(out_now) != set(out_old):
                added = sorted(set(out_now) - set(out_old))
                removed = sorted(set(out_old) - set(out_now))
                outbound_changed.append({
                    'href': href, 'title': all_files[href]['title'],
                    'added': added, 'removed': removed,
                })

            if is_orphan_now and not was_orphan:
                new_orphans.append({'href': href, 'title': all_files[href]['title']})
            elif not is_orphan_now and was_orphan:
                resolved_orphans.append({'href': href, 'title': all_files[href]['title']})
        else:
            gained_inbound.append({'href': href, 'title': all_files[href]['title'], 'old': 0, 'new': in_now, 'delta': in_now})

    old_broken = set()
    for href, s_data in old.items():
        for bt in s_data.get('broken_targets', []):
            old_broken.add('%s->%s' % (href, bt))

    for bk in current_broken_set - old_broken:
        parts = bk.split('->')
        src, tgt = parts[0], parts[1]
        title = all_files[src]['title'] if src in all_files else src
        new_broken.append({'source': src, 'source_title': title, 'target': tgt})

    for bk in old_broken - current_broken_set:
        parts = bk.split('->')
        src, tgt = parts[0], parts[1]
        title = old.get(src, {}).get('title', src) if src in old else src
        resolved_broken.append({'source': src, 'source_title': title, 'target': tgt})

    gained_inbound.sort(key=lambda x: x['delta'], reverse=True)
    lost_inbound.sort(key=lambda x: x['delta'])
    outbound_changed.sort(key=lambda x: len(x['added']) + len(x['removed']), reverse=True)

    parts = []
    if gained_inbound:
        parts.append('%d sections gained inbound links' % len(gained_inbound))
    if lost_inbound:
        parts.append('%d sections lost inbound links' % len(lost_inbound))
    if new_broken:
        parts.append('%d new broken links' % len(new_broken))
    if resolved_broken:
        parts.append('%d broken links fixed' % len(resolved_broken))
    if new_orphans:
        parts.append('%d new orphans' % len(new_orphans))
    if resolved_orphans:
        parts.append('%d orphans resolved' % len(resolved_orphans))
    if not parts:
        parts.append('no changes')

    return {
        'summary': ', '.join(parts),
        'has_changes': len(parts) > 0 and parts != ['no changes'],
        'gained_inbound': gained_inbound,
        'lost_inbound': lost_inbound,
        'outbound_changed': outbound_changed,
        'new_broken': new_broken,
        'resolved_broken': resolved_broken,
        'new_orphans': new_orphans,
        'resolved_orphans': resolved_orphans,
    }

def generate_dashboard(data, nodes, links, diff):
    data_json = json.dumps(data, ensure_ascii=False)
    nodes_json = json.dumps(nodes, ensure_ascii=False)
    links_json = json.dumps(links, ensure_ascii=False)
    diff_json = json.dumps(diff, ensure_ascii=False) if diff else 'null'

    broken_count = data['total_broken']
    external_count = data['total_external']

    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Microcozm Link Report</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; color: #333; }
header { background: #2c3e50; color: white; padding: 20px; position: sticky; top: 0; z-index: 100; }
header h1 { font-size: 24px; margin-bottom: 10px; }
.stats { display: flex; gap: 20px; flex-wrap: wrap; }
.stat { background: rgba(255,255,255,0.1); padding: 8px 16px; border-radius: 4px; font-size: 14px; }
.stat strong { font-size: 20px; display: block; }
nav { background: #34495e; padding: 10px 20px; display: flex; gap: 10px; flex-wrap: wrap; }
nav button { background: transparent; color: white; border: 1px solid rgba(255,255,255,0.3); padding: 8px 16px; border-radius: 4px; cursor: pointer; font-size: 14px; }
nav button:hover, nav button.active { background: #4a90d9; border-color: #4a90d9; }
main { padding: 20px; max-width: 1400px; margin: 0 auto; }
.page { display: none; }
.page.active { display: block; }
table { width: 100%; border-collapse: collapse; background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
th { background: #2c3e50; color: white; padding: 12px; text-align: left; font-size: 13px; cursor: pointer; }
th:hover { background: #34495e; }
td { padding: 10px 12px; border-bottom: 1px solid #eee; font-size: 13px; }
tr:hover { background: #f8f9fa; }
tr.broken { background: #fff5f5; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }
.badge-green { background: #e8f5e9; color: #2e7d32; }
.badge-red { background: #ffebee; color: #c62828; }
.badge-orange { background: #fff3e0; color: #e65100; }
.badge-blue { background: #e3f2fd; color: #1565c0; }
.badge-gray { background: #f5f5f5; color: #616161; }
.badge-purple { background: #f3e5f5; color: #7b1fa2; }
#graph-container { width: 100%; height: 70vh; background: white; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); overflow: hidden; position: relative; }
.graph-controls { position: absolute; top: 10px; left: 10px; background: rgba(255,255,255,0.95); padding: 10px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.15); z-index: 10; }
.graph-controls label { font-size: 13px; display: block; margin-bottom: 5px; }
.graph-controls input[type="range"] { width: 200px; }
.node circle { stroke: #fff; stroke-width: 1.5px; cursor: pointer; }
.node text { font-size: 10px; pointer-events: none; }
.link { stroke: #999; stroke-opacity: 0.3; }
.search { padding: 10px 15px; border: 1px solid #ddd; border-radius: 4px; font-size: 14px; width: 300px; margin-bottom: 15px; }
.changes-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 15px; }
.change-card { background: white; padding: 15px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border-left: 4px solid #ddd; }
.change-card.gained { border-left-color: #4caf50; }
.change-card.lost { border-left-color: #f44336; }
.change-card.new-broken { border-left-color: #ff5722; }
.change-card.fixed-broken { border-left-color: #2e7d32; }
.change-card h4 { font-size: 22px; margin-bottom: 4px; }
.change-card p { color: #666; font-size: 13px; }
.expand-toggle { background: none; border: 1px solid #ddd; padding: 8px 16px; border-radius: 4px; cursor: pointer; font-size: 13px; color: #4a90d9; }
.expand-toggle:hover { background: #e3f2fd; }
.detail-section { margin-top: 15px; display: none; }
.detail-section.open { display: block; }
.ext-chapter { background: white; border-radius: 8px; margin-bottom: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); overflow: hidden; }
.ext-chapter h4 { background: #f8f9fa; padding: 10px 15px; font-size: 14px; border-bottom: 1px solid #eee; }
.ext-chapter ul { list-style: none; padding: 10px 15px; }
.ext-chapter li { padding: 4px 0; font-size: 13px; }
.ext-chapter a { color: #4a90d9; word-break: break-all; }
.cat-content { fill: #4a90d9; }
.cat-ending { fill: #ff9800; }
.cat-navigation { fill: #9c27b0; }
.cat-orphan { fill: #bdbdbd; }
.cat-deadend { fill: #795548; }
.legend { position: absolute; bottom: 10px; right: 10px; background: rgba(255,255,255,0.95); padding: 10px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.15); z-index: 10; font-size: 12px; }
.legend-item { display: flex; align-items: center; gap: 6px; margin-bottom: 4px; }
.legend-dot { width: 12px; height: 12px; border-radius: 50%; }
</style>
</head>
<body>
<header>
  <h1>Microcozm Link Report</h1>
  <div class="stats" id="stats-bar"></div>
</header>
<nav>
  <button class="active" onclick="showPage('overview')">Overview</button>
  <button onclick="showPage('changes')">Changes</button>
  <button onclick="showPage('chapters')">Chapters</button>
  <button onclick="showPage('graph')">Network Graph</button>
  <button onclick="showPage('broken')">Broken Links</button>
  <button onclick="showPage('external')">External URLs</button>
  <button onclick="showPage('orphans')">Orphan Pages</button>
</nav>
<main>
  <div class="page active" id="page-overview"><h2 style="margin-bottom:15px;">Overview</h2><div id="overview-content"></div></div>
  <div class="page" id="page-changes"><h2 style="margin-bottom:15px;">Changes Since Last Run</h2><div id="changes-content"></div></div>
  <div class="page" id="page-chapters">
    <h2 style="margin-bottom:15px;">All Chapters</h2>
    <input type="text" class="search" id="chapter-search" placeholder="Search chapters..." oninput="filterChapters()">
    <table><thead><tr><th>Title</th><th>File</th><th>Size</th><th>Inbound</th><th>Outbound</th><th>Preview</th></tr></thead><tbody id="chapters-body"></tbody></table>
  </div>
  <div class="page" id="page-graph">
    <h2 style="margin-bottom:15px;">Network Graph</h2>
    <p style="margin-bottom:10px;color:#666;font-size:13px;">Drag nodes to rearrange. Scroll to zoom. Use the slider to filter by inbound links.</p>
    <div id="graph-container">
      <div class="graph-controls">
        <label>Min inbound links: <strong id="degree-val">0</strong></label>
        <input type="range" id="degree-slider" min="0" max="0" value="0">
      </div>
      <div class="legend" id="graph-legend"></div>
    </div>
  </div>
  <div class="page" id="page-broken"><h2 style="margin-bottom:15px;">Broken Links (BROKEN_COUNT)</h2><table><thead><tr><th>Source</th><th>File</th><th>Broken Target</th></tr></thead><tbody id="broken-body"></tbody></table></div>
  <div class="page" id="page-external"><h2 style="margin-bottom:15px;">External URLs (EXTERNAL_COUNT)</h2><div id="external-grouped"></div></div>
  <div class="page" id="page-orphans"><h2 style="margin-bottom:15px;">Orphan Pages (0 inbound, not endings)</h2><table><thead><tr><th>Title</th><th>File</th><th>Outbound</th></tr></thead><tbody id="orphans-body"></tbody></table></div>
</main>
<script src="https://d3js.org/d3.v7.min.js"></script>
<script>
var DATA = __DATA__;
var NODES = __NODES__;
var LINKS = __LINKS__;
var DIFF = __DIFF__;

function showPage(id) {
  document.querySelectorAll('.page').forEach(function(p) { p.classList.remove('active'); });
  document.querySelectorAll('nav button').forEach(function(b) { b.classList.remove('active'); });
  document.getElementById('page-' + id).classList.add('active');
  event.target.classList.add('active');
  if (id === 'graph' && !window.graphInitialized) { initGraph(); window.graphInitialized = true; }
}

function renderStats() {
  document.getElementById('stats-bar').innerHTML =
    '<div class="stat"><strong>' + DATA.total_files + '</strong>Sections</div>' +
    '<div class="stat"><strong>' + DATA.total_internal + '</strong>Internal Links</div>' +
    '<div class="stat"><strong>' + DATA.total_external + '</strong>External URLs</div>' +
    '<div class="stat"><strong style="color:' + (DATA.total_broken > 0 ? '#ff6b6b' : '#51cf66') + '">' + DATA.total_broken + '</strong>Broken Links</div>' +
    '<div class="stat"><strong>' + DATA.total_orphans + '</strong>Orphans</div>';
}

function renderChanges() {
  var el = document.getElementById('changes-content');
  if (!DIFF || !DIFF.has_changes) {
    el.innerHTML = DIFF ? '<div style="background:#e8f5e9;padding:20px;border-radius:8px;text-align:center;"><h3 style="color:#2e7d32;">No changes since last run</h3><p style="color:#666;margin-top:5px;">Everything is up to date.</p></div>' : '<div style="background:#fff3e0;padding:20px;border-radius:8px;text-align:center;"><h3 style="color:#e65100;">No previous run to compare</h3><p style="color:#666;margin-top:5px;">Run the plugin again to establish a baseline.</p></div>';
    return;
  }
  var html = '<div class="changes-summary">';
  if (DIFF.gained_inbound.length) {
    html += '<div class="change-card gained"><h4 style="color:#4caf50;">+' + DIFF.gained_inbound.length + '</h4><p>sections gained inbound links</p></div>';
  }
  if (DIFF.lost_inbound.length) {
    html += '<div class="change-card lost"><h4 style="color:#f44336;">-' + DIFF.lost_inbound.length + '</h4><p>sections lost inbound links</p></div>';
  }
  if (DIFF.new_broken.length) {
    html += '<div class="change-card new-broken"><h4 style="color:#ff5722;">' + DIFF.new_broken.length + '</h4><p>new broken links</p></div>';
  }
  if (DIFF.resolved_broken.length) {
    html += '<div class="change-card fixed-broken"><h4 style="color:#2e7d32;">' + DIFF.resolved_broken.length + '</h4><p>broken links fixed</p></div>';
  }
  if (DIFF.new_orphans.length) {
    html += '<div class="change-card" style="border-left-color:#ff9800;"><h4 style="color:#ff9800;">' + DIFF.new_orphans.length + '</h4><p>new orphans</p></div>';
  }
  if (DIFF.resolved_orphans.length) {
    html += '<div class="change-card" style="border-left-color:#2e7d32;"><h4 style="color:#2e7d32;">' + DIFF.resolved_orphans.length + '</h4><p>orphans resolved</p></div>';
  }
  html += '</div>';

  if (DIFF.gained_inbound.length || DIFF.lost_inbound.length || DIFF.outbound_changed.length || DIFF.new_broken.length || DIFF.resolved_broken.length) {
    html += '<button class="expand-toggle" onclick="toggleDetail(\\'diff-details\\')">Show details</button>';;
    html += '<div id="diff-details" class="detail-section"><table><thead><tr><th>Change</th><th>Section</th><th>Details</th></tr></thead><tbody>';

    DIFF.gained_inbound.forEach(function(c) {
      html += '<tr><td><span class="badge badge-green">&#x25B2; Inbound +' + c.delta + '</span></td><td>' + c.title + '</td><td style="color:#666;font-size:12px;">' + c.href + ' (' + c.old + ' &rarr; ' + c.new + ')</td></tr>';
    });
    DIFF.lost_inbound.forEach(function(c) {
      html += '<tr><td><span class="badge badge-red">&#x25BC; Inbound ' + c.delta + '</span></td><td>' + c.title + '</td><td style="color:#666;font-size:12px;">' + c.href + ' (' + c.old + ' &rarr; ' + c.new + ')</td></tr>';
    });
    DIFF.outbound_changed.forEach(function(c) {
      var d = '';
      if (c.added.length) d += '<span style="color:#2e7d32;">+' + c.added.join(', ') + '</span> ';
      if (c.removed.length) d += '<span style="color:#c62828;">-' + c.removed.join(', ') + '</span>';
      html += '<tr><td><span class="badge badge-orange">&#x2194; Outbound</span></td><td>' + c.title + '</td><td style="font-size:12px;">' + d + '</td></tr>';
    });
    DIFF.new_broken.forEach(function(c) {
      html += '<tr class="broken"><td><span class="badge badge-red">&#x2717; New broken</span></td><td>' + c.source_title + '</td><td style="color:#c62828;font-size:12px;">' + c.target + '</td></tr>';
    });
    DIFF.resolved_broken.forEach(function(c) {
      html += '<tr><td><span class="badge badge-green">&#x2713; Fixed</span></td><td>' + c.source_title + '</td><td style="color:#2e7d32;font-size:12px;">' + c.target + '</td></tr>';
    });
    html += '</tbody></table></div>';
  }
  el.innerHTML = html;
}

function toggleDetail(id) {
  document.getElementById(id).classList.toggle('open');
}

function renderChapters() {
  document.getElementById('chapters-body').innerHTML = DATA.chapters.map(function(c) {
    var badge = '';
    if (c.category === 'navigation') badge = ' <span class="badge badge-purple">nav</span>';
    else if (c.category === 'ending') badge = ' <span class="badge badge-orange">ending</span>';
    else if (c.category === 'orphan') badge = ' <span class="badge badge-gray">orphan</span>';
    else if (c.category === 'deadend') badge = ' <span class="badge badge-red">dead end</span>';
    else if (c.inbound_count > 10) badge = ' <span class="badge badge-green">hub</span>';
    return '<tr><td><strong>' + c.title + '</strong>' + badge + '</td><td style="color:#666;font-size:12px;">' + c.href + '</td><td>' + c.size_kb + ' KB</td><td><span class="badge badge-blue">' + c.inbound_count + '</span></td><td><span class="badge badge-orange">' + c.outbound_count + '</span></td><td style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#888;font-size:12px;">' + c.preview + '</td></tr>';
  }).join('');
}

function renderBroken() {
  var body = document.getElementById('broken-body');
  body.innerHTML = DATA.broken_links.length === 0 ?
    '<tr><td colspan="3" style="text-align:center;color:#2e7d32;">No broken links!</td></tr>' :
    DATA.broken_links.map(function(l) {
      return '<tr class="broken"><td>' + l.source_title + '</td><td style="color:#666;font-size:12px;">' + l.source + '</td><td style="color:#c62828;">' + l.target + '</td></tr>';
    }).join('');
}

function renderExternal() {
  var el = document.getElementById('external-grouped');
  var keys = Object.keys(DATA.external_by_chapter);
  if (keys.length === 0) {
    el.innerHTML = '<p style="text-align:center;color:#2e7d32;padding:20px;">No external URLs.</p>';
    return;
  }
  el.innerHTML = keys.map(function(k) {
    return '<div class="ext-chapter"><h4>' + k + '</h4><ul>' + DATA.external_by_chapter[k].map(function(u) { return '<li><a href="' + u + '" target="_blank">' + u + '</a></li>'; }).join('') + '</ul></div>';
  }).join('');
}

function renderOrphans() {
  var body = document.getElementById('orphans-body');
  var orphans = DATA.orphans;
  body.innerHTML = orphans.length === 0 ?
    '<tr><td colspan="3" style="text-align:center;color:#2e7d32;">No orphan pages!</td></tr>' :
    orphans.map(function(c) {
      return '<tr><td>' + c.title + '</td><td style="color:#666;font-size:12px;">' + c.href + '</td><td>' + c.outbound_count + '</td></tr>';
    }).join('');
}

function renderOverview() {
  var hubs = DATA.chapters.filter(function(c) { return c.inbound_count > 5; }).sort(function(a,b) { return b.inbound_count - a.inbound_count; }).slice(0, 10);
  var deadends = DATA.chapters.filter(function(c) { return c.outbound_count === 0 && c.inbound_count > 0; }).slice(0, 10);
  var endings = DATA.chapters.filter(function(c) { return c.category === 'ending'; });

  var hubsHtml = hubs.map(function(c) {
    return '<li style="padding:5px 0;border-bottom:1px solid #eee;"><span class="badge badge-blue">' + c.inbound_count + ' in</span> <strong>' + c.title + '</strong> <span style="color:#666;font-size:12px;">(' + c.href + ')</span></li>';
  }).join('');

  var deadendsHtml = deadends.map(function(c) {
    return '<li style="padding:5px 0;border-bottom:1px solid #eee;"><span class="badge badge-red">end</span> <strong>' + c.title + '</strong> <span style="color:#666;font-size:12px;">(' + c.href + ')</span></li>';
  }).join('');

  var endingsHtml = endings.map(function(c) {
    return '<li style="padding:5px 0;border-bottom:1px solid #eee;"><span class="badge badge-orange">ending</span> <strong>' + c.title + '</strong> <span style="color:#666;font-size:12px;">(' + c.href + ')</span></li>';
  }).join('');

  var brokenColor = DATA.total_broken > 0 ? '#c62828' : '#2e7d32';
  var changeHtml = '';
  if (DIFF) {
    changeHtml = '<div style="background:' + (DIFF.has_changes ? '#fff3e0' : '#e8f5e9') + ';padding:15px;border-radius:8px;margin-bottom:20px;">' +
      '<h3 style="color:' + (DIFF.has_changes ? '#e65100' : '#2e7d32') + ';">Changes: ' + DIFF.summary + '</h3>' +
      '<p style="color:#666;font-size:13px;">Click the Changes tab for details.</p></div>';
  }

  document.getElementById('overview-content').innerHTML = changeHtml +
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:15px;margin-bottom:20px;">' +
    '<div style="background:white;padding:20px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);"><h3 style="color:#2c3e50;">' + DATA.total_files + '</h3><p style="color:#666;">Total Sections</p></div>' +
    '<div style="background:white;padding:20px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);"><h3 style="color:#4a90d9;">' + DATA.total_internal + '</h3><p style="color:#666;">Internal Links</p></div>' +
    '<div style="background:white;padding:20px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);"><h3 style="color:' + brokenColor + ';">' + DATA.total_broken + '</h3><p style="color:#666;">Broken Links</p></div>' +
    '<div style="background:white;padding:20px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1);"><h3 style="color:#e65100;">' + DATA.total_orphans + '</h3><p style="color:#666;">Orphan Pages</p></div>' +
    '</div>' +
    '<h3>Top Hubs</h3><ul style="list-style:none;margin:10px 0;">' + hubsHtml + '</ul>' +
    '<h3 style="margin-top:15px;">Dead Ends</h3><ul style="list-style:none;margin:10px 0;">' + deadendsHtml + '</ul>' +
    (endingsHtml ? '<h3 style="margin-top:15px;">Marked Endings</h3><ul style="list-style:none;margin:10px 0;">' + endingsHtml + '</ul>' : '');
}

function filterChapters() {
  var q = document.getElementById('chapter-search').value.toLowerCase();
  var rows = document.querySelectorAll('#chapters-body tr');
  rows.forEach(function(r) {
    r.style.display = r.textContent.toLowerCase().indexOf(q) !== -1 ? '' : 'none';
  });
}

function initGraph() {
  var container = document.getElementById('graph-container');
  var width = container.clientWidth;
  var height = container.clientHeight;

  var svg = d3.select('#graph-container').append('svg')
    .attr('width', width).attr('height', height)
    .call(d3.zoom().on('zoom', function(e) { g.attr('transform', e.transform); }));

  var g = svg.append('g');

  var maxInbound = d3.max(NODES, function(d) { return d.inbound; }) || 1;
  var slider = document.getElementById('degree-slider');
  slider.max = maxInbound;
  slider.addEventListener('input', function() {
    document.getElementById('degree-val').textContent = this.value;
    updateGraphVisibility(parseInt(this.value));
  });

  var simulation = d3.forceSimulation(NODES)
    .force('link', d3.forceLink(LINKS).distance(50))
    .force('charge', d3.forceManyBody().strength(-100))
    .force('center', d3.forceCenter(width / 2, height / 2))
    .force('collision', d3.forceCollide().radius(20));

  var link = g.append('g').selectAll('line').data(LINKS).join('line').attr('class', 'link');

  var node = g.append('g').selectAll('g').data(NODES).join('g').attr('class', 'node')
    .call(d3.drag()
      .on('start', function(e, d) { if (!e.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
      .on('drag', function(e, d) { d.fx = e.x; d.fy = e.y; })
      .on('end', function(e, d) { if (!e.active) simulation.alphaTarget(0); d.fx = null; d.fy = null; }));

  var radius = d3.scaleSqrt().domain([0, maxInbound]).range([5, 25]);

  var catColors = { 'content': '#4a90d9', 'ending': '#ff9800', 'navigation': '#9c27b0', 'orphan': '#bdbdbd', 'deadend': '#795548' };

  node.append('circle')
    .attr('r', function(d) { return radius(d.inbound); })
    .attr('fill', function(d) { return catColors[d.category] || '#4a90d9'; });

  node.append('text')
    .attr('dx', function(d) { return radius(d.inbound) + 5; })
    .attr('dy', 4)
    .text(function(d) { return d.title.length > 20 ? d.title.slice(0, 20) + '...' : d.title; });

  node.on('click', function(e, d) {
    alert(d.title + '\\nCategory: ' + d.category + '\\nInbound: ' + d.inbound + ' | Outbound: ' + d.outbound + '\\nFile: ' + d.id);
  });

  simulation.on('tick', function() {
    link.attr('x1', function(d) { return d.source.x; })
        .attr('y1', function(d) { return d.source.y; })
        .attr('x2', function(d) { return d.target.x; })
        .attr('y2', function(d) { return d.target.y; });
    node.attr('transform', function(d) { return 'translate(' + d.x + ',' + d.y + ')'; });
  });

  var legendHtml = '';
  Object.keys(catColors).forEach(function(cat) {
    var label = cat.charAt(0).toUpperCase() + cat.slice(1);
    legendHtml += '<div class="legend-item"><div class="legend-dot" style="background:' + catColors[cat] + ';"></div>' + label + '</div>';
  });
  document.getElementById('graph-legend').innerHTML = legendHtml;

  function updateGraphVisibility(threshold) {
    node.style('opacity', function(d) { return d.inbound >= threshold ? 1 : 0.1; });
    link.style('opacity', function(d) {
      var srcVisible = d.source.inbound >= threshold;
      var tgtVisible = d.target.inbound >= threshold;
      return (srcVisible && tgtVisible) ? 0.3 : 0.02;
    });
  }
}

renderStats();
renderChanges();
renderChapters();
renderBroken();
renderExternal();
renderOrphans();
renderOverview();
</script>
</body>
</html>""".replace('BROKEN_COUNT', str(broken_count)).replace('EXTERNAL_COUNT', str(external_count)).replace('__DATA__', data_json).replace('__NODES__', nodes_json).replace('__LINKS__', links_json).replace('__DIFF__', diff_json)
