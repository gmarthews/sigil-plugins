#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import unicode_literals, division, absolute_import, print_function

import sys
import os
import datetime

def run(bk):
    """Log diagnostic info from Sigil plugin API."""
    try:
        log_file = '/tmp/sigil_plugin_log.txt'
        with open(log_file, 'a') as f:
            f.write('\n' + '=' * 50 + '\n')
            f.write('error-logger run at: %s\n' % str(datetime.datetime.now()))
            f.write('Launcher version: %s\n' % str(bk.launcher_version()))

            # Check epub version
            epubversion = "2.0"
            if bk.launcher_version() >= 20160102:
                epubversion = bk.epub_version()
            f.write('EPUB version: %s\n' % epubversion)

            # Test text_iter
            f.write('\n--- text_iter ---\n')
            try:
                for (id, href) in bk.text_iter():
                    f.write('text: %s %s\n' % (id, href))
                f.write('text_iter: SUCCESS\n')
            except Exception as e:
                f.write('text_iter FAILED: %s\n' % str(e))

            # Test manifest_iter
            f.write('\n--- manifest_iter ---\n')
            try:
                for (id, href, mime) in bk.manifest_iter():
                    f.write('manifest: %s %s %s\n' % (id, href, mime))
                f.write('manifest_iter: SUCCESS\n')
            except Exception as e:
                f.write('manifest_iter FAILED: %s\n' % str(e))

            # Test spine_iter
            f.write('\n--- spine_iter ---\n')
            try:
                for (id, linear, href) in bk.spine_iter():
                    f.write('spine: %s %s %s\n' % (id, linear, href))
                f.write('spine_iter: SUCCESS\n')
            except Exception as e:
                f.write('spine_iter FAILED: %s\n' % str(e))

            # Test reading a file
            f.write('\n--- readfile test ---\n')
            try:
                for (id, href) in bk.text_iter():
                    stuff = bk.readfile(id)
                    f.write('readfile(%s): %d bytes\n' % (id, len(stuff)))
                    break
                f.write('readfile: SUCCESS\n')
            except Exception as e:
                f.write('readfile FAILED: %s\n' % str(e))

            f.write('\n' + '=' * 50 + '\n')

        print('error-logger: Log written to /tmp/sigil_plugin_log.txt')
        return 0

    except Exception as e:
        try:
            with open('/tmp/sigil_plugin_log.txt', 'a') as f:
                f.write('ERROR in plugin: %s\n' % str(e))
        except:
            pass
        print('error-logger ERROR: ' + str(e))
        return 1
