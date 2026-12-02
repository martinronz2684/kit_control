import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

// Einstellungen (Zahnrad unten links): Sprache, idealer Bereich, Anordnen-Vorgaben, Heizstrahler,
// Laser-Kalibrierung, Druckzeit-Schätzung, Start-Verhalten, Ordner.
Popup {
    id: sp
    objectName: "settingsPop"
    anchors.centerIn: parent
    width: Math.min(600, parent.width - 80)
    height: Math.min(spCol.implicitHeight + 2 * padding, parent.height - 60)
    onOpened: backend.refreshConnect()

    FileDialog {
        id: connectDlg
        title: win.t("prusa_printer_settings.ini und connect.der auswählen")
        fileMode: FileDialog.OpenFiles
        nameFilters: [win.t("Prusa-Connect-Dateien (*.ini *.der)"), win.t("Alle Dateien (*)")]
        onAccepted: backend.uploadConnect(selectedFiles)
    }
    modal: true
    padding: 22
    background: GlassBg {}
        Overlay.modal: Backdrop {}
    readonly property var st: backend.settings || ({})
    readonly property bool ready: backend.connected && win.kit.connected === true && win.kit.printing !== true && win.remoteOn
    function num(t) { var v = Number(String(t).replace(",", ".")); return isFinite(v) ? v : NaN }

    Flickable {
        id: spFlick
        anchors.fill: parent
        contentWidth: width
        contentHeight: spCol.implicitHeight
        flickableDirection: Flickable.VerticalFlick
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        ScrollBar.vertical: ScrollBar { policy: spFlick.contentHeight > spFlick.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }

        ColumnLayout {
            id: spCol
            width: spFlick.width - (spFlick.contentHeight > spFlick.height ? 14 : 0)
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                Text { text: win.t("Einstellungen"); color: win.cInk; font.pixelSize: 20; font.weight: Font.DemiBold; Layout.fillWidth: true }
                KButton { text: win.t("Schließen"); kind: "ghost"; onClicked: sp.close() }
            }

            // Sprache
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Sprache") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    KButton { text: "Deutsch"; Layout.fillWidth: true; Layout.preferredWidth: 1; kind: sp.st.lang === "de" ? "pri" : "normal"; onClicked: backend.setSetting("lang", "de") }
                    KButton { text: "English"; Layout.fillWidth: true; Layout.preferredWidth: 1; kind: sp.st.lang === "en" ? "pri" : "normal"; onClicked: backend.setSetting("lang", "en") }
                }
            }

            // Design
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Design") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    KButton { text: win.t("Dunkel"); Layout.fillWidth: true; Layout.preferredWidth: 1; kind: sp.st.theme !== "light" ? "pri" : "normal"; onClicked: backend.setSetting("theme", "dark") }
                    KButton { text: win.t("Hell (Werkstatt)"); Layout.fillWidth: true; Layout.preferredWidth: 1; kind: sp.st.theme === "light" ? "pri" : "normal"; onClicked: backend.setSetting("theme", "light") }
                }
            }

            // Nutzbarer Bauraum (X/Y): 110 mm wie Sintratec, erweitert bis 120 mm
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Bauraum") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: win.t("Standard: 110 × 110 mm wie von Sintratec angegeben. Plattform (120 mm) und Laserfeld (±60 mm laut Kalibriermuster) reichen weiter. Erweitert gilt für Platzieren, Auto-Anordnen und den Job.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Repeater {
                        model: [110, 115, 120]
                        KButton {
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            text: modelData + " × " + modelData + win.t(" mm")
                            kind: Math.abs((sp.st.build_xy || 110) - modelData) < 0.01 ? "pri" : "normal"
                            onClicked: backend.setSetting("build_xy", modelData)
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    visible: (sp.st.build_xy || 110) > 110.01
                    Layout.preferredHeight: warnTxt.implicitHeight + 18
                    radius: 10; color: win.cWarnBg; border.color: win.cWarnLine
                    Text {
                        id: warnTxt
                        anchors.fill: parent; anchors.margins: 9
                        wrapMode: Text.WordWrap; font.pixelSize: 12; color: win.cWarnInk
                        text: win.t("Erweitert, noch nicht erprobt: Am Rand ist das Pulver kälter, Teile können sich verziehen oder aufrollen, und ob der Kit über ±55 mm hinaus brennt, zeigt erst ein Test. Laserkorrektur dafür vorher messen – sie ist bis ±60 mm gültig.")
                    }
                }
            }

            // Idealer Baubereich
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Idealer Druckbereich") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: win.t("Bereich mit der gleichmäßigsten Temperatur. Auto-Anordnen packt hier hinein, Teile außerhalb werden markiert. Höchstens so groß wie der Bauraum, bis 130 mm hoch.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        label: win.t("Breite und Tiefe"); unit: "mm"; value: String(sp.st.ideal_xy)
                        onCommitted: (v) => { var n = sp.num(v); if (!isNaN(n)) backend.setSetting("ideal_xy", n) }
                    }
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        label: win.t("Höhe"); unit: "mm"; value: String(sp.st.ideal_z)
                        onCommitted: (v) => { var n = sp.num(v); if (!isNaN(n)) backend.setSetting("ideal_z", n) }
                    }
                    KButton { text: win.t("Standard"); kind: "ghost"; Layout.alignment: Qt.AlignBottom; onClicked: backend.resetIdeal() }
                }
            }

            // Anordnen-Vorgaben
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Auto-Anordnen – Vorgaben") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        label: win.t("Abstand zwischen Teilen"); unit: "mm"; value: String(sp.st.pack_gap)
                        onCommitted: (v) => { var n = sp.num(v); if (n >= 0) backend.setSetting("pack_gap", n) }
                    }
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        label: win.t("Abstand zum Rand"); unit: "mm"; value: String(sp.st.pack_wall)
                        onCommitted: (v) => { var n = sp.num(v); if (n >= 0) backend.setSetting("pack_wall", n) }
                    }
                }
            }

            // Heizstrahler (Lampenleistung)
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Heizstrahler-Leistung (Experte)") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: win.t("Wirkt sofort und bleibt im Kit gespeichert. Der Kit kann den Wert nicht zurückmelden – angezeigt wird, was der Pi zuletzt gesendet hat. Tipp: eine Lampe so einstellen, dass sie gleich hell leuchtet wie eine noch originale.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    Repeater {
                        model: [[win.t("Links"), "left"], [win.t("Rechts"), "right"], [win.t("Vorne"), "front"]]
                        delegate: ColumnLayout {
                            Layout.fillWidth: true; Layout.preferredWidth: 1
                            spacing: 4
                            readonly property var cur: win.kit.lamps ? win.kit.lamps[modelData[1]] : undefined
                            Text {
                                text: win.t(modelData[0]) + "  ·  " + (cur !== undefined ? cur + " %" : win.t("original"))
                                color: win.cMut; font.pixelSize: 12; elide: Text.ElideRight; Layout.fillWidth: true
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 6
                                KField { id: lampF; Layout.fillWidth: true; placeholderText: "0–100"; text: cur !== undefined ? String(cur) : "" }
                                KButton {
                                    text: win.t("Senden")
                                    enabled: sp.ready && sp.num(lampF.text) >= 0 && sp.num(lampF.text) <= 100
                                    onClicked: backend.cmd({ cmd: "lamp", which: modelData[1], percent: sp.num(lampF.text), expert: true })
                                }
                            }
                        }
                    }
                }
                Body {
                    visible: !sp.ready
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: backend.connected && win.kit.connected === true && win.kit.printing !== true && !win.remoteOn ? win.remoteHint
                        : win.t("Senden geht nur mit verbundenem Kit und nicht während des Drucks.")
                }
            }

            // Kalibrierung
            CalibCard { Layout.fillWidth: true; ready: sp.ready; color: "transparent"; border.width: 0 }

            // Laserkorrektur (Scan des Kalibriermusters) – eigenes Fenster
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                readonly property var lc: backend.laserComp || ({})
                Caption { text: win.t("Laserkorrektur") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: !backend.connected ? win.t("Winkligkeit, Verzerrung und Schräglauf aus einem Scan des Kalibriermusters – die Werte liegen am Kit.")
                        : parent.lc.enabled === undefined ? win.t("Das Kit Control am Pi braucht dafür ein Update.")
                        : parent.lc.active ? win.t("Am Kit aktiv – Winkligkeit ") + (parent.lc.skew_deg >= 0 ? "+" : "−") + win.fnum(Math.abs(parent.lc.skew_deg), 3) + "°"
                                             + (parent.lc.grid_max_um ? win.t(", Verzerrung bis ") + win.fnum(parent.lc.grid_max_um, 0) + " µm" : "")
                        : win.t("Am Kit steht alles auf 0 – Jobs gehen unverändert zum Kit.")
                }
                KButton { text: win.t("Laserkorrektur öffnen …"); Layout.fillWidth: true; onClicked: win.openLaser() }
            }

            // Prusa Connect: der Kit meldet sich beim eigenen Connect-Server an
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                readonly property var ci: backend.connectInfo || ({})
                Caption { text: win.t("Prusa Connect") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: !backend.connected ? win.t("Den Kit in Prusa Connect (Local) anzeigen. Connect bietet unter „Drucker hinzufügen“ zwei Dateien an – die hier an den Kit schicken.")
                        : parent.ci.state === undefined ? win.t("Das Kit Control am Pi braucht dafür ein Update.")
                        : !parent.ci.configured ? win.t("Nicht eingerichtet. prusa_printer_settings.ini und connect.der aus Connect auswählen und an den Kit schicken.")
                        : parent.ci.state === "connected" ? win.t("Verbunden mit ") + parent.ci.server + win.t(". Connect zeigt Zustand und Fortschritt; stoppen geht von dort, starten nicht.")
                        : parent.ci.state === "code" ? win.t("Code ") + parent.ci.code + win.t(" – in Connect unter „Drucker hinzufügen“ bestätigen.")
                        : parent.ci.state === "error" ? win.t("Keine Verbindung zu ") + parent.ci.server + ": " + (parent.ci.error || "")
                        : win.t("Verbinde mit ") + parent.ci.server + " …"
                }
                KButton {
                    text: win.t("Dateien an den Kit schicken …"); Layout.fillWidth: true
                    kind: parent.ci.configured ? "" : "pri"; enabled: backend.connected; onClicked: connectDlg.open()
                }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: win.t("Mit dem Modul „Sintratec Kit“ in Connect Local: Adresse des Kits und diesen Schlüssel dort eintragen. Ein neuer Schlüssel ersetzt den alten.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 6
                    KField {
                        id: modKey; Layout.fillWidth: true; readOnly: true
                        text: backend.connectModuleKey; placeholderText: win.t("noch kein Schlüssel")
                    }
                    KButton {
                        text: modKey.text ? win.t("Kopieren") : win.t("Schlüssel erzeugen"); enabled: backend.connected
                        onClicked: if (modKey.text) { modKey.selectAll(); modKey.copy() } else backend.makeConnectModuleKey()
                    }
                }
            }

            // Kopplung
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                readonly property var pi: backend.pairInfo || ({})
                Caption { text: win.t("Kopplung mit dem Kit") }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: parent.pi.paired
                          ? win.t("Dieser PC (") + parent.pi.pc + win.t(") ist mit „") + parent.pi.kit + win.t("“ gekoppelt")
                            + (parent.pi.since ? win.t(" seit ") + Qt.formatDateTime(new Date(parent.pi.since * 1000), "dd.MM.yyyy") : "") + "."
                          : win.t("Nicht gekoppelt. Beim Verbinden zeigt der Kit einen Code, den man hier eingibt. Ohne Kopplung kommt kein Gerät aus dem Netz an den Kit.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    KButton { visible: !parent.parent.pi.paired; text: win.t("Jetzt koppeln"); kind: "pri"; enabled: !!backend.host; onClicked: { sp.close(); backend.pairStart() } }
                    KButton { visible: !!parent.parent.pi.paired; text: win.t("Kopplung an diesem PC vergessen"); kind: "ghost"; onClicked: backend.forgetPairing() }
                }
            }

            // Druckzeit-Schätzung
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Druckzeit-Schätzung") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 12
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        label: win.t("Lasergeschwindigkeit, wenn das Profil keine vorgibt"); unit: win.t("mm/s"); value: String(sp.st.kit_laser_speed)
                        onCommitted: (v) => { var n = sp.num(v); if (n > 0) backend.setSetting("kit_laser_speed", n) }
                    }
                    NumField {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        enabled: !sp.st.est_layer_model.recoat_s
                        label: win.t("Beschichten + Aufwärmen je Schicht"); unit: "s"
                        value: sp.st.est_layer_model.recoat_s ? win.fnum(sp.st.est_layer_model.recoat_s, 0) : String(sp.st.est_recoat_s)
                        onCommitted: (v) => { var n = sp.num(v); if (n > 0) backend.setSetting("est_recoat_s", n) }
                    }
                    KButton { text: win.t("Lernwerte zurücksetzen"); kind: "ghost"; Layout.alignment: Qt.AlignBottom; onClicked: backend.resetEstimate() }
                }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: sp.st.est_layer_model.recoat_s
                          ? win.t("Am Kit gemessen (") + win.fnum(sp.st.est_layer_model.samples, 0) + win.t(" Schichten aus ") + sp.st.est_layer_model.prints
                            + win.t(" Drucken): ") + win.fnum(sp.st.est_layer_model.recoat_s, 0) + win.t(" s je Schicht für Beschichten und Aufwärmen, Laser ×") + win.fnum(sp.st.est_layer_model.scan_k, 2) + "."
                          : win.t("Noch nicht gemessen: Kit Control lernt die Schichtzeiten aus jedem Druck (Pi-Update nötig). Bis dahin gilt der Wert oben.")
                }
            }

            // Start
            ColumnLayout {
                Layout.fillWidth: true; spacing: 4
                Caption { text: win.t("Beim Start") }
                KCheck { text: win.t("Nach Updates suchen"); checked: sp.st.check_updates === true; onToggled: backend.setSetting("check_updates", checked) }
                KCheck { text: win.t("Mit dem zuletzt verwendeten Kit verbinden"); checked: sp.st.auto_connect === true; onToggled: backend.setSetting("auto_connect", checked) }
                KCheck { text: win.t("Windows-Benachrichtigungen (Druck fertig, Aufheizen fertig, Fehler)"); checked: sp.st.notify === true; onToggled: backend.setSetting("notify", checked) }
            }

            // Ordner / Info
            ColumnLayout {
                Layout.fillWidth: true; spacing: 6
                Caption { text: win.t("Ordner und Info") }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    KButton { text: win.t("Profile"); Layout.fillWidth: true; Layout.preferredWidth: 1; onClicked: backend.openFolder("profiles") }
                    KButton { text: win.t("Temperaturprotokolle"); Layout.fillWidth: true; Layout.preferredWidth: 1; onClicked: backend.openFolder("logs") }
                    KButton { text: win.t("Einstellungen"); Layout.fillWidth: true; Layout.preferredWidth: 1; onClicked: backend.openFolder("data") }
                }
                Body {
                    Layout.fillWidth: true; font.pixelSize: 12; color: win.cMut
                    text: win.t("Kit Control ") + backend.version + win.t(" · github.com/martinronz2684/kit_control")
                }
            }
        }
    }
}
