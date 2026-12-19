"""Desktop test of the gui-v2 plugin (gui-plugin/MaxxFanBridge: the switch-pane card and the
Ventilatie page in the bottom bar) against the real driver.

gui-v2 itself cannot run here. The plugin's QML runs in Qt 6 (PySide6), offscreen, with
stand-ins for the Victron.GuiPlugins types (tests/plugin_stubs) that follow gui-v2's documented
behaviour (.github/gui-plugins.md at v1.4.6). Their data comes from the driver's own services
(the stand-in D-Bus of test_driver), so a tap on the card goes through the driver exactly as a
touch on a switch-pane card does. It also saves screenshots in .build/test-tmp/plugin-*.png.

    python3 tests/test_plugin.py

Needs PySide6. Without it, the test uses .build/qtvenv (tools/make-plugin.sh sets that up), or
says it is skipped.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENV_PYTHON = os.path.join(ROOT, ".build", "qtvenv", "bin", "python")
# mutation_check.py points this at a copy of the plugin with a planted bug.
PLUGIN = os.environ.get("MAXXFAN_PLUGIN_DIR", os.path.join(ROOT, "gui-plugin", "MaxxFanBridge"))
STUBS = os.path.join(ROOT, "tests", "plugin_stubs")
sys.path.insert(0, os.path.join(ROOT, "tests"))
import plugin_api  # noqa: E402

plugin_api.check_api_use(PLUGIN)

try:
    import PySide6  # noqa: F401
except ImportError:
    if os.path.exists(VENV_PYTHON) and os.path.realpath(sys.prefix) != os.path.realpath(os.path.dirname(os.path.dirname(VENV_PYTHON))):
        os.execv(VENV_PYTHON, [VENV_PYTHON] + sys.argv)
    print("plugin: API check passed; the rest skipped (no PySide6; run tools/make-plugin.sh once to set it up)")
    sys.exit(0)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QMetaObject, QObject, QPointF, Qt, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickView, QQuickWindow, QSGRendererInterface  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_presets as tp  # noqa: E402

d = tp.d
SHOTS = os.path.join(ROOT, ".build", "test-tmp")
OUT = "/SwitchableOutput/"


def plain(value):
    """A JavaScript value from QML as plain Python (lists, dicts, numbers, text)."""
    return value.toVariant() if hasattr(value, "toVariant") else value


class FakeBus(QObject):
    """What a PluginDataItem and a PluginDeviceModel see: the driver's services, by uid
    ("dbus/<service name><path>"). Writes go through the service as gui-v2's do."""

    changed = Signal(str)
    devicesChanged = Signal()

    def __init__(self, services):
        super().__init__()
        self.services = {"dbus/" + svc.name: svc for svc in services}
        self.writes, self.pages, self.seen = [], [], set()

    def _find(self, uid):
        for base, svc in self.services.items():
            if uid.startswith(base + "/") and uid[len(base):] in svc.paths:
                return svc, uid[len(base):]
        return None, None

    @Slot(str, result=bool)
    def has(self, uid):
        self.seen.add(uid)
        svc, path = self._find(uid)
        return svc is not None and svc.paths[path] is not None

    @Slot(str, result="QVariant")
    def value(self, uid):
        svc, path = self._find(uid)
        return svc.paths[path] if svc else None

    @Slot(str, "QVariant")
    def write(self, uid, value):
        svc, path = self._find(uid)
        value = plain(value)
        accepted = svc.gui_write(path, value) if svc else False
        self.writes.append((uid, value, accepted))
        self.refresh()

    @Slot("QVariant", "QVariant", result="QVariant")
    def devices(self, service_types, required_paths):
        found = []
        service_types, required_paths = plain(service_types), plain(required_paths)
        for base, svc in self.services.items():
            service_type = svc.name.split(".")[2]
            if service_types and service_type not in service_types:
                continue
            if all(self.has(base + "/" + p.lstrip("/")) for p in required_paths or []):
                found.append({"serviceUid": base, "serviceType": service_type,
                              "deviceInstance": svc.paths["/DeviceInstance"], "name": svc.paths["/CustomName"]})
        return sorted(found, key=lambda device: device["name"])

    @Slot(str, "QVariant", str)
    def pushPage(self, url, properties, text):
        self.pages.append((os.path.basename(url), dict(plain(properties)), text))

    def refresh(self):
        """After the driver changed something: every value a data item has asked for again."""
        for uid in sorted(self.seen):
            self.changed.emit(uid)


