# Touchscreen UI (gui-v2)

## Approach: native switch pane, no GUI modification

Venus OS 3.70+ has a switch pane in the new UI. Any D-Bus service named
`com.victronenergy.switch.*` that exposes `/SwitchableOutput/...` paths gets a card there
automatically, with a control per output chosen by its `Settings/Type`. The driver in
`venus/` publishes one such service per fan, plus one for the presets, so:

- nothing in gui-v2 is patched, and Venus OS updates do not break the UI,
- the same cards appear on the touchscreen, in Remote Console and in VRM,
- names, grouping and visibility can be edited from the GUI and are remembered,
- the values are also reachable from Node-RED, MQTT and Modbus-TCP for automation.

Interactive design at the official display's 800×480:
[MaxxFan switch pane](https://claude.ai/artifact/URemBE8xJgGaqg2khCpj6J) (local copy in
`docs/gui-mockup/project/`; keep both in step).

## Language

`language = nl` under `[gui]` in `config.ini` puts every text the driver supplies in Dutch;
`en` gives English. gui-v2 draws the rest (Aan/Uit on the toggles, menus, the edit mode) in the
language chosen in Venus OS, so set that to Nederlands too. Fan and preset names are whatever
`config.ini` says.

## One card per fan

Open the switch pane with the switch icon in the top bar of the touchscreen.

```
┌──────────────── Keuken ────────────────────┐  ┌────────────────── Bed ─────────────────────┐
│ Klep open                          [ Aan ] │  │ Klep open                          [ Uit ] │
│ Motor                              [ Aan ] │  │ Motor                              [ Uit ] │
│ Richting                    [ Afzuigen ▾ ] │  └────────────────────────────────────────────┘
│ Snelheid         ───────●────────    60 %  │     ← Bed is off: no Richting, no Snelheid
└────────────────────────────────────────────┘
```

| Control (nl / en) | Output key | gui-v2 type | D-Bus value |
|---|---|---|---|
| Klep open / Lid | `lid` | 1 toggle (Aan = open) | `State` 0 / 1 |
| Motor / Fan | `fan` | 1 toggle | `State` 0 / 1 |
| Richting / Direction: Inblazen, Afzuigen | `direction` | 6 dropdown | `Dimming` 0 intake / 1 exhaust |
| Snelheid / Speed | `speed` | 7 basic slider, 10–100 step 10, unit % | `Dimming` |
| Modus / Mode: Handmatig, Automatisch | `mode` | 6 dropdown, **hidden** | `Dimming` 0 / 1 |

gui-v2 puts the rows of a card in alphabetical order of their names; there is no other way to
order them. The on/off row is called **Motor** so that it comes second, after Klep open (owner's
choice; in English the order is Direction, Fan, Lid, Speed). A row renamed in the switch pane's
edit mode moves to where its new name sorts.

**Richting and Snelheid are only on the card while it shows the fan running** (owner's
choice): tap Motor Aan and they appear, so set the speed after switching on. Whatever starts
or stops the fan counts: a touch, the keypad, a preset, Klep dicht. The driver only changes
the rows' *ShowUIControl* that gui-v2 reads; what you chose for them in the edit mode is kept
and applies while the fan runs.

