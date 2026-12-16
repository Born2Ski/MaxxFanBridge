// Stand-in for how gui-v2 1.4.6 shows a navigation page (components/SwipePageModel.qml): in a page
// of its SwipeView, by a Loader that creates it in the background once it is the current page.
import QtQuick
import QtQuick.Controls
Item {
	id: host
	property url page
	width: 800
	height: 352
	SwipeView {
		id: view
		anchors.fill: parent
		Item {}
		FocusScope {
			id: wrapper
			Loader {
				objectName: "loader"
				anchors.fill: parent
				focus: true
				asynchronous: true
				active: wrapper.SwipeView.isCurrentItem
				source: host.page
			}
		}
		Item {}
	}
	Component.onCompleted: {
		view.contentItem.highlightMoveDuration = 0
		view.setCurrentIndex(1)
	}
}
