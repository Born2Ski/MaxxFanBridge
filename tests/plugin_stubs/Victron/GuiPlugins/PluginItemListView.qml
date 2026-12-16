import QtQuick
import QtQml.Models
// Stand-in built as gui-v2 1.4.6's: a scrolling list that fills its parent. Like the real one it
// takes every touch on its area, also where it shows nothing, from whatever lies below it.
FocusScope {
	id: root
	default property list<Item> items
	width: parent?.width ?? 0
	height: parent?.height ?? 0
	focus: true
	ListView {
		width: parent.width
		height: parent.height
		boundsBehavior: Flickable.StopAtBounds
		model: ObjectModel { id: itemModel }
	}
	Component.onCompleted: {
		for (let i = 0; i < root.items.length; ++i) {
			itemModel.append(root.items[i])
		}
	}
}