def make_system():
    """Keuken (fan1) exhausting at 80 %, Bed (fan2) off and closed; the shipped presets; Dutch."""
    sent = []
    fans = {}
    for fan_id, name, instance in (("fan1", "Keuken", 60), ("fan2", "Bed", 61)):
        fan = d.Fan(fan_id, name, instance, lambda *a: sent.append(a), bus=None, keys=d.VANTURTLE_KEYS,
                    language="nl")
        fan.set_online(True)
        fans[fan_id] = fan
    tp.show(fans["fan1"], fan=1, speed=80, direction=1, lid=1, mode=0)
    tp.show(fans["fan2"], fan=0, speed=30, direction=0, lid=0, mode=0)
    cfg = tp.shipped_config()
    presets = d.Presets(d.read_presets(cfg, list(fans)), fans, None, 62, cfg.get("presets", "name"),
                        clock=tp.Clock(), language="nl")
    bus = FakeBus([fans["fan1"].svc, fans["fan2"].svc, presets.svc])
    return fans, presets, bus, sent


def load(bus, qml, properties=None, size=None):
    """size: the page area gui-v2 gives a page, as (width, height); default: the page's own size."""
    view = QQuickView()
    view.engine().addImportPath(STUBS)
    view.rootContext().setContextProperty("fakeBus", bus)
    if properties:
        view.setInitialProperties(properties)
    if size:
        view.setResizeMode(QQuickView.SizeRootObjectToView)
    view.setSource(QUrl.fromLocalFile(os.path.join(PLUGIN, qml)))
    errors = [e.toString() for e in view.errors()]
    assert view.status() == QQuickView.Ready and not errors, errors
    view.resize(*(size or (view.rootObject().width(), view.rootObject().height())))
    view.show()
    QTest.qWait(50)
    return view


def load_navigation(bus, qml, size):
    """The page as gui-v2 shows a navigation page: created in the background, in its swipe view.
    Loaded directly, as load() does, two bugs that made it dead on the Pi went unseen."""
    view = load(bus, os.path.join(STUBS, "NavigationHost.qml"),
                {"page": QUrl.fromLocalFile(os.path.join(PLUGIN, qml))}, size)
    for _ in range(100):
        QTest.qWait(20)
        if item(view, "loader").property("item") is not None:
            QTest.qWait(50)
            return view
    raise AssertionError("%s did not load" % qml)


def item(view, name):
    """An item by objectName, searched in the visual tree (a Repeater's items are only there)."""
    todo = [view.rootObject()]
    while todo:
        it = todo.pop(0)
        if it.objectName() == name:
            return it
        todo += it.childItems()
    raise AssertionError("no item " + name)


def tap(view, it):
    """A touch, as on the Pi's screen."""
    global touchscreen
    touchscreen = touchscreen or QTest.createTouchDevice()
    centre = it.mapToScene(QPointF(it.width() / 2, it.height() / 2)).toPoint()
    QTest.touchEvent(view, touchscreen).press(0, centre, view)
    QTest.qWait(10)
    QTest.touchEvent(view, touchscreen).release(0, centre, view)
    QTest.qWait(20)


touchscreen = None


TILES = ("drive", "standard", "cooking", "sleep", "custom")  # config.ini order, as on the switch card


def lit_tiles(view):
    return [n for n in TILES if item(view, "tile_" + n).property("lit")]


def screenshot(view, name):
    os.makedirs(SHOTS, exist_ok=True)
    view.grabWindow().save(os.path.join(SHOTS, "plugin-%s.png" % name))


def list_rows(view):
    """The list items of a page, in order, with what they show."""
    rows, todo = [], [view.rootObject()]
    while todo:
        it = todo.pop(0)
        if it.property("preferredVisible") is None:
            todo += it.childItems()
        elif it.property("visible"):
            rows.append(it)
    return sorted(rows, key=lambda row: row.mapToScene(QPointF(0, 0)).y())


