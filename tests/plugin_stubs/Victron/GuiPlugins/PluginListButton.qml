import QtQuick
// Stand-in: a row with a push button; secondaryText is the button's text. click() as gui-v2's.
ListRow {
	id: root
	signal clicked
	function click() { if (interactive) clicked() }
	function checkWriteAccessLevel() { return true }
	MouseArea { anchors.fill: parent; onClicked: root.click() }
}
