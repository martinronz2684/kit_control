// Schnitt durch den Kit: links Bauplattform mit Laser und Heizstrahlern, rechts Vorrat.
// Feste Teile sind vorgerenderte Bilder (assets/kammer-*.png, 2×, erzeugt von design/chamber_gen.py),
// Bewegtes liegt dazwischen: Pulver, Plattformen, Röntgenbild des Jobs, Licht, Laser, Beschichter.
// Zeichnungseinheiten wie im Generator (660 × 440); gezeigt wird der Ausschnitt x 60–600, y 10–430.
import QtQuick

Item {
    id: c
    property bool printing: false       // Kit druckt wirklich Schichten (Laser, Beschichter, frische Schicht)
    property bool heating: printing     // Heizstrahler an (Vorheizen, Pulvervorbereitung, Druck)
    // Tiefe der Platten unter der Pulverebene in mm (0 = oben, 110 = ganz unten)
    property real buildDepth: 70
    property real resDepth: 30
    property real fit: -1               // fester Maßstab, sonst automatisch
    property bool labels: true          // Plattformwege als Text unter der Grafik
    property string buildText: Number(buildDepth).toFixed(1).replace(".", ",") + " mm"
    property string resText: Number(resDepth).toFixed(1).replace(".", ",") + " mm"
    property string xray: ""            // Röntgenbild des Jobs (Materialdichte von der Seite), unten = Bauplatte,
                                        // eine Bildzeile = 0,5 mm (kitctl/pjob.py XRAY_ROW_MM)
    property real printedMm: 0          // davon schon gedruckt (wird gezeigt)
    readonly property real k: (408 - 226) / 110   // Zeichnungseinheiten pro mm
    readonly property int surf: 224        // Pulverebene
    function sweep() { if (printing) sweepAnim.restart() }

    width: 540; height: labels ? 476 : 420
    scale: fit > 0 ? fit : (parent ? Math.min(parent.width / width, parent.height / height) : 1)
    transformOrigin: fit > 0 ? Item.TopLeft : Item.Bottom

    property real buildY: 226 + Math.max(0, Math.min(110, buildDepth)) * k
    property real resY: 226 + Math.max(0, Math.min(110, resDepth)) * k
    Behavior on buildY { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
    Behavior on resY { NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }

    component Powder: Item {
        id: pw
        property real floorY
        y: c.surf; width: 192; height: Math.max(0, floorY - c.surf); clip: true
        Rectangle {
            anchors.fill: parent
            gradient: Gradient { GradientStop { position: 0; color: "#bfc3c8" } GradientStop { position: 0.1; color: "#a9aeb4" } GradientStop { position: 1; color: "#7a8088" } }
        }
        Image {   // Korn in halber Größe: feiner als ein Bildpunkt der Kachel
            width: parent.width * 2; height: parent.height * 2; scale: 0.5; transformOrigin: Item.TopLeft
            source: "assets/kammer-korn.png"; fillMode: Image.Tile; smooth: true }
        // Schatten an den Wänden: das Pulver liegt im Schacht, keine Platte davor
        Rectangle { width: 12; height: parent.height
            gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#55080a0c" } GradientStop { position: 1; color: "#00080a0c" } } }
        Rectangle { x: parent.width - 12; width: 12; height: parent.height
            gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0; color: "#00080a0c" } GradientStop { position: 1; color: "#55080a0c" } } }
        Rectangle { width: parent.width; height: 1.2; color: "#d8dce0" }
    }
    component Plate: Image {
        source: "assets/kammer-platte.png"; width: 190; height: 14; smooth: true
    }

    Item {
        id: g
        x: -60; y: -10; width: 660; height: 440

        Image { anchors.fill: parent; source: "assets/kammer-hinten.png"; smooth: true; mipmap: true }

        // Vorrat
        Powder { x: 298; floorY: c.resY }
        Plate { x: 299; y: c.resY }

        // Baukammer: Pulverkuchen, darin der Job als Röntgenbild bis zur aktuellen Schicht
        Powder { id: cake; x: 104; floorY: c.buildY }
        Item {
            readonly property real mm: xr.status === Image.Ready ? xr.sourceSize.height * 0.5 : 0
            x: 104; width: 192; clip: true
            visible: mm > 0 && c.printedMm > 0
            y: c.buildY - Math.min(c.printedMm, mm) * c.k; height: c.buildY - y
            Image {
                id: xr
                property int tries: 0
                source: c.xray === "" ? "" : c.xray + (tries ? "?n=" + tries : "")
                x: parent.width / 2 - 60 * c.k; width: 120 * c.k; height: parent.mm * c.k; y: parent.height - height   // Bild deckt x ±60 mm ab
                smooth: true; asynchronous: true; cache: false
            }
            // Bild wird beim Hochladen im Hintergrund berechnet: bis es da ist, alle 15 s erneut fragen
            Timer { interval: 15000; repeat: true; running: c.xray !== "" && xr.status === Image.Error && xr.tries < 40; onTriggered: xr.tries++ }
        }
        // warme Oberfläche
        Rectangle {
            x: 104; y: c.surf; width: 192; height: 9
            opacity: c.heating ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 800 } }
            gradient: Gradient { GradientStop { position: 0; color: "#73ff9a6a" } GradientStop { position: 1; color: "#00ff9a6a" } }
        }
        Plate { x: 105; y: c.buildY }

        // frisch belichtete Bahn
        Rectangle {
            id: track
            x: 138; y: c.surf - 0.8; height: 2; color: "#a8e4f5"
            width: Math.max(0, laser.tx - x)
            visible: laser.visible
        }

        Image { anchors.fill: parent; source: "assets/kammer-vorne.png"; smooth: true; mipmap: true }

        // Heizstrahler: Lichtkegel und glühende Wendel
        Repeater {
            model: [150, 250]
            Item {
                opacity: c.heating ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 800 } }
                Image { source: "assets/kammer-licht.png"; x: modelData - 60; y: 103; width: 120; height: 121 }
                Image {
                    source: "assets/kammer-glut.png"; x: modelData - 40; y: 80; width: 80; height: 32
                    SequentialAnimation on opacity {
                        running: c.heating; loops: Animation.Infinite
                        NumberAnimation { to: 1; duration: 1400; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 0.8; duration: 1600; easing.type: Easing.InOutSine }
                    }
                }
            }
        }

        // Laser: Status-LED, Strahl mit Brennfleck, der über die Schicht wandert
        Rectangle { x: 211.4; y: 63.4; width: 3.2; height: 3.2; radius: 1.6; color: "#2fa6cc"; visible: c.printing }
        Item {
            id: laser
            visible: c.printing && !sweepAnim.running   // beim Beschichten ist der Laser aus
            property real tx: 160
            SequentialAnimation on tx {
                running: c.printing; loops: Animation.Infinite
                NumberAnimation { to: 270; duration: 2600; easing.type: Easing.InOutSine }
                NumberAnimation { to: 140; duration: 2200; easing.type: Easing.InOutSine }
                NumberAnimation { to: 230; duration: 1800; easing.type: Easing.InOutSine }
            }
            onTxChanged: if (tx < track.x + 4) track.x = Math.max(110, tx - 40)
            readonly property real len: Math.sqrt(Math.pow(tx - 200, 2) + Math.pow(c.surf - 80.5, 2))
            readonly property real ang: Math.atan2(tx - 200, c.surf - 80.5) * 180 / Math.PI
            Rectangle {
                x: 196.5; y: 80.5; width: 7; height: laser.len; radius: 3.5; transformOrigin: Item.Top; rotation: -laser.ang
                color: "#2fa6cc"; opacity: 0.12
            }
            Rectangle {
                x: 199.2; y: 80.5; width: 1.6; height: laser.len; transformOrigin: Item.Top; rotation: -laser.ang
                gradient: Gradient { GradientStop { position: 0; color: "#406fc6e6" } GradientStop { position: 1; color: "#d9f4ff" } }
            }
            Image {
                source: "assets/kammer-fleck.png"; width: 32; height: 32; x: laser.tx - 16; y: c.surf - 16
                SequentialAnimation on scale {
                    running: c.printing; loops: Animation.Infinite
                    NumberAnimation { to: 1.2; duration: 300 } NumberAnimation { to: 0.9; duration: 300 }
                }
            }
            Rectangle { x: laser.tx - 1.8; y: c.surf - 1.8; width: 3.6; height: 3.6; radius: 1.8; color: "white" }
        }

        // Beschichter: parkt rechts auf dem Deck, fährt bei jeder neuen Schicht über beide Behälter
        Item {
            id: coater
            x: 524 - 24; y: c.surf - 42; width: 86; height: 46
            Image {   // Pulverwulst vor der Klinge, nur unterwegs über dem Pulver
                source: "assets/kammer-wulst.png"; x: 0; y: 26; width: 26; height: 16
                opacity: sweepAnim.running && coater.x < 470 && coater.x > 80 ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 150 } }
            }
            Image { source: "assets/kammer-beschichter.png"; anchors.fill: parent; smooth: true }
            Rectangle { x: 66.4; y: 14.4; width: 3.2; height: 3.2; radius: 1.6; color: sweepAnim.running ? "#2fa6cc" : "#34505a" }
            SequentialAnimation {
                id: sweepAnim
                NumberAnimation { target: coater; property: "x"; to: 104 - 30; duration: 1300; easing.type: Easing.InOutCubic }
                PauseAnimation { duration: 150 }
                NumberAnimation { target: coater; property: "x"; to: 524 - 24; duration: 1100; easing.type: Easing.InOutCubic }
            }
        }
    }

    // Plattformwege als echter Text (dieselbe Zahl wie auf „Bewegen“), Schrift gegen die Skalierung ausgeglichen
    Row {
        visible: c.labels
        y: 424; x: 42
        Repeater {
            model: [["Bauplattform", c.buildText, 196], ["Vorrat", c.resText, 196]]
            Column {
                width: modelData[2]
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData[0]; color: "#9aa1ab"; font.family: "Inter"; font.pixelSize: 13 / c.scale }
                Text { anchors.horizontalCenter: parent.horizontalCenter; text: modelData[1]
                    color: "#ece9e2"; font.family: "Inter"; font.pixelSize: 15 / c.scale; font.weight: Font.Medium }
            }
        }
    }
}
