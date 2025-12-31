#!/usr/bin/env python
"""Wrapper script to run weread-exporter with proper library paths on macOS."""
import os
import sys

# Set library path for macOS Homebrew libraries before importing weasyprint
os.environ['DYLD_FALLBACK_LIBRARY_PATH'] = '/opt/homebrew/lib'

if __name__ == '__main__':
    from weread_exporter.__main__ import main
    main()
