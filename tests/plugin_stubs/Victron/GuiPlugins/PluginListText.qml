import QtQuick
// Stand-in: a read-only row; by default secondaryText is the value of dataItem.
ListRow {
	id: root
	readonly property PluginDataItem dataItem: PluginDataItem {}
	secondaryText: root.dataItem.valid ? root.dataItem.value : ""
}
