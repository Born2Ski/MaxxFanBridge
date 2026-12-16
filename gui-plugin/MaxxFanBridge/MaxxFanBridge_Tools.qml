/*
** MaxxFanBridge: Onderhoud, opened from the last tile of the Ventilatie page. The same two
** controls as the Onderhoud card in the switch pane: Opslaan als (store what the fans show into
** a preset) and Reset: kalibreren (every fan off with its lid closed for sure).
*/

import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	property string presetsUid  // set by the page: com.victronenergy.switch.maxxfan_presets

	// The menu as the driver gives it: "—", then the presets in config.ini order.
	readonly property var saveLabels: saveLabelsItem.valid && saveLabelsItem.value ? saveLabelsItem.value : []

	function out(key, leaf) {
		return root.presetsUid + "/SwitchableOutput/" + key + "/" + leaf
	}

	// A control's name, as renamed in the switch pane if it was.
	component OutputName: QtObject {
		property string base
		property string key
		readonly property string text: custom.valid && custom.value ? custom.value : name.valid ? name.value : key
		readonly property PluginDataItem name: PluginDataItem { uid: base + "/SwitchableOutput/" + key + "/Name" }
		readonly property PluginDataItem custom: PluginDataItem {
			uid: base + "/SwitchableOutput/" + key + "/Settings/CustomName"
		}
	}

	PluginItemListView {
		// Picking a preset stores the fans into it; the driver then puts the menu back on "—".
		PluginListRadioButtonGroup {
			text: saveName.text
			dataItem.uid: root.out("save", "Dimming")
			optionModel: root.saveLabels.slice(1).map((label, index) => ({ display: label, value: index + 1 }))
			defaultSecondaryText: root.saveLabels[0] ?? ""
			writeAccessLevel: PluginAccessLevel.User
		}

		PluginListButton {
			text: resetName.text
			secondaryText: PluginWords.reset
			writeAccessLevel: PluginAccessLevel.User
			onClicked: resetItem.setValue(1)
		}
	}

	PluginDataItem { id: saveLabelsItem; uid: root.out("save", "Settings/Labels") }
	PluginDataItem { id: resetItem; uid: root.out("reset", "State") }
	OutputName { id: saveName; base: root.presetsUid; key: "save" }
	OutputName { id: resetName; base: root.presetsUid; key: "reset" }
}