Modus is hidden on the cards, so each fan card has at most four rows (owner's choice). It still exists:
presets can use `auto`, the fan's own Auto (keypad, remote) is still followed, and the switch
pane's edit mode shows it again (its *ShowUIControl*, kept in the Venus OS settings).

There is no setpoint control: the controller's keys can nudge the fan's thermostat setpoint
but not set it to a value, so it is left to the fan's own keypad.

How the cards behave:

- **Right after a touch** the card shows the new value. It stays there until the controller
  reports the fan got there; commands go out one at a time, after the controller has been
  quiet for 2 seconds.
- **Not confirmed**: on/off and speed are sent once more after 10 s (direction, lid and mode
  are, or may be, toggles and are never repeated). After 20 s the card shows the controller's
  last report again.
- **Keypad or remote used**: Motor and Snelheid (and Modus, if shown) follow within a
  second, because the controller reports them. Richting is the controller's guess. Klep stays
  as the driver believes it; on the very first start (no `state-*.json` yet) that is "closed".
- **Klep dicht switches the fan off.** Closing the lid first sends "fan off", then closes it,
  so the fan never runs against a closed lid. "Off" is sent even when the card already shows
  the fan off, in case the keypad started it. **Klep open only opens**: the fan stays as it is.
  A fan that closes its lid itself when it stops (Keuken, `off_closes_lid = yes`) gets no lid
  command after the off.
- **After a restart of the driver** (an update, a settings change) nothing moves and the cards
  show the last values the controllers reported, until they report again. **After the Pi
  starts** (a power cut, a reboot), the first time a controller is heard its fan is switched off
  and its lid closed, as Rijden does; a touch cancels that. A fan that closes its lid itself
  (`off_closes_lid = yes`) gets no lid toggle then: with its lid believed open it first gets
  Motor on and about 10 s later off, so the stop closes the lid whether the fan still ran, came
  back off or had its lid closed by the keypad. A WiFi drop or a driver restart halfway only
  pauses this; it goes on when the controller is heard again.
- **Klep the wrong way round**: press Open/Close on the ceiling keypad or the remote once, so
  the fan matches the card. Tapping the card does not help: it sends a toggle.
- Touching Motor, Snelheid, Richting or Klep while the fan is in Automatisch switches it to
  Handmatig first.
- **Disconnected** (greyed out, touches refused) when the controller has sent nothing for
  150 s, or when the driver loses the broker. The fans keep working from their keypads and
  remotes.
- Card title = the fan's name from `config.ini`, changeable in the GUI.

## Presets card: Alle fans

Another card sets both fans with one tap. gui-v2 sorts the cards alphabetically by title, so
*Alle fans* comes first, left of Bed and Keuken. Its buttons and their contents come from the
`[preset …]` sections in `config.ini`. gui-v2 also sorts the rows alphabetically, so the names
are chosen to sort in the order the owner wants:

```
┌───────── Alle fans ─────────┐
│ Rijden               [ Aan ]│     ← lit: the fans are as Rijden set them
│ Standaard ventilatie [ Uit ]│
│ Ventilatie koken     [ Uit ]│
│ Ventilatie slapen    [ Uit ]│
└─────────────────────────────┘

┌───────── Onderhoud ─────────┐
│ Opslaan als         [ — ▾ ] │     ← a card of its own, after Bed and Keuken
│ Reset: kalibreren   [ Pers ]│
└─────────────────────────────┘
```

| Preset | Keuken (fan1) | Bed (fan2) | Idea |
|---|---|---|---|
| Rijden | off, lid closed | off, lid closed | Closed up for the road |
| Standaard ventilatie | exhaust 20 %, lid open | off, lid open | Saved on the Pi with *Opslaan als* |
| Ventilatie koken | exhaust 80 %, lid open | intake 30 %, lid open | Steam out over the stove, fresh air in at the other end |
| Ventilatie slapen | off, lid open | exhaust 10 %, lid open | Saved on the Pi with *Opslaan als* |

These are starting points; change them in `config.ini`, or on the screen with *Opslaan als*.

- **One tap** on a preset sends its values to each fan it names, exactly as touching the fan
  cards would, and lights that preset; the others go dark. The fan cards change at once.
- A preset goes **dark again** when someone touches a control of one of its fans, or when, a
  minute after the tap, its fans no longer show its values (keypad, remote, thermostat).
  Tapping a lit preset only darkens it; tap it again to re-apply.
- With none lit, a preset **lights by itself** within 5 seconds when the fans show its values,
  however they got there: both fans off with their lids closed lights **Rijden** (also after a
  Pi start). Nothing is sent. It goes dark as soon as the fans change. A disconnected fan
  shows nothing for sure, so its presets stay dark. A lit preset you tap off lights again if
  the fans still show it.
- **Opslaan als** stores what the fan cards show now into the chosen preset, and lights it. The
  menu then goes back to "—". Saved presets live in `presets.json` and win over `config.ini`.
  It has a card of its own, **Onderhoud**, which sorts after the fan cards, so it is out of
  the way of the preset buttons (owner's choice). A Pi that had it on Alle fans (v2.7 and
  older) or on a card called Opslaan (v2.8 to v2.10) gets it moved once; if you put it on
  another card in the edit mode, it stays there.
- **Reset: kalibreren** (a push button on Onderhoud, below *Opslaan als*; gui-v2 writes
  "Pers" on it, which the driver cannot change) gets every fan off with its lid
  closed for sure, and so puts the driver's lid memory right again (owner's choice). A fan
  that closes its lid itself when it stops (`off_closes_lid = yes`, both fans) is switched
  off; if it is off already, it first runs for 15 seconds so its lid opens, because only a
  stop closes it. Other fans get "off, lid closed" as Rijden would, which trusts the lid
  memory. Touching a fan's controls during those 15 seconds takes it out of the Reset.
  Afterwards Rijden lights by itself. Tried on the Pi.
