/*
** MaxxFanBridge: the Ventilatie page in gui-v2's bottom bar (gui-v2 1.4.6 and later).
**
** One screen for both fans (owner's wish, 2026-12-16): a row of preset tiles (the one that is on
** is lit; Aangepast when none is; the last tile opens Onderhoud), and a panel per fan with icon
** buttons instead of Aan/Uit rows: Motor, Klep, Richting (In / Uit) and Snelheid as ten segments.
** Richting and Snelheid only while the fan runs, as on its switch card. A fan that is not
** connected says so (the driver's words) and what can still be done, and its buttons do nothing.
**
** The page reads and writes the same D-Bus paths as the switch-pane cards, so the driver handles
** a tap here like a touch there (Klep dicht switches the fan off first, one command at a time).
** Every name comes from the driver, so it follows [gui] language and renames in the switch pane.
** On the Pi's 800 x 480 screen the page has 800 x 352; in portrait (Remote Console on a phone)
** the tiles take two rows and the panels are stacked.
*/

import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	readonly property bool portrait: PluginPalette.orientation === Qt.PortraitOrientation || height > width
	readonly property real margin: portrait ? 12 : 16  // left and right
	readonly property real edge: 12  // top and bottom: 12 + 84 + 12 + 232 + 12 = 352, the page's height
	readonly property real gap: 12
	readonly property real tileHeight: 84
	readonly property real panelHeight: 232

	// The driver's services, found by paths that only they have.
	readonly property string presetsUid: presetServices.count > 0 ? presetServices.serviceUidAt(0) : ""
	readonly property var presetKeys: presetKeysItem.valid && presetKeysItem.value ? presetKeysItem.value : []
	readonly property string customText: customTextItem.valid ? customTextItem.value : ""
	// The card that Opslaan als and Reset are on in the switch pane (Onderhoud): the name of their page.
	readonly property string toolsTitle: toolsGroupItem.valid && toolsGroupItem.value ? toolsGroupItem.value : ""
	// The fans' panels and the presets as they arrive. gui-v2 loads a navigation page in the background: there
	// objectAt() and itemAt() give null until each one exists, and nothing tells a binding to look
	// again, so the preset tiles stayed greyed out on the Pi (v2.15~1 to v2.15~4).
	property var fanPanels: []
	property var presetObjects: []
	readonly property bool anyFanConnected: {
		for (const panel of fanPanels) {
			if (panel && panel.connected) {
				return true
			}
		}
		return false
	}
	// The key of the preset that is on, or "" when none is.
	readonly property string activeKey: {
		for (const preset of presetObjects) {
			if (preset && preset.on) {
				return preset.key
			}
		}
		return ""
	}
	readonly property var knownIcons: ["cooking", "sleep", "drive", "standard"]

	function listed(count, at) {
		const found = []
		for (let i = 0; i < count; ++i) {
			const object = at(i)
			if (object) {
				found.push(object)
			}
		}
		return found
	}

	function presetLabel(key) {
		for (const preset of presetObjects) {
			if (preset && preset.key === key) {
				return preset.label
			}
		}
		return key
	}

	function iconFor(key) {
		return Qt.resolvedUrl("icon_" + (knownIcons.indexOf(key) >= 0 ? key : "preset") + ".svg")
	}

	function choose(key) {
		if (root.presetsUid.length > 0) {
			chooser.uid = root.presetsUid + "/SwitchableOutput/" + key + "/State"
			chooser.setValue(1)
		}
	}

	title: "Ventilatie"
	// Everything here is tapped; nothing takes the key focus.
	focusPolicy: Qt.NoFocus

	// The look of everything that can be on: lit as the card's preset tiles are.
	component Face: Rectangle {
		property bool lit

		radius: 10
		color: lit ? Qt.alpha(PluginPalette.color_brand, 0.25) : "transparent"
		border.width: lit ? 2 : 1
		border.color: lit ? PluginPalette.color_brand : Qt.alpha(PluginPalette.color_font_secondary, 0.4)
	}

	// A preset tile: an icon with its name below, the name made smaller when it is too wide.
	component Tile: Item {
		id: tile

		property string key
		property url icon
		property string label
		property bool lit
		property real labelScale: 1  // the same for every tile: the largest at which all names fit
		readonly property real fit: Math.min(1, (width - 6) / Math.max(1, nameLabel.implicitWidth))
		signal tapped

		objectName: "tile_" + key

		Face {
			anchors.fill: parent
			lit: tile.lit
		}

		PluginIconImage {
			anchors.horizontalCenter: parent.horizontalCenter
			y: 10
			width: 36
			height: 36
			enabled: tile.enabled
			source: tile.icon
			tint: tile.lit ? PluginIconImage.Brand : PluginIconImage.Text
		}

		PluginLabel {
			id: nameLabel

			anchors.horizontalCenter: parent.horizontalCenter
			y: 54
			text: tile.label
			fontSize: PluginPalette.font_size_small
			color: !tile.enabled ? PluginPalette.color_font_disabled
				: tile.lit ? PluginPalette.color_font_primary : PluginPalette.color_font_secondary
			scale: tile.labelScale
		}

		MouseArea {
			anchors.fill: parent
			enabled: tile.enabled
			onClicked: tile.tapped()
		}
	}

	// A button with an icon and a name, lit while what it switches is on.
	component IconButton: Item {
		id: button

		property url icon
		property string label
		property bool lit
		signal tapped

		Face {
			anchors.fill: parent
			lit: button.lit && button.enabled
		}

		Row {
			anchors.centerIn: parent
			spacing: 10

			PluginIconImage {
				anchors.verticalCenter: parent.verticalCenter
				width: 28
				height: 28
				enabled: button.enabled
				source: button.icon
				tint: button.lit ? PluginIconImage.Brand : PluginIconImage.Text
			}

			PluginLabel {
				anchors.verticalCenter: parent.verticalCenter
				text: button.label
				fontSize: PluginPalette.font_size_medium
				color: !button.enabled ? PluginPalette.color_font_disabled : PluginPalette.color_font_primary
			}
		}

		MouseArea {
			anchors.fill: parent
			enabled: button.enabled
			onClicked: button.tapped()
		}
	}

	// One of the ten speed segments: filled up to the speed the fan runs at.
	component Segment: Item {
		id: segment

		property bool lit
		signal tapped

		Rectangle {
			anchors.fill: parent
			anchors.margins: 2
			radius: 4
			color: !segment.enabled ? Qt.alpha(PluginPalette.color_font_disabled, 0.4)
				: segment.lit ? PluginPalette.color_brand : Qt.alpha(PluginPalette.color_font_secondary, 0.25)
		}

		MouseArea {
			anchors.fill: parent
			enabled: segment.enabled
			onClicked: segment.tapped()
		}
	}

	// A control's name, as renamed in the switch pane if it was. base: the fan's serviceUid.
	component OutputName: QtObject {
		property string base
		property string key
		readonly property string text: custom.valid && custom.value ? custom.value : name.valid ? name.value : key
		readonly property PluginDataItem name: PluginDataItem { uid: base + "/SwitchableOutput/" + key + "/Name" }
		readonly property PluginDataItem custom: PluginDataItem {
			uid: base + "/SwitchableOutput/" + key + "/Settings/CustomName"
		}
	}

	// One fan: its name and what it does, and its controls. A delegate of the fans' model: index
	// 0 is the first fan by name; serviceUid and name come from the model.
	component FanPanel: Rectangle {
		id: panel

		required property int index
		required property string serviceUid
		required property string name
		readonly property int fanIndex: index
		readonly property string title: name

		readonly property bool connected: connectedItem.valid && connectedItem.value === 1
		readonly property bool running: onItem.valid && onItem.value === 1
		readonly property bool open: lidItem.valid && lidItem.value === 1
		readonly property int direction: directionItem.valid ? directionItem.value : -1
		readonly property int speed: speedItem.valid ? speedItem.value : 0
		readonly property var directionLabels: directionLabelsItem.valid && directionLabelsItem.value
			? directionLabelsItem.value : []
		// What the driver says when the fan is not connected ("Geen verbinding"), and what can
		// still be done then, in the card language.
		readonly property string offlineText: offlineTextItem.valid && offlineTextItem.value
			? offlineTextItem.value : "—"
		readonly property string offlineHint: offlineHintItem.valid && offlineHintItem.value
			? offlineHintItem.value : ""
		// What the fan does, as its row on the card says it: "Afzuigen 80 %", "Uit", "Automatisch".
		readonly property string status: {
			if (!connected) {
				return offlineText
			}
			if (modeItem.valid && modeItem.value === 1) {
				const modeLabels = modeLabelsItem.valid && modeLabelsItem.value ? modeLabelsItem.value : []
				return modeLabels[1] ?? PluginWords.auto
			}
			if (!running) {
				return PluginWords.off
			}
			return ((directionLabels[direction] ?? "") + " " + (speedItem.valid ? speed + " %" : "")).trim()
		}

		// A tap writes the new value, as a touch on the switch card does; what is already so is
		// not sent again. Without connection the buttons are disabled, so nothing is tapped, and
		// the panel says so: the top line in the warning colour, the hint below the buttons.
		function write(dataItem, value) {
			if (!(dataItem.valid && dataItem.value === value)) {
				dataItem.setValue(value)
			}
		}

		objectName: "panel" + index
		radius: 12
		color: PluginPalette.color_background_secondary

		Column {
			id: rows

			readonly property real inner: width

			anchors {
				fill: parent
				margins: 12
			}
			spacing: 8

			Item {
				width: rows.width
				height: 32

				PluginLabel {
					anchors.left: parent.left
					anchors.verticalCenter: parent.verticalCenter
					text: panel.title
					fontSize: PluginPalette.font_size_medium
					color: panel.connected ? PluginPalette.color_font_primary : PluginPalette.color_font_disabled
				}

				PluginLabel {
					objectName: "status" + panel.fanIndex
					anchors.right: parent.right
					anchors.verticalCenter: parent.verticalCenter
					text: panel.status
					fontSize: PluginPalette.font_size_medium
					color: panel.connected ? PluginPalette.color_font_secondary : PluginPalette.color_warning
				}
			}

			Row {
				width: rows.width
				height: 56
				spacing: 8

				IconButton {
					objectName: "motor" + panel.fanIndex
					width: (rows.width - 8) / 2
					height: parent.height
					enabled: panel.connected
					icon: Qt.resolvedUrl("icon_power.svg")
					label: fanName.text
					lit: panel.running
					onTapped: panel.write(onItem, panel.running ? 0 : 1)
				}

				IconButton {
					objectName: "lid" + panel.fanIndex
					width: (rows.width - 8) / 2
					height: parent.height
					enabled: panel.connected
					icon: Qt.resolvedUrl(panel.open ? "icon_lid_open.svg" : "icon_lid_closed.svg")
					label: lidName.text
					lit: panel.open
					onTapped: panel.write(lidItem, panel.open ? 0 : 1)
				}
			}

			// Not connected: in place of Richting and Snelheid, what can still be done.
			Item {
				width: rows.width
				height: 96
				visible: !panel.connected

				PluginLabel {
					objectName: "offline" + panel.fanIndex
					anchors.centerIn: parent
					width: parent.width - 24
					text: panel.offlineHint
					fontSize: PluginPalette.font_size_medium
					color: PluginPalette.color_font_secondary
					horizontalAlignment: Text.AlignHCenter
					wrapMode: Text.WordWrap
				}
			}

			// Richting: the two directions side by side; the one the fan blows is lit.
			Row {
				objectName: "dirRow" + panel.fanIndex
				width: rows.width
				height: 48
				spacing: 8
				visible: panel.running && panel.connected

				Repeater {
					model: 2

					delegate: IconButton {
						required property int index

						objectName: "dir" + panel.fanIndex + "_" + (index + 1)
						width: (rows.width - 8) / 2
						height: 48
						enabled: panel.connected
						icon: Qt.resolvedUrl(index === 0 ? "icon_intake.svg" : "icon_exhaust.svg")
						label: panel.directionLabels[index] ?? ""
						lit: panel.direction === index
						onTapped: panel.write(directionItem, index)
					}
				}
			}

			// Snelheid: ten segments, 10 % each; a tap sets the speed of that segment.
			Row {
				objectName: "speedRow" + panel.fanIndex
				width: rows.width
				height: 44
				visible: panel.running && panel.connected

				Repeater {
					model: 10

					delegate: Segment {
						required property int index

						objectName: "speed" + panel.fanIndex + "_" + (index + 1)
						width: rows.width / 10
						height: 44
						enabled: panel.connected
						lit: panel.speed >= (index + 1) * 10
						onTapped: panel.write(speedItem, (index + 1) * 10)
					}
				}
			}
		}

		PluginDataItem { id: connectedItem; uid: panel.serviceUid + "/Connected" }
		PluginDataItem { id: offlineTextItem; uid: panel.serviceUid + "/MaxxFan/OfflineText" }
		PluginDataItem { id: offlineHintItem; uid: panel.serviceUid + "/MaxxFan/OfflineHint" }
		PluginDataItem { id: onItem; uid: panel.serviceUid + "/SwitchableOutput/fan/State" }
		PluginDataItem { id: lidItem; uid: panel.serviceUid + "/SwitchableOutput/lid/State" }
		PluginDataItem { id: directionItem; uid: panel.serviceUid + "/SwitchableOutput/direction/Dimming" }
		PluginDataItem { id: directionLabelsItem; uid: panel.serviceUid + "/SwitchableOutput/direction/Settings/Labels" }
		PluginDataItem { id: speedItem; uid: panel.serviceUid + "/SwitchableOutput/speed/Dimming" }
		PluginDataItem { id: modeItem; uid: panel.serviceUid + "/SwitchableOutput/mode/Dimming" }
		PluginDataItem { id: modeLabelsItem; uid: panel.serviceUid + "/SwitchableOutput/mode/Settings/Labels" }
		OutputName { id: fanName; base: panel.serviceUid; key: "fan" }
		OutputName { id: lidName; base: panel.serviceUid; key: "lid" }
	}

	Flickable {
		objectName: "scroller"
		anchors.fill: parent
		contentHeight: content.height
		interactive: contentHeight > height
		clip: true

		Column {
			id: content

			x: root.margin
			y: root.edge
			width: root.width - 2 * root.margin
			height: implicitHeight + 2 * root.edge
			spacing: root.gap

			Grid {
				id: tiles

				readonly property int tileCount: root.presetKeys.length + 2  // and Aangepast, Onderhoud
				readonly property real tileWidth: (width - spacing * (columns - 1)) / columns
				readonly property real labelScale: {
					let smallest = 1
					for (const child of children) {
						if (child.fit !== undefined) {
							smallest = Math.min(smallest, child.fit)
						}
					}
					return smallest
				}

				width: content.width
				columns: root.portrait ? Math.ceil(tileCount / 2) : tileCount
				spacing: 6
				visible: root.presetsUid.length > 0

				Repeater {
					model: root.presetKeys

					delegate: Tile {
						required property var modelData

						key: modelData
						width: tiles.tileWidth
						height: root.tileHeight
						labelScale: tiles.labelScale
						icon: root.iconFor(modelData)
						label: root.presetLabel(modelData)
						lit: root.activeKey === modelData
						// The driver refuses a preset while none of its fans is connected.
						enabled: root.anyFanConnected
						onTapped: root.choose(modelData)
					}
				}

				// Lit when no preset is on; it only says so: the fans are all on this page.
				Tile {
					key: "custom"
					width: tiles.tileWidth
					height: root.tileHeight
					labelScale: tiles.labelScale
					icon: Qt.resolvedUrl("icon_custom.svg")
					label: root.customText
					lit: root.activeKey.length === 0
				}

				Tile {
					key: "more"
					width: tiles.tileWidth
					height: root.tileHeight
					labelScale: tiles.labelScale
					icon: Qt.resolvedUrl("icon_more.svg")
					label: root.toolsTitle
					onTapped: tools.click()
				}
			}

			Grid {
				id: panelGrid

				width: content.width
				columns: root.portrait ? 1 : 2
				spacing: root.gap

				Repeater {
					id: panels

					onItemAdded: root.fanPanels = root.listed(count, i => itemAt(i))
					onItemRemoved: (index, item) => root.fanPanels = root.fanPanels.filter(p => p !== item)
					model: PluginDeviceModel {
						serviceTypes: ["switch"]
						requiredPaths: ["MaxxFan/Fan"]
					}

					delegate: FanPanel {
						width: (panelGrid.width - panelGrid.spacing * (panelGrid.columns - 1)) / panelGrid.columns
						height: root.panelHeight
					}
				}
			}
		}
	}

	// Not shown: the Onderhoud tile opens the page with Opslaan als and Reset through it. A
	// PluginItemListView fills its parent and takes every tap there, also where it shows nothing:
	// on the page itself it made all buttons dead on the Pi (v2.15~1 to v2.15~3). So it sits in an
	// invisible item without a size; click() works all the same.
	Item {
		visible: false

		PluginItemListView {
			PluginListNavigation {
				id: tools

				objectName: "tools"
				preferredVisible: false
				text: root.toolsTitle
				pageUrl: Qt.resolvedUrl("MaxxFanBridge_Tools.qml")
				pageProperties: ({ presetsUid: root.presetsUid, title: root.toolsTitle })
			}
		}
	}

	PluginDataItem {
		id: chooser
	}

	PluginDeviceModel {
		id: presetServices

		serviceTypes: ["switch"]
		requiredPaths: ["MaxxFan/PresetKeys"]
	}

	PluginDataItem {
		id: presetKeysItem

		uid: root.presetsUid.length > 0 ? root.presetsUid + "/MaxxFan/PresetKeys" : ""
	}

	PluginDataItem {
		id: customTextItem

		uid: root.presetsUid.length > 0 ? root.presetsUid + "/MaxxFan/CustomText" : ""
	}

	PluginDataItem {
		id: toolsGroupItem

		uid: root.presetsUid.length > 0 ? root.presetsUid + "/SwitchableOutput/save/Settings/Group" : ""
	}

	// Each preset: whether it is on, and its name (as renamed in the switch pane, if it was).
	Instantiator {
		id: presets

		model: root.presetKeys
		onObjectAdded: root.presetObjects = root.listed(count, i => objectAt(i))
		onObjectRemoved: (index, object) => root.presetObjects = root.presetObjects.filter(o => o !== object)
		delegate: QtObject {
			required property var modelData

			readonly property string key: modelData
			readonly property bool on: state.valid && state.value === 1
			readonly property string label: customName.valid && customName.value ? customName.value
				: name.valid ? name.value : key

			readonly property PluginDataItem state: PluginDataItem {
				uid: root.presetsUid + "/SwitchableOutput/" + modelData + "/State"
			}
			readonly property PluginDataItem name: PluginDataItem {
				uid: root.presetsUid + "/SwitchableOutput/" + modelData + "/Name"
			}
			readonly property PluginDataItem customName: PluginDataItem {
				uid: root.presetsUid + "/SwitchableOutput/" + modelData + "/Settings/CustomName"
			}
		}
	}
}
