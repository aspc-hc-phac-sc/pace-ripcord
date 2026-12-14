// DafDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
    id: dafDialog 
    title: qsTr( "Generate DAF" )
    
    signal dafSubmitted(string establishment, string inspector, int cutoff)
    
    modal: true
    standardButtons: Dialog.NoButton

	parent: Overlay.overlay

	onOpened: {
		if ( bridge.last_inspector) {
			inspector.text = bridge.last_inspector
		}
		if ( bridge.last_establishment ) {
			establishment.text = bridge.last_establishment
		}
	}

    Column {
        spacing: 10
        padding: 12
        width: 475

        TextField {
            width: parent.width
            id: establishment
            placeholderText: qsTr( "Establishment" )
        }

        TextField {
            width: parent.width
            id: inspector 
            placeholderText: qsTr( "Inspector" )
        }

        Row {
            spacing: 8
            Label { 
                text: qsTr( "N=\nInclude N assessments (0 = include all assessments)" ) 
            }
            SpinBox {
                id: assessmentCutoff
                from: 0 
                to: 10000
                value: 0
				editable: true
            }
        }
        
        Row {
            spacing: 10

            Button {
                text: qsTr( "Submit" )
                onClicked: { 
                    dafSubmitted(establishment.text, inspector.text, assessmentCutoff.value)
                    dafDialog.close()
                }
            }

            Button {
                text: qsTr( "Cancel" )
                onClicked: dafDialog.close()
            }
        }
    }
}
