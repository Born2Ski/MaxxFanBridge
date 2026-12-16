# Ventilatie page: a modern fan screen in gui-v2's bottom bar

Approved by the owner on 2026-12-16 ("sounds right") as proposed in the conversation.

## Intent

Venus OS 3.90 beta 19 brings gui-v2 1.4.6, the first gui-v2 that loads our plugin. Besides the
switch-pane card we already ship, 1.4.6 lets a plugin add a **page of its own to the bottom
navigation bar**, where it can draw freely. The owner wants everyday fan control on the 7"
touchscreen to be quick and obvious: one tap on a picture, instead of reading rows of Aan/Uit
toggles. Same functions as v2.14, nicer and more modern.

## Goals

- A **Ventilatie** page in the bottom bar (next to Overview and Levels), one tap from anywhere.
- Everything v2.14 does, on that one screen:
  - **Presets**: one row of big tiles (Rijden, Standaard ventilatie, Ventilatie koken,
    Ventilatie slapen, Aangepast), in config.ini order. The one that is on is lit, as on
    today's card; Aangepast is lit when none is.
  - **A panel per fan**, Keuken and Bed side by side, with icon buttons that light up when on:
    **Motor** (power symbol), **Klep** (the picture shows open or closed), **Richting** as a
    two-part In / Uit button with arrows, **Snelheid** as a row of 10 segments (tap a segment
    to set that speed, 10–100 %). Richting and Snelheid only while the fan runs, as now.
  - **Panel header** says what the fan is doing: *Afzuigen 80 %*, *Uit*, *Automatisch*. A fan
    without connection is greyed out and says so; its buttons do nothing.
  - **Rare actions** behind a **⋯** button, on a subpage: *Opslaan als* (store what the fans
    show into a chosen preset) and *Reset: kalibreren*.
- **The existing switch-pane card stays** ("Alle fans" with preset icons and a row per fan),
  repackaged with the page.
- **It keeps working on the next betas** (gui-v2 1.4.7 and 1.4.8, see Constraints).

## Non-goals

- No change to the driver or its behaviour: every tap writes the same D-Bus values the switch
  cards write, so the driver's rules stay (closing the lid stops the fan first, one command at a
  time, a tap is shown until the controller confirms, the card follows the keypad, power-up goes
  to Rijden).
- No Modus control (the fan's Auto is shown, not set), no thermostat setpoint, as today.
- The native switch cards are not removed; `cards = native | plugin` keeps its meaning.

## Anti-goals

- A page that looks good but behaves differently from the switch cards.
- A plugin that silently disappears with the next Venus OS beta.
- Small touch targets: this is a 7" screen in a moving van.

## Constraints

- **Screen**: the Pi's 800 × 480 display uses gui-v2's FiveInch geometry: status bar 56 px,
  navigation bar 72 px, so the page has **800 × 352 px**. The switch-pane card is 368 × 408.
  The page should still be usable in portrait (Remote Console on a phone) via
  `PluginPalette.orientation`.
- **Plugin API** (identical in 1.4.6, 1.4.7 and 1.4.8, `tools/guiplugins-api.json`): only
  `Victron.GuiPlugins` types plus QtQuick (shapes, `MouseArea`, `Row`/`Grid`); the page's base
  type is `PluginPage`; colours from `PluginPalette` (light/dark mode), icons with
  `PluginIconImage`, text with `PluginLabel`. Never import `Victron.VenusOS`. Rules in gui-v2's
  `.github/gui-plugins.md`; `tests/plugin_api.py` checks them.
- **Text**: names, labels and words keep coming from the driver over D-Bus (so `[gui] language`
  still works) or from `PluginWords`. The bar title is fixed when the plugin is compiled.
- **Three generations of plugin loading** (from gui-v2's source):
  - **1.4.6** (beta 19): loads every plugin in `/data/apps/enabled/<app>/gui-v2/`; the name
    is letters, digits and `_`, **no dot**. This is what the package does today.
  - **1.4.7**: the name must be **`AppId.Name`** (letters and digits, a dot), still from
    `/data/apps/enabled/`. Today's name is refused.
  - **1.4.8**: loads **only apps installed and turned on by Victron's app manager**
    (venus-extension-manager, `vam add <file>` then `vam enable <AppId>` or the GUI's app
    page), from `/run/venus-extension-manager/GxApps/<AppId>/gui-v2/<AppId>.<Name>.json`.
    `/data/apps` is no longer read. A `.gxa` app file is built with gui-v2's
    `tools/gui-v2-gxa-builder.py` (needs a non-empty LICENSE).
  So the same QML is shipped in two builds: today's (1.4.6) and an `AppId.Name` one compiled
  with the 1.4.8 compiler and packed as a `.gxa`; the package installs what the device can
  load. A GUI refuses and ignores a plugin whose name it does not accept.
- **Unverified** (add to the README table, check on the Pi): that `vam` exists on beta 19 and
  later betas and can be run from the package's `setup` without the GUI; that an added app
  can be turned on from a script; that the page fits and the touch targets feel right on the
  real screen; that the page also shows in Remote Console and VRM.

## Approaches considered

- **A. A page of its own in the bottom bar** — chosen. The whole screen, one tap from
  anywhere, both fans side by side with big buttons.
- B. Only redesign the switch-pane card: stays next to the other switches, but 368 × 408 is
  cramped and each fan still needs a page of its own.
- C. A new full page and a new compact card: two new screens to build and test for little gain;
  the existing card already is the compact one, so it is kept as it is.

## Left to the builder (my calls unless the owner says otherwise)

- App ID and plugin name (suggested: app `MaxxFanBridge`, plugin `MaxxFanBridge.Ventilatie`),
  and the bar position (suggested: `BeforeLevels`).
- Icons (single-colour SVGs in the existing style), exact sizes and spacing within 800 × 352,
  and the portrait layout.
- How a tap is shown while the controller has not confirmed it (the driver already shows the
  wish; the page just follows D-Bus).
- Whether *Reset: kalibreren* asks for confirmation (today it does not).
- How `setup` chooses between the two builds, and how the tests cover the new page
  (`tests/test_plugin.py` stand-ins, screenshots, mutants in `mutation_check.py`).
- Owner docs (`docs/ui.md`, `README.md`, `venus/README.md`, `SETUP.md`) and the screen mockup
  (`docs/gui-mockup/` and the owner's claude.ai Design artifact) kept in step.
