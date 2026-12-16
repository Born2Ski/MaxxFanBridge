"""Which builds of the gui-v2 plugin this device's gui-v2 accepts, for the package's setup.

The plugin ships in two builds because gui-v2 changed its rule for plugin names after 1.4.6:
1.4.6 accepts only a name without a dot (MaxxFanBridge.json), 1.4.7 requires <AppId>.<Name>
(MaxxFanBridge.Ventilatie.json). Both read every plugin in /data/apps and write a warning
about the one they refuse, so setup installs only the build this gui-v2 accepts. gui-v2 1.4.8
and later do not read /data/apps at all: they take the app file from Victron's app manager.

gui-v2 has no version file to read. Its program holds the message of its own name rule (Qt
keeps such texts as UTF-16), which tells the rule. When no file in the folder holds exactly
one of the two messages, every build is printed: then each gui-v2 skips the one it refuses,
as before.

    python3 pluginbuild.py /opt/victronenergy/gui-v2 MaxxFanBridge.json MaxxFanBridge.Ventilatie.json

Prints the builds to install, one per line, as given.
"""
import json
import os
import re
import sys

GUI_DIR = "/opt/victronenergy/gui-v2"
# The messages of the two rules, as gui-v2's GuiPluginLoader::checkPluginName() words them,
# and the rules themselves.
RULES = {
    "plain": ("contain only letters, digits and underscores, and be at most 64 characters",
              re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")),  # 1.4.6
    "dotted": ("plugin name must be <AppId>.<PluginName>",
               re.compile(r"[A-Za-z][A-Za-z0-9]{0,31}\.[A-Za-z][A-Za-z0-9]{0,31}\Z")),  # 1.4.7, 1.4.8
}
CHUNK = 1 << 22


def rules_in(path):
    """The rules whose message this file holds."""
    markers = {rule: message.encode("utf-16-le") for rule, (message, _re) in RULES.items()}
    keep = max(len(m) for m in markers.values())
    found, tail = set(), b""
    try:
        with open(path, "rb") as f:
            while len(found) < len(markers):
                block = f.read(CHUNK)
                if not block:
                    break
                data = tail + block
                found.update(rule for rule, m in markers.items() if m in data)
                tail = data[-keep:]
    except OSError:
        pass
    return found


def gui_rule(gui_dir=GUI_DIR):
    """'plain' or 'dotted': the name rule of the gui-v2 in gui_dir; None if it cannot be told."""
    found = set()
    try:
        names = sorted(os.listdir(gui_dir))
    except OSError:
        return None
    for name in names:
        path = os.path.join(gui_dir, name)
        if os.path.isfile(path) and not os.path.islink(path):
            found |= rules_in(path)
    return found.pop() if len(found) == 1 else None


def plugin_name(build):
    try:
        with open(build) as f:
            return json.load(f).get("name", "")
    except (OSError, ValueError, AttributeError):
        return ""


def builds_for(rule, builds):
    """The builds whose plugin name the rule accepts; every build when the rule is not known
    or would accept none of them."""
    if rule is None:
        return list(builds)
    accepted = [b for b in builds if RULES[rule][1].match(plugin_name(b))]
    return accepted or list(builds)


def main(argv):
    if len(argv) < 3:
        sys.stderr.write(__doc__)
        return 2
    for build in builds_for(gui_rule(argv[1]), argv[2:]):
        print(build)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
