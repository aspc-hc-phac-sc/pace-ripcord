// LogConsole.qml
import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Rectangle {
	id: logConsole
	objectName: "logConsole" // ?

	property bool expanded: false
	property real expandedHeight: 180
	property real minExpandedHeight: 90
	property real maxExpandedHeight: 600
	property int maxLines: 5000
	property bool autoExpandOnPace: true

	readonly property real headerHeight: 30
	readonly property int lineCount: lines.count
	readonly property bool followTail: logView.followTail
	property string lastText: ""
	property string lastLevel: "INFO"
	readonly property string paceStatus: ( typeof bridge !== "undefined" && bridge.pace_status ) ? bridge.pace_status : "idle"

	readonly property string monoFamily: "Consolas"

	function toggle() { expanded = !expanded }

	function levelColor( level ) {
		if( level === "ERROR" || level === "CRITICAL" ) return "#f47067"
		if( level === "WARNING" ) return "#e5c07b"
		if( level === "DEBUG" ) return "#8b949e"
		return "#d4d4d4"
	}

	function appendLine( time, level, text ) {
		lines.append( { "time": time, "level": level, "text": text } )
		if( lines.count > maxLines ) {
			lines.remove( 0, lines.count - maxLines )
		}
		lastText = text
		lastLevel = level
		Qt.callLater( logView.scrollToEnd )
	}

	function clear() {
		lines.clear()
		lastText = ""
		lastLevel = "INFO"
		logView.followTail = true
		if( typeof bridge !== "undefined" ) bridge.clear_log()
	}

	implicitHeight: expanded ? Math.max( headerHeight, Math.min( expandedHeight, maxExpandedHeight ) ) : headerHeight
	Behavior on implicitHeight {
		enabled: !resizeArea.pressed
		NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
	}

	color: "#1e1e1e"
	border.color: "#cccccc"
	border.width: 1
	radius: 4
	clip: true

	ListModel { id: lines }

	component HeaderButton: AbstractButton {
		property bool danger: false
		focusPolicy: Qt.NoFocus
		hoverEnabled: true
		implicitHeight: 20
		implicitWidth: contentItem.implicitWidth + 16
		contentItem: Text {
			text: parent.text
			color: ( parent.hovered || parent.danger ) ? "#ffffff" : "#c8c8c8"
			horizontalAlignment: Text.AlignHCenter
			verticalAlignment: Text.AlignVCenter
		}
		background: Rectangle {
			radius: 3
			color: parent.danger
				? ( parent.pressed ? "#8e1f1f" : ( parent.hovered ? "#c62828" : "#a32a2a" ) )
				: ( parent.pressed ? "#555555" : ( parent.hovered ? "#444444" : "#383838" ) )
			border.color: parent.danger ? "#c94a4a" : "#4a4a4a"
		}
	}

	Rectangle {
		id: header
		anchors { left: parent.left; right: parent.right; top: parent.top }
		height: logConsole.headerHeight
		color: "#2b2b2b"
		radius: 4

		MouseArea {
			anchors.fill: parent
			cursorShape: Qt.PointingHandCursor
			onClicked: logConsole.toggle()
		}

		RowLayout {
			anchors.fill: parent
			anchors.leftMargin: 10
			anchors.rightMargin: 8
			spacing: 8

			Canvas {
				id: chevron
				Layout.preferredWidth: 10
				Layout.preferredHeight: 10
				rotation: logConsole.expanded ? 90 : 0
				Behavior on rotation { NumberAnimation { duration: 150 } }
				onPaint: {
					var ctx = getContext( "2d" )
					ctx.reset()
					ctx.fillStyle = "#bbbbbb"
					ctx.beginPath()
					ctx.moveTo( 2, 0 )
					ctx.lineTo( 9, 5 )
					ctx.lineTo( 2, 10 )
					ctx.closePath()
					ctx.fill()
				}
			}

			Text {
				text: "Console"
				color: "#e0e0e0"
				font.pixelSize: 12
				font.bold: true
			}

			// PACE status: idle / running (pulsing) / finished / failed
			Rectangle {
				id: statusPill
				objectName: "consoleStatus"
				property color tone: logConsole.paceStatus === "running" ? "#4a9eff"
					: logConsole.paceStatus === "stopping" ? "#e5c07b"
					: logConsole.paceStatus === "cancelled" ? "#e5c07b"
				    : logConsole.paceStatus === "done" ? "#4caf50"
				    : logConsole.paceStatus === "failed" ? "#f47067" : "#8b949e"
				property string label: logConsole.paceStatus === "running" ? "PACE running"
					: logConsole.paceStatus === "stopping" ? "PACE stopping"
					: logConsole.paceStatus === "cancelled" ? "PACE cancelled"
				    : logConsole.paceStatus === "done" ? "PACE finished"
				    : logConsole.paceStatus === "failed" ? "PACE failed" : "PACE idle"
				Layout.preferredHeight: 18
				Layout.preferredWidth: statusRow.implicitWidth + 16
				radius: 9
				color: "transparent"
				border.color: tone
				border.width: 1

				Row {
					id: statusRow
					anchors.centerIn: parent
					spacing: 5

					Rectangle {
						id: statusDot
						width: 7; height: 7; radius: 3.5
						anchors.verticalCenter: parent.verticalCenter
						color: statusPill.tone
						SequentialAnimation on opacity {
							running: logConsole.paceStatus === "running" || logConsole.paceStatus === "stopping"
							loops: Animation.Infinite
							alwaysRunToEnd: true
							NumberAnimation { to: 0.2; duration: 600 }
							NumberAnimation { to: 1.0; duration: 600 }
						}
					}
					Text {
						text: statusPill.label
						color: statusPill.tone
						font.pixelSize: 11
					}
				}
			}

			HeaderButton {
				objectName: "consoleStopButton"
				danger: true
				visible: logConsole.paceStatus === "running" || logConsole.paceStatus === "stopping"
				text: logConsole.paceStatus === "stopping" ? "Stopping..." : "Stop PACE"
				onClicked: {
					if( logConsole.paceStatus === "stopping" ) {
						if( typeof bridge !== "undefined" ) bridge.stop_pace()
					} else {
						stopConfirm.open()
					}
				}
			}

			// latest message (only while collapsed, so the bar still shows progress)
			Text {
				objectName: "consoleLastLine"
				Layout.fillWidth: true
				text: logConsole.expanded ? "" : logConsole.lastText.split( "\n" )[ 0 ]
				color: logConsole.levelColor( logConsole.lastLevel )
				font.family: logConsole.monoFamily
				font.pixelSize: 11
				elide: Text.ElideRight
				textFormat: Text.PlainText
			}

			Text {
				visible: logConsole.expanded
				text: lines.count + ( lines.count === 1 ? " line" : " lines" )
				color: "#8b949e"
				font.pixelSize: 11
			}

			HeaderButton {
				id: copyButton
				objectName: "consoleCopyButton"
				visible: logConsole.expanded
				text: copiedTimer.running ? "Copied" : "Copy"
				onClicked: {
					if( typeof bridge !== "undefined" ) bridge.copy_log()
					copiedTimer.restart()
				}
				Timer { id: copiedTimer; interval: 1500 }
			}

			HeaderButton {
				objectName: "consoleClearButton"
				visible: logConsole.expanded
				text: "Clear"
				onClicked: logConsole.clear()
			}
		}
	}

	//--- log lines ----
	ListView {
		id: logView
		objectName: "consoleView"
		anchors { left: parent.left; right: parent.right; top: header.bottom; bottom: parent.bottom }
		anchors.margins: 6
		model: lines
		clip: true
		focus: false
		activeFocusOnTab: false
		boundsBehavior: Flickable.StopAtBounds
		flickableDirection: Flickable.VerticalFlick

		// stay pinned to the newest line unless the user scrolls up to read
		property bool followTail: true
		property bool _autoScrolling: false

		function scrollToEnd() {
			if( !followTail ) return
			_autoScrolling = true
			positionViewAtEnd()
			_autoScrolling = false
		}

		onContentYChanged: {
			if( !_autoScrolling && moving ) followTail = atYEnd
		}
		onMovementEnded: followTail = atYEnd
		onHeightChanged: Qt.callLater( scrollToEnd )

		ScrollBar.vertical: ScrollBar {
			policy: ScrollBar.AsNeeded
			onPressedChanged: if( !pressed ) logView.followTail = logView.atYEnd
		}

		delegate: Item {
			width: ListView.view.width - 12
			height: Math.max( timeText.implicitHeight, msgText.implicitHeight ) + 1

			Text {
				id: timeText
				width: 62
				text: model.time
				color: "#6e7681"
				font.family: logConsole.monoFamily
				font.pixelSize: 11
			}
			Text {
				id: msgText
				anchors.left: timeText.right
				anchors.right: parent.right
				text: model.text
				color: logConsole.levelColor( model.level )
				font.family: logConsole.monoFamily
				font.pixelSize: 11
				wrapMode: Text.WrapAnywhere
				textFormat: Text.PlainText
			}
		}
	}

	Text {
		anchors.centerIn: logView
		visible: logConsole.expanded && lines.count === 0
		text: "No messages yet. PACE progress will appear here when an extraction runs."
		color: "#6e7681"
		font.pixelSize: 12
	}

	HeaderButton {
		objectName: "consoleJumpButton"
		anchors { right: parent.right; bottom: parent.bottom; rightMargin: 22; bottomMargin: 10 }
		visible: logConsole.expanded && !logView.followTail
		text: "Jump to latest"
		onClicked: {
			logView.followTail = true
			logView.scrollToEnd()
		}
	}

	// drag the top edge to resize (only while expanded)
	MouseArea {
		id: resizeArea
		anchors { left: parent.left; right: parent.right; top: parent.top }
		height: 5
		visible: logConsole.expanded
		cursorShape: Qt.SizeVerCursor
		property real startY: 0
		property real startHeight: 0
		onPressed: function( mouse ) {
			startY = mapToItem( null, mouse.x, mouse.y ).y
			startHeight = logConsole.height
		}
		onPositionChanged: function( mouse ) {
			if( !pressed ) return
			var dy = mapToItem( null, mouse.x, mouse.y ).y - startY
			logConsole.expandedHeight = Math.max( logConsole.minExpandedHeight,
												  Math.min( logConsole.maxExpandedHeight, startHeight - dy ) )
		}
	}

	PaceCancelDialog {
		id: stopConfirm
	}

	Connections {
		target: typeof bridge !== "undefined" ? bridge : null
		function onLogMessage( time, level, text ) {
			logConsole.appendLine( time, level, text )
		}
		function onPaceStatusChange( status ) {
			if( status === "running" && logConsole.autoExpandOnPace ) {
				logConsole.expanded = true
			}
		}
	}

	Component.onCompleted: {
		if( typeof bridge !== "undefined" ) {
			var history = bridge.log_history()
			for( var i = 0; i < history.length; i++ ) {
				appendLine( history[ i ].time, history[ i ].level, history[ i ].text )
			}
		}
	}
}
