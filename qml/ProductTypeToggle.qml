// ProductTypeToggle.qml - Switch-style toggle for Tobacco/Vaping selection
import QtQuick 2.15
import QtQuick.Controls 2.15

Rectangle {
    id: toggleRoot
    width: 200
    height: 36
    radius: 18
    color: "#e0e0e0"
    border.color: "#999999"
    border.width: 1

    property string selectedType: "vaping"  // Default to vaping
    
    signal typeChanged(string newType)

    // Background highlight that slides between positions
    Rectangle {
        id: highlightRect
        width: parent.width / 2
        height: parent.height - 4
        radius: 16
        color: "#4CAF50"
        y: 2
        
        x: selectedType === "vaping" ? 2 : parent.width / 2 - 2
        
        Behavior on x {
            NumberAnimation {
                duration: 200
                easing.type: Easing.InOutQuad
            }
        }
    }

    // Vaping label (left side)
    Text {
        id: vapingLabel
        text: "Vaping"
        anchors.left: parent.left
        anchors.leftMargin: 0
        width: parent.width / 2
        height: parent.height
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.pixelSize: 14
        font.bold: selectedType === "vaping"
        color: selectedType === "vaping" ? "#ffffff" : "#666666"
        z: 2
    }

    // Tobacco label (right side)
    Text {
        id: tobaccoLabel
        text: "Tobacco"
        anchors.right: parent.right
        anchors.rightMargin: 0
        width: parent.width / 2
        height: parent.height
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.pixelSize: 14
        font.bold: selectedType === "tobacco"
        color: selectedType === "tobacco" ? "#ffffff" : "#666666"
        z: 2
    }

    // Single MouseArea covering entire toggle - toggles on any click
    MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            // Toggle between states
            if (selectedType === "vaping") {
                selectedType = "tobacco"
                typeChanged("tobacco")
            } else {
                selectedType = "vaping"
                typeChanged("vaping")
            }
        }
    }
}
