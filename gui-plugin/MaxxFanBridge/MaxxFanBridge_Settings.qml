/*
** MaxxFanBridge: the plugin's own row in Settings, Integrations, UI plugins opens this page. It
** shows the version of the driver that is running now, or "—" when the driver does not run.
*/

import QtQuick
import Victron.GuiPlugins

PluginPage {
	id: root

	PluginItemListView {
		PluginListText {
			text: PluginWords.firmware_version
			secondaryText: versionItem.valid && versionItem.value ? "v" + versionItem.value : "—"
		}
	}

	PluginDeviceModel {
		id: fans

		serviceTypes: ["switch"]
		requiredPaths: ["MaxxFan/Fan"]
	}

	// Every fan's service comes from the same driver, so any one of them tells.
	PluginDataItem {
		id: versionItem

		uid: fans.count > 0 ? fans.serviceUidAt(0) + "/FirmwareVersion" : ""
	}
}
