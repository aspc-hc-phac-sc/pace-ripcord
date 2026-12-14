import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import Qt5Compat.GraphicalEffects

ApplicationWindow {
	id: root
	width: 800
	height: 600
	visible: true
	title: "Ripcord"


	property bool suppressWarning: false

	//--- menu bar ----
	menuBar: MenuBar {
		Menu {
			title: qsTr( "File" )
			Action { text: "Open Data File"; onTriggered: bridge.load_dat() }
			Action { text: "Open Folder"; onTriggered: bridge.load_dir() }
			Action { text: "Open Image";  onTriggered: bridge.load_img() }
			Action { text: "Save Assessments"; onTriggered: bridge.save_data() }
			MenuSeparator {}
			Action { text: "Quit";        onTriggered: Qt.quit() }
		}
		Menu {
			title: qsTr( "Edit" )
			//Action { text: "Generate DAF"; onTriggered: dafDialog.open() }
			Action { text: "Generate DAF";
					 onTriggered: {
						 if( saveWarningDialog.supressSaveWarning ) {
							 dafDialog.open()
						 } else {
							 saveWarningDialog.open()
						 }
					 }
				   }
		}
		Menu {
			title: qsTr( "Navigate" )
			Action { text: "Previous"; onTriggered: bridge.prev_img() }
			Action { text: "Next";     onTriggered: bridge.next_img() }
		}
		Menu {
			title: qsTr( "View" )
			Action { text: "Zoom In (+)"; onTriggered: { viewpane.currentZoom + viewpane.zoomStep > viewpane.maxZoom ? viewpane.currentZoom = viewpane.maxZoom : viewpane.currentZoom += viewpane.zoomStep } }
			Action { text: "Zoom Out (-)"; onTriggered: { viewpane.currentZoom - viewpane.zoomStep < viewpane.minZoom ? viewpane.currentZoom = viewpane.minZoom : viewpane.currentZoom -= viewpane.zoomStep } }
			Action {
				text: "Reset View (=)";
				onTriggered: {
					viewpane.currentZoom = 1
					viewpane.panOffset.x = 0
					viewpane.panOffset.y = 0
					image.width = viewpane.width
					image.height = viewpane.height
				}
			}
			Action {
				text: "Show/Hide Console (Ctrl+L)"
				shortcut: "Ctrl+L"
				onTriggered: logConsole.toggle()
			}
		}
		Menu {
			title: qsTr( "PACE" )
			Action {
				text: "Begin PACE extraction"
				onTriggered: paceDialog.open()
			}
		}
		Menu {
			title: qsTr( "Help" )
			Action {
				text: "Help/Contact"
				onTriggered: { contactDialog.open() }
			}
			Action {
				text: "Enable Deletion Warning";
				onTriggered: { root.suppressWarning = false }
			}
			Action {
				text: "Enable Save Warning";
				onTriggered: { saveWarningDialog.supressSaveWarning = false }
			}
		}
		
	}

	//--- image deletion dialog
	DeleteConfirmDialog {
		id: deleteConfirm
		suppressWarning: root.suppressWarning
		onDeleteConfirmed: bridge.del_img()
	}

	PaceDialog {
		id: paceDialog
		onPaceSubmitted: function(url, headless, testing, cutoff, inspector) {
			bridge.run_pace(url, headless, testing, cutoff, inspector)
		}
	}

	SaveWarningDialog {
		id: saveWarningDialog
	}

	ContactDialog {
		id: contactDialog
	}

	DafDialog {
		id: dafDialog
		onDafSubmitted: function(establishment, inspector, cutoff) {
			bridge.generate_daf(establishment, inspector, cutoff)
		}
	}

	//--- main layout ----
	SplitView {
		id: main
		anchors.fill: parent
		orientation: Qt.Horizontal

		ColumnLayout {
			id: imageColumn
			spacing: 0
			SplitView.minimumWidth: Math.max( root.width * 0.7, 550 )
			SplitView.preferredWidth: Math.min( root.Width * 0.8, root.width - 150 )
			SplitView.maximumWidth: Math.min( root.width * 0.9, root.width - 150 )

			//--- main image viewer ----
			Rectangle {
				id: viewpane
				Layout.fillWidth: true
				Layout.fillHeight: true
				color: "#eeeeee"
				border.color: "#cccccc"
				border.width: 1
				radius: 4

				focus: true
				clip: true

				property real magZoom: 2.5
				property real minZoom: 0.25
				property real maxZoom: 5
				property real currentZoom: 1
				property real zoomStep: 0.25
				property point panOffset: Qt.point( 0, 0 )
				property point dragStart
				property point panStart
				
				// Track magnifier state
				property bool magnifierActive: false
				property real _lastMouseX: 0
				property real _lastMouseY: 0

				Image {
					id: watermark
					anchors.centerIn: parent  // Center in viewpane
					
					width: 300
					height: 300
					
					source: "OCRA Logo_Watermark.png"
					
					fillMode: Image.PreserveAspectFit
					opacity: 0.45
					
					smooth: true
					antialiasing: true
					
					z: 0  // Behind main image
				}

				Image {
					id: image
					anchors.margins: 5
					//width: viewpane.width
					//height: viewpane.height
					//fillMode: Image.PreserveAspectFit
					width: implicitWidth
					height: implicitHeight
					fillMode: Image.Pad
					scale: viewpane.currentZoom
					transformOrigin: Item.TopLeft
					source: bridge.img_paths.length > 0
						? bridge.img_paths[ bridge.index ]
						: ""
					x: parent.panOffset.x
					y: parent.panOffset.y
					
					property bool isReady: status === Image.Ready

					onStatusChanged: {
						if (status === Image.Ready) {
							// Calculate zoom
							var scaleW = viewpane.width / implicitWidth
							var scaleH = viewpane.height / implicitHeight
							var fitZoom = Math.min(scaleW, scaleH)
							var initialZoom = Math.max(fitZoom, 0.4)
							
							viewpane.currentZoom = Math.max(viewpane.minZoom, Math.min(initialZoom, viewpane.maxZoom))
							
							// Wait for scale to apply
							Qt.callLater(function() {
								var scaledWidth = implicitWidth * viewpane.currentZoom
								var scaledHeight = implicitHeight * viewpane.currentZoom
								
								var offsetX = 0
								var offsetY = 0

								if ( scaledWidth > viewpane.width ) {
									offsetX = 0
								} else {
									offsetX = ( viewpane.width - scaledWidth ) / 2
								}
								// Center horizontally
								//var offsetX = (viewpane.width - scaledWidth) / 2
								//	
								//// Top-align vertically
								//var offsetY = 0
								//
								//// If image is narrower than viewport, center it
								//// If image is wider than viewport, show center portion
								//if (scaledWidth > viewpane.width) {
								//	// Image wider than viewport - center it
								//	offsetX = (viewpane.width - scaledWidth) / 2
								//}
								
								viewpane.panOffset = Qt.point(offsetX, offsetY)
							})
						}
					}
				}

				Canvas {
					id: zoomLens
					width: 250
					height: 250
					visible: false
					z: 100

					onPaint: {
						var ctx = getContext("2d")
						ctx.reset()
						ctx.clearRect(0, 0, width, height)
						
						if (!image.isReady) return
						
						var imageWidth = image.implicitWidth
						var imageHeight = image.implicitHeight
						
						if (!imageWidth || !imageHeight) return
						
						var mx = viewpane._lastMouseX
						var my = viewpane._lastMouseY
						
						// Image bounds (scaled)
						var scaledWidth = imageWidth * viewpane.currentZoom
						var scaledHeight = imageHeight * viewpane.currentZoom
						var imageX = viewpane.panOffset.x
						var imageY = viewpane.panOffset.y
						
						// Mouse relative to image
						var relX = mx - imageX
						var relY = my - imageY
						
						if (relX < 0 || relY < 0 || relX > scaledWidth || relY > scaledHeight) {
							return
						}
						
						// Position in ORIGINAL image (0-1)
						var nx = relX / scaledWidth
						var ny = relY / scaledHeight
						
						// === KEY FIX: Calculate source rectangle ===
						// What portion of the ORIGINAL image to show
						var magFactor = viewpane.magZoom  // e.g., 2.5x
						var sourceW = (width / viewpane.currentZoom) / magFactor   // View 1/2.5 of width
						var sourceH = (height / viewpane.currentZoom) / magFactor  // View 1/2.5 of height
						
						// Center source rectangle on mouse position
						var sourceX = (nx * imageWidth) - (sourceW / 2)
						var sourceY = (ny * imageHeight) - (sourceH / 2)
						
						// Clamp to image bounds
						sourceX = Math.max(0, Math.min(sourceX, imageWidth - sourceW))
						sourceY = Math.max(0, Math.min(sourceY, imageHeight - sourceH))
						// === END KEY FIX ===
						
						// Clip to circle
						ctx.save()
						ctx.beginPath()
						ctx.arc(width / 2, height / 2, width / 2 - 0.5, 0, Math.PI * 2, true)
						ctx.closePath()
						ctx.clip()
						
						// Draw magnified portion
						// Format: drawImage(source, sx, sy, sw, sh, dx, dy, dw, dh)
						ctx.drawImage(
							image.source,
							sourceX, sourceY, sourceW, sourceH,  // Source rect (what to copy)
							0, 0, width, height                   // Dest rect (where to draw)
						)
						
						ctx.restore()
						
						// Border
						ctx.beginPath()
						ctx.arc(width / 2, height / 2, width / 2 - 1, 0, Math.PI * 2, true)
						ctx.lineWidth = 2
						ctx.strokeStyle = "#666"
						ctx.stroke()
					}
				}

				function updateLensForMouse(mx, my) {
					viewpane._lastMouseX = mx
					viewpane._lastMouseY = my
					
					if (!image.isReady) {
						zoomLens.visible = false
						return
					}

					// Use implicitWidth/Height (actual size)
					var imageWidth = image.implicitWidth
					var imageHeight = image.implicitHeight

					if (imageWidth <= 0 || imageHeight <= 0) {
						zoomLens.visible = false
						return
					}

					// Scaled image bounds
					var scaledWidth = imageWidth * viewpane.currentZoom
					var scaledHeight = imageHeight * viewpane.currentZoom
					var imageX = viewpane.panOffset.x
					var imageY = viewpane.panOffset.y

					// Mouse relative to image
					var relX = mx - imageX
					var relY = my - imageY

					// Check if over image
					if (relX < 0 || relY < 0 || relX > scaledWidth || relY > scaledHeight) {
						zoomLens.visible = false
						return
					}

					// Position lens
					var lx = mx - zoomLens.width / 2
					var ly = my - zoomLens.height / 2
					lx = Math.max(0, Math.min(lx, viewpane.width - zoomLens.width))
					ly = Math.max(0, Math.min(ly, viewpane.height - zoomLens.height))
					zoomLens.x = lx
					zoomLens.y = ly

					zoomLens.visible = true
					zoomLens.requestPaint()
				}

				MouseArea {
					id: zoomArea
					anchors.fill: parent
					hoverEnabled: true
					acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
					
					property real currentMouseX: 0
					property real currentMouseY: 0

					onPressed: function( mouse ) {
						currentMouseX = mouse.x
						currentMouseY = mouse.y
						
						if( mouse.button === Qt.LeftButton ) {
							viewpane.magnifierActive = true
							viewpane.updateLensForMouse( mouse.x, mouse.y )
						} else if ( mouse.button === Qt.MiddleButton || mouse.button === Qt.RightButton) {
							viewpane.magnifierActive = false
							zoomLens.visible = false
							viewpane.dragStart = Qt.point( mouse.x, mouse.y )
							viewpane.panStart = viewpane.panOffset
						}
					}
					
					onPositionChanged: function( mouse ) {
						currentMouseX = mouse.x
						currentMouseY = mouse.y

						viewpane._lastMouseX = mouse.x
						viewpane._lastMouseY = mouse.y
						
						if( mouse.buttons & Qt.LeftButton ) {
							if( viewpane.magnifierActive ) {
								viewpane.updateLensForMouse( mouse.x, mouse.y )
							}
						} else if ( mouse.buttons & ( Qt.MiddleButton | Qt.RightButton ) ) {
							const dx = mouse.x - viewpane.dragStart.x
							const dy = mouse.y - viewpane.dragStart.y
							viewpane.panOffset = Qt.point(
								viewpane.panStart.x + dx,
								viewpane.panStart.y + dy
							)
						}
					}
					
					onReleased: function( mouse ) {
						if( mouse.button === Qt.LeftButton ) {
							viewpane.magnifierActive = false
							zoomLens.visible = false
						}
					}
					
					onExited: {
						viewpane.magnifierActive = false
						zoomLens.visible = false
					}
				}

				WheelHandler {
					id: wheel
					onWheel: function ( event ) {
						if( event.angleDelta.y > 0 ) {
							zoom(1)
						} else if( event.angleDelta.y < 0 ) {
							zoom(-1)
						}
						event.accepted = true
					}
				}
				
			}

			LogConsole {
				id: logConsole
				Layout.fillWidth: true
				maxExpandedHeight: imageColumn.height * 0.75
			}
		}

		//--- side panel ----
		SidePanel {
			id: sidepanel
			SplitView.minimumWidth: 150
			SplitView.preferredWidth: 220
		}

		Keys.onPressed: (event) => {
			console.log( "Key pressed", event.key, "text: ", event.text)
			if ( event.key === Qt.Key_Plus || event.key === Qt.Key_Up) {
				zoom( 1 )
				event.accepted = true
			} else if ( event.key === Qt.Key_Minus || event.key === Qt.Key_Down) {
				zoom( -1 )
				event.accepted = true
			} else if ( event.key === Qt.Key_Equal ) {
				zoom( 0 )
				viewpane.panOffset.x = 0
				viewpane.panOffset.y = 0
				image.width = viewpane.width
				image.height = viewpane.height
				event.accepted = true
			} else if ( event.key === Qt.Key_Escape ) {
				main.forceActiveFocus()
				event.accepted = true
			} else if( event.key === Qt.Key_K ) {
				console.log( "Keep: ", bridge.index, " - ", bridge.img_paths[ bridge.index ] )
				bridge.keep_img()
				event.accepted = true
			} else if ( event.key === Qt.Key_D ) {
				console.log("Delete: ", bridge.index, " - ", bridge.img_paths[ bridge.index ])
				root.suppressWarning ? bridge.del_img() : deleteConfirm.open()
				event.accepted = true
			} else if ( event.key === Qt.Key_Left ) {
				bridge.prev_img()
				console.log( "prev ", bridge.index )
				event.accepted = true
			} else if ( event.key === Qt.Key_Right ) {
				bridge.next_img()
				console.log( "next ", bridge.index )
				event.accepted = true
			} else if ( event.key === Qt.Key_1 ) {
				bridge.set_checkbox( "tvpa 30.1-1", !bridge.get_checkbox( "tvpa 30.1-1" ) )
				event.accepted = true
			} else if ( event.key === Qt.Key_2 ) {
				bridge.set_checkbox( "tvpa 30.1-2", !bridge.get_checkbox( "tvpa 30.1-2" ) )
				event.accepted = true
			} else if ( event.key === Qt.Key_3 ) {
				bridge.set_checkbox( "tvpa 30.2", !bridge.get_checkbox( "tvpa 30.2" ) )
				event.accepted = true
			} else if ( event.key === Qt.Key_4 ) {
				bridge.set_checkbox( "tvpa 30.21(1)", !bridge.get_checkbox( "tvpa 30.21(1)" ) )
				event.accepted = true
			} else if ( event.key === Qt.Key_5 ) {
				bridge.set_checkbox( "tvpa 30.48(1)", !bridge.get_checkbox( "tvpa 30.48(1)" ) )
				event.accepted = true
			}  else if ( event.key === Qt.Key_6 ) {
				bridge.set_checkbox( "vppr 2(1)", !bridge.get_checkbox( "vppr 2(1)" ) )
				event.accepted = true
			} else if ( event.key === Qt.Key_P ) {
				var currentType = bridge.get_text( "productType" )
				var newType = currentType === "vaping" ? "tobacco" : "vaping"
				bridge.set_text( "productType", newType )
				event.accepted = true
			}
		}
	}
	//--- react to backend signals
	Connections {
		target: bridge
		// keep image in sync if the list or index changes
		function onImagesLoaded( paths ) {
			if( paths.length > 0 )
				image.source = paths[ bridge.index ]
			else
				image.source = ""
			main.forceActiveFocus()
		}

		function onIndexChange( index ) {
			console.log( "Image index updated: ", index, "\n" )
			if( bridge.img_paths.length > 0 )
				image.source = bridge.img_paths[ index ]
		}

		function onScreenshotNameChange( name ) {

		}

		function onCheckboxChange( name, value ) {
			// SidePanel handles its own updates via bridge.get_checkbox()
			console.log( "Checkbox " + name + " value changed to " + value + "\n" )
		}

		function onTextFieldChange( name, value ) {
			// SidePanel handles its own updates via bridge.get_text()
		}

	}

	function zoom( mod ) {
		if( mod == 0 ) {
			viewpane.currentZoom = 1
		}
		else {
			var scale = viewpane.currentZoom + mod * viewpane.zoomStep
			if( scale < viewpane.minZoom ) {
				scale = viewpane.minZoom
			}
			if( scale > viewpane.maxZoom ) {
				scale = viewpane.maxZoom
			}
			viewpane.currentZoom = scale
		}
	}
}
