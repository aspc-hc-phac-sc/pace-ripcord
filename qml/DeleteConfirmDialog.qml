// DeleteConfirmDialog.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Dialog {
    id: deleteConfirm
    title: "Delete Image"
    
    property bool suppressWarning: false
    
    signal deleteConfirmed()
    
    modal: true
    focus: true
    standardButtons: Dialog.Ok | Dialog.Cancel

    contentItem: Column {
        spacing: 12
        padding: 16
        focus: true

        Label {
            text: "Are you sure you want to permanently delete this image?"
            wrapMode: Text.WordWrap
        }
        
        CheckBox {
            id: suppressWarningCheckbox
            checked: suppressWarning
            onCheckedChanged: suppressWarning = checked
            text: "Don't ask again"
        }
        
        Keys.onPressed: (event) => {
            if( event.key === Qt.Key_D || event.key === Qt.Key_Return ) {
                deleteConfirm.accept()
                event.accepted = true
            }
        }
    }

    onOpened: Qt.callLater( () => { 
        contentItem.forceActiveFocus()
    })

    onAccepted: deleteConfirmed()
}
