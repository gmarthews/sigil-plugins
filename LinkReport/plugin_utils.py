#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared Qt utilities for Sigil plugin dialogs."""
from __future__ import unicode_literals, division, absolute_import, print_function

import os
import sys

e = os.environ.get('SIGIL_QT_RUNTIME_VERSION', '5.10.0')
SIGIL_QT_MAJOR_VERSION = tuple(map(int, (e.split("."))))[0]


def get_qt_modules():
    """Return (QtWidgets, QtGui, QtCore) from available Qt binding."""
    try:
        from PySide6 import QtWidgets, QtGui, QtCore
        return QtWidgets, QtGui, QtCore
    except ImportError:
        pass
    try:
        from PyQt6 import QtWidgets, QtGui, QtCore
        return QtWidgets, QtGui, QtCore
    except ImportError:
        pass
    try:
        from PyQt5 import QtWidgets, QtGui, QtCore
        return QtWidgets, QtGui, QtCore
    except ImportError:
        pass
    raise ImportError("No Qt bindings found (tried PySide6, PyQt6, PyQt5)")


def get_app():
    """Create a temporary QApplication instance. Must be called before creating any widgets."""
    QtWidgets, _, _ = get_qt_modules()
    app = QtWidgets.QApplication(sys.argv)
    return app
