#!/usr/bin/env python3
"""Builds docs/gui-mockup/ventilatie-mockup.html, the layout of the Ventilatie page to look at in a
browser, from ventilatie-mockup.template.html and the plugin's own icons (gui-plugin/MaxxFanBridge).

    python3 tools/make-mockup.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = os.path.join(ROOT, "gui-plugin", "MaxxFanBridge")
MOCKUP = os.path.join(ROOT, "docs", "gui-mockup")


def build():
    icons = {}
    for name in sorted(os.listdir(ICONS)):
        if name.startswith("icon_") and name.endswith(".svg"):
            with open(os.path.join(ICONS, name), encoding="utf-8") as f:
                # single-colour icons: drawn in the colour of the text around them, as PluginIconImage tints them
                icons[name[5:-4]] = f.read().strip().replace("#000", "currentColor")
    with open(os.path.join(MOCKUP, "ventilatie-mockup.template.html"), encoding="utf-8") as f:
        page = f.read()
    marker = "/*@ICONS@*/null"
    assert page.count(marker) == 1, "the template lost its icon marker"
    return page.replace(marker, json.dumps(icons))


if __name__ == "__main__":
    with open(os.path.join(MOCKUP, "ventilatie-mockup.html"), "w", encoding="utf-8") as f:
        f.write(build())
    print("built docs/gui-mockup/ventilatie-mockup.html")
