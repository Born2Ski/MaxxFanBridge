#!/bin/sh
# Builds gui-plugin/MaxxFanBridge.json: the gui-v2 plugin with the MaxxFan card for the switch
# pane, from the QML and icons in gui-plugin/MaxxFanBridge/. Commit the result: the Pi needs no
# compiler, the package's setup script only copies it into /data/apps.
#
#   tools/make-plugin.sh
#
# Uses gui-v2's own plugin compiler (pinned below) and Qt's rcc, lupdate and lrelease from
# PySide6, all inside .build/ (a Python environment in .build/qtvenv; nothing is installed
# elsewhere). Run tests/test_plugin.py after changing the QML.
set -e
cd "$(dirname "$0")/.."
GUIV2=v1.4.6           # the gui-v2 release that added switch-pane cards for plugins
PYSIDE=6.8.1
root=$PWD
build=$root/.build/plugin
venv=$root/.build/qtvenv

if [ ! -x "$venv/bin/python" ]; then
    python3 -m venv "$venv"
    PIP_CACHE_DIR="$root/.build/pip-cache" "$venv/bin/pip" install -q --no-cache-dir "PySide6-Essentials==$PYSIDE"
fi
qt=$("$venv/bin/python" -c 'import os, PySide6; print(os.path.dirname(PySide6.__file__))')

# Two builds of the same QML, as gui-v2 changed its rules for plugins after 1.4.6:
#   MaxxFanBridge.json             gui-v2 1.4.6 (Venus OS 3.90 beta 19): a name without a dot
#   MaxxFanBridge.Ventilatie.json  gui-v2 1.4.7 and later: <AppId>.<Name>, from gui-v2 1.4.8's compiler
# Each gui-v2 refuses the build whose name it does not accept, with a warning, so the package's
# setup installs only the one it accepts (venus/dbus-maxxfan-bridge/pluginbuild.py). gui-v2 1.4.8
# only loads plugins that Victron's app manager installed: with a LICENSE file here, the second
# build is also packed into gui-plugin/MaxxFanBridge.gxa for it.
NEWGUIV2=v1.4.8
for v in $GUIV2 $NEWGUIV2; do
    mkdir -p "$build/compiler-$v"
    files="gui-v2-plugin-compiler.py guiplugins-api.json"
    [ "$v" = "$NEWGUIV2" ] && files="$files guipluginsapi.py moduledependencies.py gui-v2-gxa-builder.py"
    for f in $files; do
        [ -f "$build/compiler-$v/$f" ] || curl -sSfL -o "$build/compiler-$v/$f" \
            "https://raw.githubusercontent.com/victronenergy/gui-v2/$v/tools/$f"
    done
done

version=$(sed 's/^v//' version)
integrations="--settings MaxxFanBridge_Settings.qml --card MaxxFanBridge_Card.qml 2 --navigation MaxxFanBridge_Ventilatie.qml icon_fan.svg Ventilatie BeforeLevels"

# The compiler packs every file in the folder it runs in, and writes its work files there.
rm -rf "$build/MaxxFanBridge"
cp -R gui-plugin/MaxxFanBridge "$build/"
(
    cd "$build/MaxxFanBridge"
    PATH="$qt/Qt/libexec:$qt:$PATH" "$venv/bin/python" "$build/compiler-$GUIV2/gui-v2-plugin-compiler.py" \
        --name MaxxFanBridge --version "$version" --min-required-version "$GUIV2" $integrations
)
cp "$build/MaxxFanBridge/MaxxFanBridge.json" gui-plugin/MaxxFanBridge.json

rm -rf "$build/MaxxFanBridge"
cp -R gui-plugin/MaxxFanBridge "$build/"
(
    cd "$build/MaxxFanBridge"
    PATH="$qt/Qt/libexec:$qt:$PATH" "$venv/bin/python" "$build/compiler-$NEWGUIV2/gui-v2-plugin-compiler.py" \
        --appid MaxxFanBridge --pluginname Ventilatie --plugintitle MaxxFan \
        --version "$version" --min-required-version v1.4.7 $integrations
)
cp "$build/MaxxFanBridge/MaxxFanBridge.Ventilatie.json" gui-plugin/MaxxFanBridge.Ventilatie.json

if [ -s LICENSE ]; then
    "$venv/bin/python" "$build/compiler-$NEWGUIV2/gui-v2-gxa-builder.py" --appid MaxxFanBridge \
        --appname "MaxxFan Bridge" --version "$version" --min-venus-os v3.90 \
        --ui-plugin gui-plugin/MaxxFanBridge.Ventilatie.json --license LICENSE \
        --output gui-plugin/MaxxFanBridge.gxa
else
    echo "no LICENSE file: gui-plugin/MaxxFanBridge.gxa (for gui-v2 1.4.8 and later) not built"
fi

# What it was built from, so tests/test_package.py notices a QML change without a rebuild.
(cd gui-plugin/MaxxFanBridge && shasum -a 256 $(ls | sort)) > gui-plugin/MaxxFanBridge.sources
echo "built gui-plugin/MaxxFanBridge.json (gui-v2 $GUIV2) and MaxxFanBridge.Ventilatie.json (gui-v2 1.4.7 and later), plugin version $version"