def test_card(app):
    fans, presets, bus, sent = make_system()
    view = load(bus, "MaxxFanBridge_Card.qml")
    root = view.rootObject()
    assert root.property("title") == "Alle fans"
    assert root.property("status") == "Aangepast", "no preset on: Aangepast"
    labels = [item(view, "tile_" + k).property("label") for k in TILES]
    assert labels == ["Rijden", "Standaard ventilatie", "Ventilatie koken", "Ventilatie slapen", "Aangepast"], labels
    left = [item(view, "tile_" + k).mapToScene(QPointF(0, 0)).x() for k in TILES]
    assert left == sorted(left), "tiles left to right in config order: %r" % left
    assert lit_tiles(view) == ["custom"]
    rows = [(item(view, n).property("text"), item(view, n).property("secondaryText")) for n in ("fanRow0", "fanRow1")]
    assert rows == [("Bed", "Uit"), ("Keuken", "Afzuigen 80 %")], rows
    screenshot(view, "card-aangepast")

    # Tapping Ventilatie koken switches that preset on through the driver: the fans get their commands.
    tap(view, item(view, "tile_cooking"))
    assert bus.writes == [("dbus/com.victronenergy.switch.maxxfan_presets/SwitchableOutput/cooking/State", 1, True)]
    assert ("fan2", "on", 1) in sent and ("fan1", "speed", 80) in sent
    assert root.property("status") == "Ventilatie koken" and lit_tiles(view) == ["cooking"]
    assert item(view, "fanRow0").property("secondaryText") == "Inblazen 30 %"
    screenshot(view, "card-koken")

    # A touch on a fan (here from its own card or page) puts the card back on Aangepast.
    fans["fan2"].svc.gui_write(OUT + "speed/Dimming", 50)
    bus.refresh()
    assert root.property("status") == "Aangepast" and lit_tiles(view) == ["custom"]

    # Aangepast opens both fans; a fan's row opens that fan.
    del bus.pages[:]
    tap(view, item(view, "tile_custom"))
    assert bus.pages == [("MaxxFanBridge_AllFans.qml", {
        "title": "Alle fans", "uid1": "dbus/com.victronenergy.switch.maxxfan_fan2", "name1": "Bed",
        "uid2": "dbus/com.victronenergy.switch.maxxfan_fan1", "name2": "Keuken"}, "Aangepast")], bus.pages
    tap(view, item(view, "fanRow1"))
    assert bus.pages[-1] == ("MaxxFanBridge_Fan.qml", {"serviceUid": "dbus/com.victronenergy.switch.maxxfan_fan1",
                                                       "title": "Keuken"}, "Keuken"), bus.pages[-1]

    # Auto shows as such; a fan that is not connected says so, in the driver's words.
    tp.show(fans["fan1"], mode=1)
    fans["fan2"].set_online(False)
    bus.refresh()
    rows = [item(view, n).property("secondaryText") for n in ("fanRow0", "fanRow1")]
    assert rows == ["Geen verbinding", "Automatisch"], rows

    # No fan connected: the driver would refuse a preset, so the icons are greyed out.
    fans["fan1"].set_online(False)
    bus.refresh()
    assert not item(view, "tile_sleep").property("enabled") and item(view, "tile_custom").property("enabled")
    del bus.writes[:]
    tap(view, item(view, "tile_sleep"))
    assert bus.writes == [], "greyed out: nothing written"
    screenshot(view, "card-offline")


def test_names_follow_the_switch_pane(app):
    """A preset or a control renamed in the switch pane's edit mode is renamed here too."""
    fans, presets, bus, _sent = make_system()
    presets.svc.gui_write(OUT + "sleep/Settings/CustomName", "Nacht")
    view = load(bus, "MaxxFanBridge_Card.qml")
    assert item(view, "tile_sleep").property("label") == "Nacht"
    fans["fan1"].svc.gui_write(OUT + "lid/Settings/CustomName", "Dakluik")
    page = load(bus, "MaxxFanBridge_Fan.qml", {"serviceUid": "dbus/com.victronenergy.switch.maxxfan_fan1"})
    assert [r.property("text") for r in list_rows(page)][0] == "Dakluik"


