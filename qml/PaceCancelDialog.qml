// PaceCancelDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
	id: stopConfirm
	objectName: "stopConfirmDialog"
	parent: Overlay.overlay
	anchors.centerIn: parent
	title: qsTr( "Stop PACE?" )
	modal: true
	focus: true
	closePolicy: Popup.CloseOnEscape
	width: 420                             // fixed, so the wrapping text below can't feed back into the dialog's size

	contentItem: Label {
		padding: 4
		wrapMode: Text.WordWrap
		text: qsTr( "Stop the running PACE extraction?\n\nScreenshots and data collected so far will be kept in the inspection folder." )
	}

	footer: DialogButtonBox {
		Button {
			objectName: "stopConfirmKeepButton"
			text: qsTr( "Keep running" )
			DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
		}
		Button {
			objectName: "stopConfirmStopButton"
			text: qsTr( "Stop PACE" )
			DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
		}
	}

	onAccepted: if( typeof bridge !== "undefined" ) bridge.stop_pace()
}
