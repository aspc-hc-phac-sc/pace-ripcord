// SidePanel.qml
import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Rectangle {
	id: sidepanel
	color: "#dddddd"
	border.color: "#cccccc"
	SplitView.minimumWidth: 150
	SplitView.preferredWidth: 220

	Flickable {
		id: scrollArea
		anchors.fill: parent
		contentHeight: contentColumn.implicitHeight
		clip: true
		focus: false
		interactive: true

		ScrollBar.vertical: ScrollBar {
			policy: ScrollBar.AsNeeded
		}

		Column {
			id: contentColumn
			width: scrollArea.width - 20
			anchors.fill: parent
			anchors.margins: 12
			spacing: 10

			Label { text: "Compliance Options"; font.bold: true }
			Label {
				text: {
					if (bridge.img_paths.length === 0) {
						return "No images loaded"
					}
					var current = bridge.index + 1
					var total = bridge.img_paths.length
					var percent = Math.round((current / total) * 100)
					return current + "/" + total + " - " + percent + "%"
				}
				color: "#636363"
				width: parent.width
				horizontalAlignment: Text.AlignRight
			}
			Label {
				text: bridge.screenshot_name
				color: "#636363"
				width: parent.width
				horizontalAlignment: Text.AlignRight
				wrapMode: Text.WrapAnywhere
				maximumLineCount: 3
				font.pixelSize: 10
			}
			Text {
				text: bridge.url_found
					? '<style>a { color: #0645AD; text-decoration: underline; }</style><a href="' + bridge.url_found + '">Visit Page</a>' 
					: ""
				visible: bridge.url_found !== ""
				width: parent.width
				textFormat: Text.RichText
				horizontalAlignment: Text.AlignRight
				elide: Text.ElideMiddle
				
				onLinkActivated: Qt.openUrlExternally(link)
				
				MouseArea {
					anchors.fill: parent
					acceptedButtons: Qt.NoButton
					cursorShape: parent.hoveredLink ? Qt.PointingHandCursor : Qt.ArrowCursor
				}
			}

			// Spacer
			Item { width: 1; height: 5 }

			// === NAVIGATION BUTTONS ===
			Row {
				width: parent.width
				spacing: 8

				Button {
					text: "Prev"
					width: (parent.width - 8) / 2
					onClicked: bridge.prev_img()

					background: Rectangle {
						color: parent.pressed ? "#4a90e2" : (parent.hovered ? "#5a9ff2" : "#6a9ff5")
						radius: 4
						border.color: "#3a80d2"
						border.width: 1
					}

					contentItem: Text {
						text: parent.text
						color: "white"
						horizontalAlignment: Text.AlignHCenter
						verticalAlignment: Text.AlignVCenter
						font.bold: true
					}
				}

				Button {
					text: "Next"
					width: (parent.width - 8) / 2
					onClicked: bridge.next_img()

					background: Rectangle {
						color: parent.pressed ? "#4a90e2" : (parent.hovered ? "#5a9ff2" : "#6a9ff5")
						radius: 4
						border.color: "#3a80d2"
						border.width: 1
					}

					contentItem: Text {
						text: parent.text
						color: "white"
						horizontalAlignment: Text.AlignHCenter
						verticalAlignment: Text.AlignVCenter
						font.bold: true
					}
				}
			}

			Row {
				width: parent.width
				spacing: 8
				enabled: bridge.img_paths.length > 0

				TextField {
					id: jumpField
					width: parent.width - jumpButton.width - parent.spacing
					placeholderText: bridge.img_paths.length > 0 ? "Go to # (1-" + bridge.img_paths.length + ")" : "Go to #"
					validator: IntValidator { bottom: 1 }
					inputMethodHints: Qt.ImhDigitsOnly
					selectByMouse: true
					onAccepted: sidepanel.jumpToScreenshot()
				}

				Button {
					id: jumpButton
					text: "Go"
					width: 50
					onClicked: sidepanel.jumpToScreenshot()

					background: Rectangle {
						color: parent.pressed ? "#4a90e2" : (parent.hovered ? "#5a9ff2" : "#6a9ff5")
						radius: 4
						border.color: "#3a80d2"
						border.width: 1
					}

					contentItem: Text {
						text: parent.text
						color: "white"
						horizontalAlignment: Text.AlignHCenter
						verticalAlignment: Text.AlignVCenter
						font.bold: true
					}
				}
			}

			// === ACTION BUTTONS ===
			Row {
				width: parent.width
				spacing: 8

				Button {
					text: "Keep (k)"
					width: (parent.width - 8) / 2
					onClicked: bridge.keep_img()

					background: Rectangle {
						color: parent.pressed ? "#2d8a3d" : (parent.hovered ? "#3d9a4d" : "#4caf50")
						radius: 4
						border.color: "#2d7a3d"
						border.width: 1
					}

					contentItem: Text {
						text: parent.text
						color: "white"
						horizontalAlignment: Text.AlignHCenter
						verticalAlignment: Text.AlignVCenter
						font.bold: true
					}
				}

				Button {
					text: "Delete (d)"
					width: (parent.width - 8) / 2
					onClicked: root.supressWarning ? bridge.del_img() : deleteConfirm.open()

					background: Rectangle {
						color: parent.pressed ? "#c62828" : (parent.hovered ? "#d63838" : "#e53935")
						radius: 4
						border.color: "#b62828"
						border.width: 1
					}

					contentItem: Text {
						text: parent.text
						color: "white"
						horizontalAlignment: Text.AlignHCenter
						verticalAlignment: Text.AlignVCenter
						font.bold: true
					}
				}
			}

			// Separator
			Rectangle {
				width: parent.width
				height: 1
				color: "#aaaaaa"
			}

			// === ASSESSMENT FIELDS ===

			Label {
				text: "Product Type"; 
				font.bold: true 
				Layout.topMargin: 10
			}

			ProductTypeToggle {
				id: productTypeToggle
				width: 200 
				selectedType: bridge.get_text("productType")  // Get from bridge

				onTypeChanged: function(newType) {
					bridge.set_text("productType", newType)
				}
			}

			// Visual separator
			Rectangle {
				width: parent.width
				height: 2
				color: "#999999"
				Layout.topMargin: 10
				Layout.bottomMargin: 5
			}


			TextField {
				id: manufacturer
				width: parent.width
				placeholderText: "Brand Name"
				activeFocusOnTab: true
				KeyNavigation.tab: brandname
				text: bridge.get_text( "manufacturer" )
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "manufacturer", text )
			}

			TextField {
				id: brandname
				width: parent.width
				placeholderText: "Flavour"
				activeFocusOnTab: true
				KeyNavigation.tab: concentrations
				text: bridge.get_text( "brandname" )
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "brandname", text )
			}

			TextField {
				id: concentrations
				width: parent.width
				placeholderText: "Nicotine Concentrations (separate with ',')"
				activeFocusOnTab: true
				KeyNavigation.tab: volume 
				text: bridge.get_text( "concentrations" )
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "concentrations", text )
			}

			TextField {
				id: volume
				width: parent.width
				placeholderText: "Volume (mL) (separate with ',')"
				activeFocusOnTab: true
				KeyNavigation.tab: otherInfo
				text: bridge.get_text( "volume" )
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "volume", text )
			}

			TextField {
				id: otherInfo
				width: parent.width
				placeholderText: "Other Information"
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_a2y
				text: bridge.get_text( "otherInfo" )
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "otherInfo", text )
			}

			CheckBox {
				id: assessment_a2y
				text: "<b>(1)</b>: TVPA 30.1 - A2Y"
				activeFocusOnTab: true
				KeyNavigation.tab: image_a2y
				checked: bridge.get_checkbox( "tvpa 30.1-1" )
				onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-1", checked )
			}
			Flow {
				id: ncLoc_a2y
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.1-1" )
				spacing: 15

				CheckBox {
				    id: label_a2y
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_a2y
					checked: bridge.get_checkbox( "tvpa 30.1-1_label" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-1_label", checked)
			    }

				CheckBox {
				    id: image_a2y
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_a2y
					checked: bridge.get_checkbox( "tvpa 30.1-1_image" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-1_image", checked)
			    }
				CheckBox {
				    id: desc_a2y
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_a2y
					checked: bridge.get_checkbox( "tvpa 30.1-1_desc" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-1_desc", checked)
			    }
				CheckBox {
				    id: oth_a2y
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_a2y
					checked: bridge.get_checkbox( "tvpa 30.1-1_oth" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-1_oth", checked)
			    }
			}
			TextArea {
				id: comment_a2y
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.1-1" )
				placeholderText: "Appeal to youth Notes"
				text: bridge.get_text( "tvpa 30.1-1_comment" )
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_nic
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "tvpa 30.1-1_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			CheckBox {
				id: assessment_nic
				text: "<b>(2)</b>: TVPA 30.1 - NIC"
				activeFocusOnTab: true
				KeyNavigation.tab: image_nic
				checked: bridge.get_checkbox( "tvpa 30.1-2" )
				onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-2", checked )
			}
			Flow {
				id: ncLoc_nic
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.1-1" )
				spacing: 15

				CheckBox {
				    id: label_nic
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_nic
					checked: bridge.get_checkbox( "tvpa 30.1-2_label" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-2_label", checked)
			    }

				CheckBox {
				    id: image_nic
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_nic
					checked: bridge.get_checkbox( "tvpa 30.1-2_image" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-2_image", checked)
			    }
				CheckBox {
				    id: desc_nic
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_nic
					checked: bridge.get_checkbox( "tvpa 30.1-2_desc" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-2_desc", checked)
			    }
				CheckBox {
				    id: oth_nic
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_nic
					checked: bridge.get_checkbox( "tvpa 30.1-2_oth" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.1-2_oth", checked)
			    }
			}
			TextArea {
				id: comment_nic
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.1-2" )
				placeholderText: "Appeal to youth - high nicotine concentration Notes"
				text: bridge.get_text( "tvpa 30.1-2_comment" )
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_life
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "tvpa 30.1-2_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			CheckBox {
				id: assessment_life 
				text: "<b>(3)</b>: TVPA 30.2 - LIFE"
				activeFocusOnTab: true
				KeyNavigation.tab: label_life
				checked: bridge.get_checkbox( "tvpa 30.2" )
				onCheckedChanged: bridge.set_checkbox( "tvpa 30.2", checked )
			}
			Flow {
				id: ncLoc_life
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.2" )
				spacing: 15

				CheckBox {
				    id: label_life
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_life
					checked: bridge.get_checkbox( "tvpa 30.2_label" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.2_label", checked)
			    }

				CheckBox {
				    id: image_life
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_life
					checked: bridge.get_checkbox( "tvpa 30.2_image" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.2_image", checked)
			    }
				CheckBox {
				    id: desc_life
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_life
					checked: bridge.get_checkbox( "tvpa 30.2_desc" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.2_desc", checked)
			    }
				CheckBox {
				    id: oth_life
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_life
					checked: bridge.get_checkbox( "tvpa 30.2_oth" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.2_oth", checked)
			    }
			}
			TextArea {
				id: comment_life
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.2" )
				placeholderText: "Lifestyle Notes"
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_test
				text: bridge.get_text( "tvpa 30.2_comment" )
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "tvpa 30.2_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			CheckBox {
				id: assessment_test
				text: "<b>(4)</b>: TVPA 30.21(1) - TEST"
				activeFocusOnTab: true
				KeyNavigation.tab: comment_test
				checked: bridge.get_checkbox( "tvpa 30.21(1)" )
				onCheckedChanged: bridge.set_checkbox( "tvpa 30.21(1)", checked )
			}
			Flow {
				id: ncLoc_test
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.21(1)" )
				spacing: 15

				CheckBox {
				    id: label_test
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_test
					checked: bridge.get_checkbox( "tvpa 30.21(1)_label" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.21(1)_label", checked)
			    }

				CheckBox {
				    id: image_test
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_test
					checked: bridge.get_checkbox( "tvpa 30.21(1)_image" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.21(1)_image", checked)
			    }
				CheckBox {
				    id: desc_test
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_test
					checked: bridge.get_checkbox( "tvpa 30.21(1)_desc" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.21(1)_desc", checked)
			    }
				CheckBox {
				    id: oth_test
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_test
					checked: bridge.get_checkbox( "tvpa 30.21(1)_oth" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.21(1)_oth", checked)
			    }
			}
			TextArea {
				id: comment_test
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.21(1)" )
				placeholderText: "Testimonial Notes"
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_flav
				text: bridge.get_text( "tvpa 30.21(1)_comment" )
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "tvpa 30.21(1)_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			CheckBox {
				id: assessment_flav
				text: "<b>(5)</b>: TVPA 30.48(1) - FLAV"
				activeFocusOnTab: true
				KeyNavigation.tab: label_flav
				checked: bridge.get_checkbox( "tvpa 30.48(1)" )
				onCheckedChanged: bridge.set_checkbox( "tvpa 30.48(1)", checked )
			}
			Flow {
				id: ncLoc_flav
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.48(1)" )
				spacing: 15

				CheckBox {
				    id: label_flav
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_flav
					checked: bridge.get_checkbox( "tvpa 30.48(1)_label" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.48(1)_label", checked)
			    }

				CheckBox {
				    id: image_flav
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_flav
					checked: bridge.get_checkbox( "tvpa 30.48(1)_image" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.48(1)_image", checked)
			    }
				CheckBox {
				    id: desc_flav
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_flav
					checked: bridge.get_checkbox( "tvpa 30.48(1)_desc" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.48(1)_desc", checked)
			    }
				CheckBox {
				    id: oth_flav
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_flav
					checked: bridge.get_checkbox( "tvpa 30.48(1)_oth" )
					onCheckedChanged: bridge.set_checkbox( "tvpa 30.48(1)_oth", checked)
			    }
			}
			TextArea {
				id: comment_flav
				width: parent.width
				visible: bridge.get_checkbox( "tvpa 30.48(1)" )
				placeholderText: "Flavour Notes"
				activeFocusOnTab: true
				KeyNavigation.tab: assessment_agm
				text: bridge.get_text( "tvpa 30.48(1)_comment" )
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "tvpa 30.48(1)_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			CheckBox {
				id: assessment_agm
				text: "<b>(6)</b>: VPPR 2(1) - AGM"
				activeFocusOnTab: true
				KeyNavigation.tab: label_agm
				checked: bridge.get_checkbox( "vppr 2(1)" )
				onCheckedChanged: bridge.set_checkbox( "vppr 2(1)", checked )
			}
			Flow {
				id: ncLoc_agm
				width: parent.width
				visible: bridge.get_checkbox( "vppr 2(1)" )
				spacing: 15

				CheckBox {
				    id: label_agm
					text: "Label"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: image_agm
					checked: bridge.get_checkbox( "vppr 2(1)_label" )
					onCheckedChanged: bridge.set_checkbox( "vppr 2(1)_label", checked)
			    }

				CheckBox {
				    id: image_agm
					text: "Image"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: desc_agm
					checked: bridge.get_checkbox( "vppr 2(1)_image" )
					onCheckedChanged: bridge.set_checkbox( "vppr 2(1)_image", checked)
			    }
				CheckBox {
				    id: desc_agm
					text: "Desc"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: oth_agm
					checked: bridge.get_checkbox( "vppr 2(1)_desc" )
					onCheckedChanged: bridge.set_checkbox( "vppr 2(1)_desc", checked)
			    }
				CheckBox {
				    id: oth_agm
					text: "Oth"
				    activeFocusOnTab: true
			  	    KeyNavigation.tab: comment_agm
					checked: bridge.get_checkbox( "vppr 2(1)_oth" )
					onCheckedChanged: bridge.set_checkbox( "vppr 2(1)_oth", checked)
			    }
			}
			TextArea {
				id: comment_agm
				width: parent.width 
				visible: bridge.get_checkbox( "vppr 2(1)" )
				placeholderText: "Age Gating Notes"
				activeFocusOnTab: true
				text: bridge.get_text( "vppr 2(1)_comment" )
				wrapMode: TextArea.Wrap
				implicitHeight: 60
				//onEditingFinished: sidepanel.forceActiveFocus()
				onTextChanged: bridge.set_text( "vppr 2(1)_comment", text )

				background: Rectangle {
					color: "white"
					border.color: "#cccccc"
					border.width: 1
					radius: 2
				}
			}
			Item { width: 1; height: 40 }
		}
	}

	function jumpToScreenshot() {
		var n = parseInt(jumpField.text)
		if (isNaN(n)) return
		bridge.goto_img(n)
		jumpField.text = ""
		main.forceActiveFocus()
	}

	// Connections to handle bridge signals and update UI
	Connections {
		target: bridge

		function onTextFieldChange(name, value) {
			if (name === "productType")
				productTypeToggle.selectedType = value
			else if (name === "manufacturer")
				manufacturer.text = value
			else if (name === "brandname")
				brandname.text = value
			else if (name === "concentrations")
				concentrations.text = value
			else if (name === "volume")
				volume.text = value
			else if (name === "otherInfo")
				otherInfo.text = value
			else if (name === "tvpa 30.1-1_comment")
				comment_a2y.text = value
			else if (name === "tvpa 30.1-2_comment")
				comment_nic.text = value
			else if (name === "tvpa 30.2_comment")
				comment_life.text = value
			else if (name === "tvpa 30.21(1)_comment")
				comment_test.text = value
			else if (name === "tvpa 30.48(1)_comment")
				comment_flav.text = value
			else if (name === "vppr 2(1)_comment")
				comment_agm.text = value
		}

		function onCheckboxChange(name, value) {
			if (name === "tvpa 30.1-1") {
				assessment_a2y.checked = value
				ncLoc_a2y.visible = value
				comment_a2y.visible = value
				if (!value) {
					label_a2y.checked = false
					image_a2y.checked = false
					desc_a2y.checked = false
					oth_a2y.checked = false
					comment_a2y.text = ""
				}
				if (value) label_a2y.forceActiveFocus()

			}

			else if (name === "tvpa 30.1-1_label") { label_a2y.checked = value }
			else if (name === "tvpa 30.1-1_image") { image_a2y.checked = value }
			else if (name === "tvpa 30.1-1_desc") { desc_a2y.checked = value }
			else if (name === "tvpa 30.1-1_oth") { oth_a2y.checked = value }

			else if (name === "tvpa 30.1-2") {
				assessment_nic.checked = value
				ncLoc_nic.visible = value
				comment_nic.visible = value
				if (!value) {
					label_nic.checked = false
					image_nic.checked = false
					desc_nic.checked = false
					oth_nic.checked = false
					comment_nic.text = ""
				}
				if (value) label_nic.forceActiveFocus()
			}

			else if (name === "tvpa 30.1-2_label") { label_nic.checked = value }
			else if (name === "tvpa 30.1-2_image") { image_nic.checked = value }
			else if (name === "tvpa 30.1-2_desc") { desc_nic.checked = value }
			else if (name === "tvpa 30.1-2_oth") { oth_nic.checked = value }

			else if (name === "tvpa 30.2") {
				assessment_life.checked = value
				ncLoc_life.visible = value
				comment_life.visible = value
				if (!value) {
					label_life.checked = false
					image_life.checked = false
					desc_life.checked = false
					oth_life.checked = false
					comment_life.text = ""
				}
				if (value) label_life.forceActiveFocus()
			}

			else if (name === "tvpa 30.2_label") { label_life.checked = value }
			else if (name === "tvpa 30.2_image") { image_life.checked = value }
			else if (name === "tvpa 30.2_desc") { desc_life.checked = value }
			else if (name === "tvpa 30.2_oth") { oth_life.checked = value }

			else if (name === "tvpa 30.21(1)") {
				assessment_test.checked = value
				ncLoc_test.visible = value
				comment_test.visible = value
				if (!value) {
					label_test.checked = false
					image_test.checked = false
					desc_test.checked = false
					oth_test.checked = false
					comment_test.text = ""
				}
				if (value) label_test.forceActiveFocus()
			}

			else if (name === "tvpa 30.21(1)_label") { label_test.checked = value }
			else if (name === "tvpa 30.21(1)_image") { image_test.checked = value }
			else if (name === "tvpa 30.21(1)_desc") { desc_test.checked = value }
			else if (name === "tvpa 30.21(1)_oth") { oth_test.checked = value }

			else if (name === "tvpa 30.48(1)") {
				assessment_flav.checked = value
				ncLoc_flav.visible = value
				comment_flav.visible = value
				if (!value) {
					label_flav.checked = false
					image_flav.checked = false
					desc_flav.checked = false
					oth_flav.checked = false
					comment_flav.text = ""
				}
				if (value) label_flav.forceActiveFocus()
			}

			else if (name === "tvpa 30.48(1)_label") { label_flav.checked = value }
			else if (name === "tvpa 30.48(1)_image") { image_flav.checked = value }
			else if (name === "tvpa 30.48(1)_desc") { desc_flav.checked = value }
			else if (name === "tvpa 30.48(1)_oth") { oth_flav.checked = value }

			else if (name === "vppr 2(1)") {
				assessment_agm.checked = value
				ncLoc_agm.visible = value
				comment_agm.visible = value
				if (!value) {
					label_agm.checked = false
					image_agm.checked = false
					desc_agm.checked = false
					oth_agm.checked = false
					comment_agm.text = ""
				}
				if (value) label_agm.forceActiveFocus()
			}

			else if (name === "vppr 2(1)_label") { label_agm.checked = value }
			else if (name === "vppr 2(1)_image") { image_agm.checked = value }
			else if (name === "vppr 2(1)_desc") { desc_agm.checked = value }
			else if (name === "vppr 2(1)_oth") { oth_agm.checked = value }
		}
	}

}