def test_fan_page(app):
    fans, presets, bus, sent = make_system()
    view = load(bus, "MaxxFanBridge_Fan.qml", {"serviceUid": "dbus/com.victronenergy.switch.maxxfan_fan1"})
    rows = list_rows(view)
    assert [(r.property("text"), r.property("secondaryText")) for r in rows] == [
        ("Klep open", "Aan"), ("Motor", "Aan"), ("Richting", "Afzuigen"), ("Snelheid", "80")], \
        "four rows as on the switch card, no Modus (owner's wish): %r" % [(r.property("text"), r.property("secondaryText")) for r in rows]
    assert plain(rows[2].property("optionModel")) == [{"display": "Inblazen", "value": 0},
                                                      {"display": "Afzuigen", "value": 1}]
    screenshot(view, "fan-keuken")

    # The controls write what a touch on the switch-pane card would; the driver acts on it.
    del sent[:]
    QMetaObject.invokeMethod(rows[2], "pick", Q_ARG_INT(0))
    QMetaObject.invokeMethod(rows[3], "move", Q_ARG_REAL(60))
    QMetaObject.invokeMethod(rows[0], "click")
    assert sent == [("fan1", "dir", 0), ("fan1", "speed", 60), ("fan1", "on", 0), ("fan1", "lid", 0)], \
        "Inblazen, 60 %, and closing the lid switches the fan off first: %r" % sent
    bus.refresh()
    assert [r.property("text") for r in list_rows(view)] == ["Klep open", "Motor"], \
        "Richting and Snelheid only while the fan runs, as on the switch card"

    # Not connected: the controls are greyed out and write nothing.
    fans["fan1"].set_online(False)
    bus.refresh()
    assert not any(r.property("interactive") for r in rows)
    del bus.writes[:]
    QMetaObject.invokeMethod(rows[0], "click")
    assert bus.writes == []


def test_all_fans_page(app):
    fans, presets, bus, sent = make_system()
    view = load(bus, "MaxxFanBridge_AllFans.qml", {
        "title": "Alle fans", "uid1": "dbus/com.victronenergy.switch.maxxfan_fan2", "name1": "Bed",
        "uid2": "dbus/com.victronenergy.switch.maxxfan_fan1", "name2": "Keuken"})
    texts = [r.property("text") for r in list_rows(view)]
    assert texts == ["Bed", "Klep open", "Motor",
                     "Keuken", "Klep open", "Motor", "Richting", "Snelheid"], "Bed is off: %r" % texts
    rows = list_rows(view)
    del sent[:]
    QMetaObject.invokeMethod(rows[2], "click")  # Bed's Motor
    QMetaObject.invokeMethod(rows[7], "move", Q_ARG_REAL(40))  # Keuken's Snelheid
    assert sent == [("fan2", "on", 1), ("fan1", "speed", 40)], sent
    bus.refresh()
    assert [r.property("text") for r in list_rows(view)][:5] == ["Bed", "Klep open", "Motor", "Richting", "Snelheid"]
    view.resize(800, 720)
    screenshot(view, "all-fans")


PAGE = (800, 352)  # the Pi's 800 x 480 screen less gui-v2's status bar (56) and navigation bar (72)
FANS = ("Bed", "Keuken")  # panels 0 and 1, in the order of the card's rows
PRESETS_UID = "dbus/com.victronenergy.switch.maxxfan_presets"


def visible(view, name):
    it = item(view, name)
    return bool(it.property("visible")) and all(p.property("visible") for p in ancestors(it))


def ancestors(it):
    while it.parentItem() is not None:
        it = it.parentItem()
        yield it


def lit_segments(view, fan, prefix, count):
    return [i for i in range(1, count + 1) if item(view, "%s%d_%d" % (prefix, fan, i)).property("lit")]


def check_inside(view, names, size):
    """Each item lies wholly inside the page: nothing is cut off on the Pi's screen."""
    for name in names:
        it = item(view, name)
        if not visible(view, name):
            continue
        top_left = it.mapToScene(QPointF(0, 0))
        right, bottom = top_left.x() + it.width(), top_left.y() + it.height()
        assert top_left.x() >= 0 and top_left.y() >= 0 and right <= size[0] and bottom <= size[1], \
            "%s at %r..%r is outside %r" % (name, (top_left.x(), top_left.y()), (right, bottom), size)


def inside_panel(view, name, panel):
    """The item lies wholly inside its fan's panel."""
    it, box = item(view, name), item(view, panel)
    a, b = it.mapToScene(QPointF(0, 0)), box.mapToScene(QPointF(0, 0))
    assert b.x() <= a.x() and b.y() <= a.y() and a.x() + it.width() <= b.x() + box.width() \
        and a.y() + it.height() <= b.y() + box.height(), "%s sticks out of %s" % (name, panel)