- A fan that is disconnected is left alone; a preset with no reachable fan is refused.
- Rename a preset, or hide *Opslaan als*, in the switch pane's edit mode like any other
  control. gui-v2 has no way to reorder cards or rows other than their names: a renamed preset
  moves to where its new name sorts.

Each fan line in a preset is one of: `off` (lid left as it is), `off open`, `off closed`,
`intake 30` / `exhaust 70` (running, lid opens), `auto`, or `keep` (fan not touched; also when
the line is missing). There is no running fan with a closed lid: `exhaust 70 closed` is refused.
These words stay English in `config.ini`.

## Known wrinkles in gui-v2 (from other people's drivers)

- The *stepped switch* (type 4) reports the step index, not the value. That is why speed is a
  basic slider. If the slider misbehaves on your version, set speed to type 2 (dimmer).
- A toggle reads Aan/Uit, not Open/Dicht. That is why the lid control is called "Klep open".

## The Ventilatie page (gui-v2 1.4.6 and later)

From gui-v2 1.4.6 (Venus OS 3.90 beta 19), a plugin can also add a page of its own to the
bottom bar. The package installs **Ventilatie**, before Levels: both fans on one screen, with
icon buttons instead of Aan/Uit rows (owner's choice). On the Pi's 800 × 480 screen the page has
800 × 352 between the top bar and the bottom bar.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ [van]      [air]       [pan]       [moon]      [sliders]   [ • • • ]       │  ← presets; the one that
│ Rijden   Standaard   Ventilatie  Ventilatie   Aangepast   Onderhoud        │    is on is lit
│ ┌ Bed ─────────────────────── Inblazen 30 % ┐ ┌ Keuken ────────── Afzuigen 80 % ┐ │
│ │ [ ⏻ Motor ]      [ ⌂ Klep open ]          │ │ [ ⏻ Motor ]   [ ⌂ Klep open ]    │ │
│ │ [ ↓ Inblazen ]   [ ↑ Afzuigen ]           │ │ [ ↓ Inblazen ] [ ↑ Afzuigen ]    │ │
│ │ ▮▮▮▯▯▯▯▯▯▯                                 │ │ ▮▮▮▮▮▮▮▮▯▯                        │ │
│ └───────────────────────────────────────────┘ └──────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **A preset tile** switches that preset on, exactly as on the card. The one that is on is
  lit; **Aangepast** is lit when none is (on this page it only says so: both fans are here).
- **Each fan** has a panel, Bed then Keuken (by name, as on the card). The top line says what
  it does: *Afzuigen 80 %*, *Uit*, or *Automatisch* when the keypad or remote put it in Auto.
- **Motor** and **Klep open** light up while on; a tap switches them. The Klep picture shows
  the lid open or closed. Closing the lid switches the fan off first, as everywhere.
- **Inblazen / Afzuigen**: the direction the fan blows is lit; tap the other to change it.
- **Snelheid**: ten segments, 10 % each, filled up to the speed; tap a segment to set that speed.
- **Richting and Snelheid only show while the fan runs**, as on its switch card.
- A tap on what is already lit sends nothing. A fan without connection is greyed out and its
  buttons do nothing. Its top line says **Geen verbinding** in orange, and in place of Richting
  and Snelheid it says *Bedien de fan met de knoppen op de fan of de afstandsbediening*: the
  fan itself keeps working. Both texts come from the driver (`[gui] language`).
- **Onderhoud** (the last tile) opens a page with *Opslaan als* and *Reset: kalibreren*, which
  behave as on the Onderhoud card. Its name is that card's name.
- **Which version runs**: *Settings → Integrations*, at the bottom under *UI plugins*, tap
  *MaxxFanBridge* (*MaxxFan* on gui-v2 1.4.7 and later). It shows the version the driver is
  running, or "—" when the driver isn't running.
- Remote Console on a phone (portrait): the tiles take two rows and the panels are stacked.
- Everything the page shows comes from the driver, like the cards; only the bar title
  "Ventilatie" is fixed in the plugin.

To look at the layout in a browser, in every situation (presets, Auto, a fan without
connection, Onderhoud, light mode, a phone): open `docs/gui-mockup/ventilatie-mockup.html`. It
only shows the layout; `python3 tools/make-mockup.py` rebuilds it from its template and the
plugin's icons.

Not known yet, as nothing has run on the Pi's screen: whether everything fits and is big
enough to tap as on the desktop test's screenshots (`.build/test-tmp/plugin-page*.png`), and
whether the page also shows in Remote Console and VRM.

**Two builds, because gui-v2 changed its rules after 1.4.6.** gui-v2 1.4.6 only accepts a
plugin name without a dot; 1.4.7 and later require `AppId.Name`. The package ships both
(`MaxxFanBridge.json`, `MaxxFanBridge.Ventilatie.json`), but installs only the one that the
device's gui-v2 accepts: gui-v2 writes a warning about the other one, and the owner saw 1.4.6's.
The install tells which rule the device's gui-v2 has from that rule's message in its program
(`venus/dbus-maxxfan-bridge/pluginbuild.py`); when it cannot tell, it installs both, and each
gui-v2 skips the one it does not accept. From 1.4.8 on, gui-v2 only loads apps that Victron's app manager installed and
turned on; the package hands its app file (`MaxxFanBridge.gxa`) to the app manager when the
device has one.

## The plugin card (gui-v2 1.4.6 and later)

From gui-v2 1.4.6 (a Venus OS 3.90 beta after beta 15), a plugin can add its own card to the
switch pane. The package installs one, **Alle fans**, as a single card for both fans:

```
┌────────────────────────────────────────────────┐
│ (fan) Alle fans                                │
│ Ventilatie koken                               │  ← the preset that is on, or Aangepast
│ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐   │
│ │ van  │ │ air  │ │ pan  │ │ moon │ │slider│   │  ← one icon per preset, in config.ini
│ │Rijden│ │Standa│ │Venti…│ │Venti…│ │Aange-│   │    order; the one that is on is lit
│ └──────┘ └──────┘ └──────┘ └──────┘ └──────┘   │
│ Bed                          Inblazen 30 %  ›  │  ← opens Bed's page
│ Keuken                       Afzuigen 80 %  ›  │  ← opens Keuken's page
└────────────────────────────────────────────────┘
```

- **Tapping a preset icon** switches that preset on, exactly as its switch on the Alle fans card
  does. The icon that is on is lit, and the card's large text names it.
- **Aangepast** is lit when no preset is on (a fan was changed by hand, keypad or remote).
  Tapping it opens both fans on one page.
- **Bed ›** and **Keuken ›** open that fan's page, with Klep open, Motor, Richting and Snelheid
  in that order (Richting and Snelheid only while the fan runs), which behave exactly as on
  the fan's own card. Modus is not there either; the
  fan's row on the card still says *Automatisch* when the keypad or remote put the fan in Auto.
- The preset icons are greyed out while no fan is connected: the driver would refuse them.
- A fan that is not connected says **Geen verbinding** on its row.
- All texts come from the driver: the names in `config.ini`, and whatever was renamed in the
  switch pane's edit mode. The icons are the plugin's own (pan, moon, van, airflow, sliders); a
  preset added in `config.ini` gets a star.

**It appears by itself** once Venus OS has gui-v2 1.4.6 or later; an older gui-v2 ignores it.
The switch-pane cards then still show next to it. To keep only the plugin card, put
`cards = plugin` under `[gui]` in `config.ini` and restart the driver; `cards = native` brings them
back, as they were. With `cards = plugin`, a GUI that cannot load the plugin shows no fan
controls at all, so only switch it once you've seen the card on your screen.

What is not known yet, as nothing has run on gui-v2 1.4.6 here:
- whether opening a page from a card in the switch pane works as it does from a list (gui-v2
  documents it for lists);
- whether the card also shows in Remote Console and VRM (gui-v2 1.4.6 loads plugins there from
  the Pi's MQTT broker, if Venus OS publishes them).

The card is tested on a desktop against stand-ins for gui-v2's plugin types (`tests/test_plugin.py`),
and checked against gui-v2's own list of the plugin API. Victron still calls that API unfinished.

## Automation ideas that come for free

- Node-RED on the Venus device: close both lids when the vehicle moves or when a rain sensor trips.
- Run a fan on exhaust while the battery is above a state of charge and the inside is warm.
- Tie the Keuken fan to an induction hob's load.
