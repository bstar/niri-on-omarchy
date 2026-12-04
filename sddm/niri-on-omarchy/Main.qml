import QtQuick 2.0
import SddmComponents 2.0

// Niri on Omarchy login theme: Omarchy's theme (omarchy-settings,
// /usr/share/sddm/themes/omarchy) plus a session switcher.

Rectangle {
  id: root
  width: 640
  height: 480
  color: "#1a1b26"

  property string currentUser: userModel.lastUser
  property bool loginFailed: false
  // Niri on Omarchy: everything below up to Connections replaces Omarchy's
  // fixed session choice with a list the user can cycle with Tab.
  readonly property string omarchyTheme: "file:///usr/share/sddm/themes/omarchy/"

  // SDDM's session model answers its own roles (name, file), not Qt's
  // DisplayRole, so read it through a Repeater and build the list once the
  // entries exist.
  Repeater {
    id: sessionList
    model: sessionModel
    delegate: Item {
      required property string name
      required property string file
    }
    onItemAdded: root.buildSessions()
    onItemRemoved: root.buildSessions()
  }

  // Each entry is { index, label }. Omarchy's session comes first: its own
  // omarchy.desktop, or else the uwsm Hyprland one. Other ways of starting
  // Hyprland are left out; everything else (niri, ...) follows by name.
  property var sessions: []
  property int choice: 0
  property int sessionIndex: sessions.length > 0 ? sessions[choice].index : sessionModel.lastIndex

  function baseName(path) {
    return path.substring(path.lastIndexOf("/") + 1).toLowerCase()
  }

  function buildSessions() {
    var omarchy = -1, fallback = -1, others = []
    for (var i = 0; i < sessionList.count; i++) {
      var item = sessionList.itemAt(i)
      if (!item) continue
      var base = baseName(item.file)
      if (base === "omarchy.desktop") omarchy = i
      else if (base.indexOf("hyprland") !== -1) { if (base.indexOf("uwsm") !== -1) fallback = i }
      else others.push({ index: i, label: item.name.toLowerCase() })
    }
    if (omarchy < 0) omarchy = fallback
    var list = omarchy >= 0 ? [{ index: omarchy, label: "omarchy" }].concat(others) : others

    // Start on the session used last time if it's offered, else Omarchy's.
    var start = 0
    for (var j = 0; j < list.length; j++)
      if (list[j].index === sessionModel.lastIndex) start = j
    sessions = list
    choice = start
  }

  function cycleSession(step) {
    if (sessions.length < 2) return
    choice = (choice + step + sessions.length) % sessions.length
  }

  Connections {
    target: sddm
    function onLoginFailed() {
      root.loginFailed = true
      password.text = ""
      password.focus = true
    }
    function onLoginSucceeded() {
      root.loginFailed = false
    }
  }

  Column {
    anchors.centerIn: parent
    spacing: 40

    Image {
      id: logo
      source: root.omarchyTheme + "logo.png"
      width: Math.min(sourceSize.width, root.width * 0.8)
      height: sourceSize.width > 0 ? Math.round(width * sourceSize.height / sourceSize.width) : 0
      fillMode: Image.PreserveAspectFit
      anchors.horizontalCenter: parent.horizontalCenter
    }

    Row {
      anchors.horizontalCenter: parent.horizontalCenter
      spacing: 15

      Image {
        source: root.loginFailed ? root.omarchyTheme + "lock-failed.png" : root.omarchyTheme + "lock.png"
        width: 34
        height: 38
        fillMode: Image.PreserveAspectFit
        anchors.verticalCenter: parent.verticalCenter
      }

      Item {
        width: entry.width
        height: entry.height

        Image {
          id: entry
          source: root.loginFailed ? root.omarchyTheme + "entry-failed.png" : root.omarchyTheme + "entry.png"
          anchors.centerIn: parent
        }

        Row {
          anchors.left: parent.left
          anchors.leftMargin: 20
          anchors.verticalCenter: parent.verticalCenter
          spacing: 5

          Repeater {
            model: Math.min(password.text.length, 21)

            Image {
              source: root.omarchyTheme + "bullet.png"
              width: 7
              height: 7
            }
          }
        }

        TextInput {
          id: password
          anchors.fill: parent
          anchors.leftMargin: 20
          anchors.rightMargin: 20
          verticalAlignment: TextInput.AlignVCenter
          echoMode: TextInput.Password
          font.family: "JetBrainsMono Nerd Font"
          font.pixelSize: 24
          font.letterSpacing: 5
          passwordCharacter: "\u2022"
          color: "transparent"
          selectionColor: "transparent"
          selectedTextColor: "transparent"
          cursorDelegate: Item {}
          focus: true

          onTextChanged: root.loginFailed = false

          Keys.onPressed: {
            if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
              root.cycleSession(event.key === Qt.Key_Backtab ? -1 : 1)
              event.accepted = true
              return
            }
            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
              sddm.login(root.currentUser, password.text, root.sessionIndex)
              event.accepted = true
            }
          }
        }
      }
    }

    // Niri on Omarchy: the session switcher. Click or press Tab to change.
    Text {
      anchors.horizontalCenter: parent.horizontalCenter
      visible: root.sessions.length > 1
      text: "\u2039  " + (root.sessions.length > 0 ? root.sessions[root.choice].label : "") + "  \u203a"
      color: sessionMouse.containsMouse ? "#a9b1d6" : "#565f89"
      font.family: "JetBrainsMono Nerd Font"
      font.pixelSize: 18
      font.letterSpacing: 2

      MouseArea {
        id: sessionMouse
        anchors.fill: parent
        anchors.margins: -10
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: function(mouse) {
          root.cycleSession(mouse.button === Qt.RightButton ? -1 : 1)
          password.forceActiveFocus()
        }
      }
    }
  }

  Component.onCompleted: password.forceActiveFocus()
}
