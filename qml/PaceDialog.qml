// PaceDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
    id: paceDialog
    title: qsTr( "PACE Extraction" )
    
    signal paceSubmitted(string url, bool headless, bool testing, int cutoff, string inspector)
    
    modal: true
    standardButtons: Dialog.NoButton

	parent: Overlay.overlay

    Column {
        spacing: 10
        padding: 12
        width: 475

        TextField {
            width: parent.width
            id: urlField
            placeholderText: qsTr( "https://www.example.com" )
        }

		TextField {
			width: parent.width
			id: inspector
			placeholderText: qsTr( "Inspector Name" )
		}

        CheckBox {
            id: headlessMode
            text: qsTr( "Run in Headless Mode" )
        }

        CheckBox {
            id: testMode
            text: qsTr( "Testing" )
        }

        Row {
            spacing: 8
            Label { 
                text: qsTr( "N=\nTerminate after N pages (N = 0 means no premature cutoff)" ) 
            }
            SpinBox {
                id: pageCutoff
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
                    paceSubmitted(urlField.text, headlessMode.checked, testMode.checked, pageCutoff.value, inspector.text )
                    paceDialog.close()
                }
            }

            Button {
                text: qsTr( "Cancel" )
                onClicked: paceDialog.close()
            }
        }
    }
}
