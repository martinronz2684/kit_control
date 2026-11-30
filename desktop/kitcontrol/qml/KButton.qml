import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Button {
    id: kb
    property string kind: "normal"      // normal | pri | red | ghost | hot
    implicitHeight: 38
    leftPadding: 16; rightPadding: 16
    font.pixelSize: 13; font.weight: Font.DemiBold
    // Designsystem: Hauptaktion blau mit dunkler Schrift, Abbruch nur rot umrandet, "hot" ist ein normaler Nebenknopf
    background: Rectangle {
        radius: 9
        color: !kb.enabled ? win.cRow
             : kb.kind === "pri" ? (kb.down ? win.cAcc2 : (kb.hovered ? "#3bb4d8" : win.cAcc))
             : kb.kind === "red" ? (kb.down ? win.cErrBg : (kb.hovered ? win.cErrBg : "transparent"))
             : kb.kind === "ghost" ? (kb.hovered ? win.cTrack : "transparent")
             : (kb.down ? win.cTrack : (kb.hovered ? win.cHover : win.cPanel2))
        border.color: kb.kind === "red" ? win.cErrLine : kb.kind === "pri" ? "transparent" : win.cLine
        border.width: kb.kind === "red" ? 1.5 : 1
        Behavior on color { ColorAnimation { duration: 120 } }
    }
    contentItem: Text {
        text: kb.text; font: kb.font
        color: !kb.enabled ? win.cDim : kb.kind === "pri" ? (win.light ? "white" : "#061419") : kb.kind === "red" ? win.cErrInk : win.cInk
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
