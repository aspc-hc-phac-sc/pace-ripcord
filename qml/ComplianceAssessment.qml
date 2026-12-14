// ComplianceAssessment.qml
// Reusable component combining a checkbox and conditional text area for compliance assessments
import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

ColumnLayout {
    id: assessmentRoot
    spacing: 4
    width: parent.width
    
    // Properties to configure each instance
    property string assessmentId: ""           // e.g., "tvpa30.1"
    property string label: ""                  // e.g., "<b>(1)</b>: TVPA 30.1 - A2Y"
    property string commentPlaceholder: ""     // e.g., "Appeal to youth Notes"
    property int commentHeight: 80             // Height of text area when visible
    
    // Access to bridge (passed from parent)
    property var bridge: null
    
    CheckBox {
        id: checkbox
        text: assessmentRoot.label
        checked: assessmentRoot.bridge ? assessmentRoot.bridge.get_checkbox(assessmentRoot.assessmentId) : false
        
        onCheckedChanged: {
            if (assessmentRoot.bridge) {
                assessmentRoot.bridge.set_checkbox(assessmentRoot.assessmentId, checked)
            }
        }
    }
    
    TextArea {
        id: commentArea
        Layout.fillWidth: true
        visible: checkbox.checked
        placeholderText: assessmentRoot.commentPlaceholder
        text: assessmentRoot.bridge ? assessmentRoot.bridge.get_text(assessmentRoot.assessmentId + "_comment") : ""
        wrapMode: TextArea.Wrap
        implicitHeight: assessmentRoot.commentHeight
        
        onEditingFinished: {
            // Return focus to parent (sidepanel)
            if (parent && parent.parent) {
                parent.parent.forceActiveFocus()
            }
        }
        
        onTextChanged: {
            if (assessmentRoot.bridge) {
                assessmentRoot.bridge.set_text(assessmentRoot.assessmentId + "_comment", text)
            }
        }
        
        background: Rectangle {
            color: "white"
            border.color: "#cccccc"
            border.width: 1
            radius: 2
        }
    }
    
    // Method to update from bridge signals (called from Connections in Main.qml)
    function updateFromBridge(name, value) {
        if (name === assessmentRoot.assessmentId) {
            checkbox.checked = value
            commentArea.visible = value
            if (value) {
                commentArea.forceActiveFocus()
            }
        } else if (name === assessmentRoot.assessmentId + "_comment") {
            commentArea.text = value
        }
    }
}