def test_ventilatie_page(app):
    """The page of its own in gui-v2's bottom bar (owner's wish, 2026-12-16): preset tiles, and a
    panel per fan with icon buttons instead of Aan/Uit rows. It writes exactly what the
    switch-pane cards write, so the driver handles a tap there like a touch on a card."""
    fans, presets, bus, sent = make_system()
    view = load_navigation(bus, "MaxxFanBridge_Ventilatie.qml", size=PAGE)
    labels = [item(view, "tile_" + k).property("label") for k in TILES]
    assert labels == ["Rijden", "Standaard ventilatie", "Ventilatie koken", "Ventilatie slapen", "Aangepast"], labels
    assert lit_tiles(view) == ["custom"]
    assert [item(view, "panel%d" % i).property("title") for i in (0, 1)] == list(FANS)
    assert [item(view, "panel%d" % i).property("status") for i in (0, 1)] == ["Uit", "Afzuigen 80 %"]

    # Keuken runs: Motor and Klep lit, Afzuigen lit, eight of ten speed segments lit.
    assert item(view, "motor1").property("lit") and item(view, "lid1").property("lit")
    assert [item(view, "motor1").property("label"), item(view, "lid1").property("label")] == ["Motor", "Klep open"]
    assert [item(view, "dir1_%d" % i).property("label") for i in (1, 2)] == ["Inblazen", "Afzuigen"]
    assert lit_segments(view, 1, "dir", 2) == [2] and lit_segments(view, 1, "speed", 10) == list(range(1, 9))
    assert visible(view, "dirRow1") and visible(view, "speedRow1")
    # Bed is off and closed: nothing lit, and no Richting or Snelheid (as on its switch card).
    assert not item(view, "motor0").property("lit") and not item(view, "lid0").property("lit")
    assert not visible(view, "dirRow0") and not visible(view, "speedRow0")
    assert not visible(view, "offline0") and not visible(view, "offline1"), "both connected: no message"
    controls = ["tile_" + k for k in TILES] + ["tile_more", "panel0", "panel1", "motor1", "lid1", "dir1_2",
                                              "speed1_10"]
    check_inside(view, controls, PAGE)
    assert not item(view, "scroller").property("interactive"), "on the Pi's screen the page fits without scrolling"
    screenshot(view, "page")

    # Taps write what the switch-pane cards would; the driver acts on them.
    del sent[:]
    tap(view, item(view, "speed1_6"))
    tap(view, item(view, "dir1_1"))
    assert sent == [("fan1", "speed", 60), ("fan1", "dir", 0)], sent
    assert lit_segments(view, 1, "speed", 10) == list(range(1, 7)) and lit_segments(view, 1, "dir", 2) == [1]
    del bus.writes[:]
    tap(view, item(view, "speed1_6"))
    tap(view, item(view, "dir1_1"))
    assert bus.writes == [], "a tap on what is already lit sends nothing"
    tap(view, item(view, "lid1"))  # Klep dicht: the driver switches the fan off first
    assert sent[-2:] == [("fan1", "on", 0), ("fan1", "lid", 0)], sent
    assert item(view, "panel1").property("status") == "Uit"
    assert not visible(view, "dirRow1") and not visible(view, "speedRow1"), "off: no Richting, no Snelheid"
    tap(view, item(view, "motor0"))
    assert sent[-1] == ("fan2", "on", 1) and visible(view, "speedRow0") and visible(view, "dirRow0")
    assert item(view, "panel0").property("status") == "Inblazen 30 %"

    # A preset tile switches that preset on, as on the card.
    tap(view, item(view, "tile_cooking"))
    assert bus.writes[-1] == (PRESETS_UID + "/SwitchableOutput/cooking/State", 1, True)
    assert lit_tiles(view) == ["cooking"]
    screenshot(view, "page-koken")
    del bus.writes[:]
    tap(view, item(view, "tile_custom"))
    assert bus.writes == [], "Aangepast only says that no preset is on"

    # The keypad put Keuken in Auto: its header says so.
    tp.show(fans["fan1"], mode=1)
    bus.refresh()
    assert item(view, "panel1").property("status") == "Automatisch"

    # A fan without connection (owner's wish, 2026-12-16): its top line says so in the warning
    # colour, a message says what can still be done, and its buttons write nothing. Richting
    # and Snelheid make room for the message even if it ran when the connection went.
    assert visible(view, "speedRow0"), "Bed runs since its Motor was tapped"
    fans["fan2"].set_online(False)
    bus.refresh()
    assert not item(view, "panel0").property("connected")
    assert item(view, "panel0").property("status") == "Geen verbinding"
    warning = "#f0962e"  # PluginPalette.color_warning in the stand-ins
    assert [item(view, "status%d" % i).property("color").name() for i in (0, 1)] == [warning, "#969591"], \
        "the top line of the fan without connection stands out"
    assert visible(view, "offline0") and not visible(view, "offline1")
    assert item(view, "offline0").property("text") == \
        "Bedien de fan met de knoppen op de fan of de afstandsbediening."
    assert not visible(view, "dirRow0") and not visible(view, "speedRow0")
    check_inside(view, ["offline0", "motor0", "lid0"], PAGE)
    inside_panel(view, "offline0", "panel0")
    del bus.writes[:]
    for name in ("motor0", "lid0", "dir0_1", "speed0_3"):
        if visible(view, name):
            tap(view, item(view, name))
    assert bus.writes == [], bus.writes
    screenshot(view, "page-offline")

    # No fan connected: the driver would refuse a preset, so the tiles are greyed out.
    fans["fan1"].set_online(False)
    bus.refresh()
    tap(view, item(view, "tile_sleep"))
    assert bus.writes == [] and not item(view, "tile_sleep").property("enabled")

    # The three dots open the page with the rare actions, named after their card (Onderhoud).
    tap(view, item(view, "tile_more"))
    assert bus.pages[-1] == ("MaxxFanBridge_Tools.qml", {"presetsUid": PRESETS_UID, "title": "Onderhoud"},
                             "Onderhoud"), bus.pages


