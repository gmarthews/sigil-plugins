#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import unicode_literals, division, absolute_import, print_function

import os
import sys


def run(bk):
    mode = select_mode()
    if mode is None:
        return 0

    if mode == 1:
        import dashboard
        return dashboard.run(bk)
    elif mode == 2:
        import suggest_current
        return suggest_current.run(bk)
    elif mode == 3:
        import suggest_all
        return suggest_all.run(bk)
    elif mode == 4:
        import apply_mode
        return apply_mode.run(bk)
    else:
        print("Unknown mode: %s (using default: Dashboard)" % mode)
        import dashboard
        return dashboard.run(bk)


def select_mode():
    """Show Qt dialog to select plugin mode. Returns int 1-4 or None."""
    try:
        from plugin_utils import get_qt_modules
        QtWidgets, _, _ = get_qt_modules()
    except ImportError:
        print("Qt not available — falling back to environment variable.")
        mode = os.environ.get('LINKREPORT_MODE', '1').strip()
        try:
            return int(mode)
        except ValueError:
            return 1

    # Must create or get existing QApplication before any widgets
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)

    items = [
        "1. Generate Dashboard",
        "2. Scan a single page (dry run → JSON)",
        "3. Scan All Pages (dry run → JSON)",
        "4. Apply Suggestions (from JSON)",
    ]

    item, ok = QtWidgets.QInputDialog.getItem(
        None,
        "LinkReport — Choose Mode",
        "Select plugin mode:",
        items,
        0,
        False,
    )

    if not ok:
        return None

    return int(item[0])
