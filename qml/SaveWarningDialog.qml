// SaveWarningDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
	id: saveWarningDialog
	title: qsTr( "Generate DAF" )
	modal: true
	standardButtons: Dialog.Ok | Dialog.Cancel

	property bool supressSaveWarning: false

	contentItem: Column {
		spacing: 12
		padding: 16
		
		Label {
			text: "Make sure you've saved your assessments first!\n\nHave you saved your work?"
			wrapMode: Text.WordWrap
		}

		CheckBox {
			id: supressSaveWarnignCheckbox
			text: "Don't show this again."
			checked: saveWarningDialog.supressSaveWarning
			onCheckedChanged: saveWarningDialog.supressSaveWarning = checked
		}
	}
	
	onAccepted: dafDialog.open()
}