def test_ventilatie_portrait(app):
    """Remote Console on a phone: gui-v2 then uses its portrait layout, and the page still fits."""
    fans, presets, bus, sent = make_system()
    size = (390, 700)
    view = load_navigation(bus, "MaxxFanBridge_Ventilatie.qml", size=size)
    check_inside(view, ["tile_" + k for k in TILES] + ["tile_more", "panel0", "panel1", "speed1_10"], size)
    screenshot(view, "page-portrait")


def test_tools_page(app):
    """Opslaan als and Reset: kalibreren, behind the three dots: the same as on the Onderhoud card."""
    fans, presets, bus, sent = make_system()
    view = load(bus, "MaxxFanBridge_Tools.qml", {"presetsUid": PRESETS_UID, "title": "Onderhoud"})
    rows = list_rows(view)
    assert [(r.property("text"), r.property("secondaryText")) for r in rows] == [
        ("Opslaan als", "—"), ("Reset: kalibreren", "Reset")], [(r.property("text"), r.property("secondaryText")) for r in rows]
    assert [o["display"] for o in plain(rows[0].property("optionModel"))] == [
        "Rijden", "Standaard ventilatie", "Ventilatie koken", "Ventilatie slapen"]
    QMetaObject.invokeMethod(rows[0], "pick", Q_ARG_INT(2))
    assert bus.writes[-1] == (PRESETS_UID + "/SwitchableOutput/save/Dimming", 3, True), bus.writes
    assert presets.texts("cooking") == {"fan1": "exhaust 80 open", "fan2": "off closed"}, presets.texts("cooking")
    del sent[:]
    QMetaObject.invokeMethod(rows[1], "click")
    assert bus.writes[-1] == (PRESETS_UID + "/SwitchableOutput/reset/State", 1, True), bus.writes
    assert ("fan1", "on", 0) in sent and ("fan2", "on", 0) in sent, sent
    screenshot(view, "tools")


def test_settings_page(app):
    """Settings, Integrations, UI plugins, MaxxFanBridge: the version the driver runs."""
    fans, presets, bus, sent = make_system()
    view = load(bus, "MaxxFanBridge_Settings.qml", {"title": "MaxxFanBridge"})
    rows = [(r.property("text"), r.property("secondaryText")) for r in list_rows(view)]
    with open(os.path.join(ROOT, "version")) as f:
        version = f.read().strip()
    assert version.startswith("v") and rows == [("Firmwareversie", version)], rows
    screenshot(view, "settings")
    bus.services.clear()  # the driver stopped
    bus.devicesChanged.emit()
    rows = [(r.property("text"), r.property("secondaryText")) for r in list_rows(view)]
    assert rows == [("Firmwareversie", "—")], rows


def Q_ARG_INT(value):
    from PySide6.QtCore import Q_ARG
    return Q_ARG("QVariant", value)


def Q_ARG_REAL(value):
    from PySide6.QtCore import Q_ARG
    return Q_ARG("QVariant", value)


def main():
    QQuickWindow.setGraphicsApi(QSGRendererInterface.GraphicsApi.Software)
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test(app)
    print("plugin: API check and %d checks passed (screenshots in .build/test-tmp/plugin-*.png)" % len(tests))


if __name__ == "__main__":
    sys.exit(main())
