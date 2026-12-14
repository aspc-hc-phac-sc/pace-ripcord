// ContactDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
	id: contactDialog
	title: qsTr( "Help & Contact" )
	modal: true
	standardButtons: Dialog.Ok
	parent: Overlay.overlay
	width: 400

	contentItem: Column {
		spacing: 15
		padding: 20

		Label {
			text: "PACE/RIPCORD Help"
			font.bold: true
			font.pixelSize: 16
		}

		Label {
            text: "Rapid Image Processor for Compliance Operations Review and Decision"
            wrapMode: Text.WordWrap
            width: parent.width
            color: "#666"
        }
        
        Rectangle {
            width: parent.width
            height: 1
            color: "#cccccc"
        }
        
        Label {
            text: "Need Help?"
            font.bold: true
        }
        
        Label {
            text: "If you're experiencing issues or have questions about RIPCORD or PACE, please contact:"
            wrapMode: Text.WordWrap
            width: parent.width
        }
        
        Label {
            text: "Email: <a href='mailto:logan.toll@hc-sc.gc.ca'>logan.toll@hc-sc.gc.ca</a>"
			wrapMode: Text.WordWrap
			width: parent.width
			textFormat: Text.RichText
			onLinkActivated: Qt.openUrlExternally(link)
			
			MouseArea {
				anchors.fill: parent
				acceptedButtons: Qt.NoButton
				cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor
			}
		}        
		
        Label {
            text: "Contact: Logan Toll"
            wrapMode: Text.WordWrap
            width: parent.width
        }
        
        Label {
            text: "Office of Compliance and Regulatory Affairs"
            wrapMode: Text.WordWrap
            width: parent.width
        }
        
        Rectangle {
            width: parent.width
            height: 1
            color: "#cccccc"
        }
        
        Label {
            text: "Version 0.2"
            color: "#999"
            font.pixelSize: 10
        }
    }
}
