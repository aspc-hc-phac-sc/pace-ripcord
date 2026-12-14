// ImageViewport.qml
import QtQuick 2.15
import QtQuick.Controls 2.15

Rectangle {
    id: viewpane
    color: "#eeeeee"
    border.color: "#cccccc"
    border.width: 1
    radius: 4

    property string imageSource: ""
    property real magZoom: 2.5
    property real minZoom: 0.1
    property real maxZoom: 5
    property real currentZoom: 1
    property real zoomStep: 0.25
    property point panOffset: Qt.point( 0, 0 )
    property point dragStart
    property point panStart
    property real _lastMouseX: 0
    property real _lastMouseY: 0

    signal zoomChanged(real zoom)

    Image {
        id: image
        anchors.margins: 5
        width: viewpane.width
        height: viewpane.height
        fillMode: Image.PreserveAspectFit
		horizontalAlignment: Image.AlignLeft
		verticalAlignment: Image.AlignTop
        scale: viewpane.currentZoom
        source: viewpane.imageSource
        x: parent.panOffset.x
        y: parent.panOffset.y
    }

    Canvas {
        id: zoomLens
        width: 250
        height: 250
        visible: false
        z: 100

        onPaint: {
            var ctx = getContext( "2d" )
            ctx.reset()
            ctx.clearRect( 0, 0, width, height )

            var pw = image.paintedWidth
            var ph = image.paintedHeight

            if( !pw || !ph || !image.status || image.status !== Image.Ready ) {
                return
            }

            var displayLeft = image.x + ( image.width - pw ) / 2.0
            var displayTop = image.y + ( image.height - ph ) / 2.0

            var mx = viewpane._lastMouseX
            var my = viewpane._lastMouseY

            var relX = mx - displayLeft
            var relY = my - displayTop

            if( relX < 0 || relY < 0 || relX > pw || relY > ph ) {
                return
            }

            var nx = relX / pw
            var ny = relY / ph

            var zW = pw * viewpane.magZoom
            var zH = ph * viewpane.magZoom

            var destX = -nx * zW + width / 2
            var destY = -ny * zH + height / 2

            if( zW > width ) {
                destX = Math.max( destX, width - zW )
                destX = Math.min( destX, 0 )
            } else {
                destX = ( width - zW ) / 2
            }
            if( zH > height ) {
                destY = Math.max( destY, height - zH )
                destY = Math.min( destY, 0 )
            } else {
                destY = ( height - zH ) / 2
            }

            ctx.save()
            ctx.beginPath()
            ctx.arc( width / 2, height / 2, width / 2 - 0.5, 0 , Math.PI * 2, true )
            ctx.closePath()
            ctx.clip()

            ctx.drawImage( image.source, destX, destY, zW, zH )

            ctx.restore()

            // draw border
            ctx.beginPath()
            ctx.arc( width / 2, height / 2, width / 2 - 1, 0, Math.PI * 2, true )
            ctx.lineWidth = 2
            ctx.strokeStyle = "#666"
            ctx.stroke()
        }
    }

    function updateLensForMouse( mx, my ) {
        viewpane._lastMouseX = mx
        viewpane._lastMouseY = my

        var pw = image.paintedWidth
        var ph = image.paintedHeight
        var displayLeft = image.x + ( image.width - pw ) / 2.0
        var displayTop = image.y + ( image.height - ph ) / 2.0
        var relX = mx - displayLeft
        var relY = my - displayTop

        if( pw <= 0 || ph <= 0 || relX < 0 || relY < 0 || relX > pw || relY > ph ) {
            zoomLens.visible = false
            return
        }

        var lx = mx - zoomLens.width / 2
        var ly = my - zoomLens.height / 2
        lx = Math.max( 0, Math.min( lx, viewpane.width - zoomLens.width ) )
        ly = Math.max( 0, Math.min( ly, viewpane.height - zoomLens.height ) )
        zoomLens.x = lx
        zoomLens.y = ly

        zoomLens.visible = true
        zoomLens.requestPaint()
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
        zoomChanged(viewpane.currentZoom)
    }

    function resetView() {
        viewpane.currentZoom = 1
        viewpane.panOffset.x = 0
        viewpane.panOffset.y = 0
        image.width = viewpane.width
        image.height = viewpane.height
    }

    MouseArea {
        id: zoomArea
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton

        onPressed: function( mouse ) {
            if( mouse.button === Qt.LeftButton ) {
                viewpane.updateLensForMouse( mouse.x, mouse.y )
            } else if ( mouse.button === Qt.MiddleButton || mouse.button === Qt.RightButton) {
                viewpane.dragStart = Qt.point( mouse.x, mouse.y )
                viewpane.panStart = viewpane.panOffset
            }
        }
        onPositionChanged: function( mouse ) {
            if( mouse.buttons & Qt.LeftButton ) {
                if( zoomLens.visible ) {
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
        onReleased: function() {
            if( Qt.LeftButton ) {
                zoomLens.visible = false
            }
        }
    }

    WheelHandler {
        id: wheel
        onWheel: function ( event ) {
            if( event.angleDelta.y > 0 ) {
                viewpane.zoom(1)
            } else if( event.angleDelta.y < 0 ) {
                viewpane.zoom(-1)
            }
            event.accepted = true
        }
    }
}
