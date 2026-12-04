pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io

// Which compositor the shell runs under, and the focused output's name, for
// code that would otherwise ask Quickshell.Hyprland directly.
//
// Added by niri-on-omarchy. Under Hyprland it reads Quickshell.Hyprland as
// before; under niri it follows `niri msg --json event-stream`.
Singleton {
  id: root

  readonly property bool hyprland: !!Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE")
  readonly property bool niri: !hyprland && !!Quickshell.env("NIRI_SOCKET")

  readonly property string focusedOutput: hyprland
    ? (Hyprland.focusedMonitor ? String(Hyprland.focusedMonitor.name || "") : "")
    : niriFocusedOutput

  property string niriFocusedOutput: ""
  property var niriWorkspaceOutputs: ({})

  function handleNiri(line) {
    var event
    try { event = JSON.parse(line) } catch (e) { return }

    if (event.WorkspacesChanged) {
      var outputs = {}
      event.WorkspacesChanged.workspaces.forEach(function(ws) {
        outputs[ws.id] = ws.output
        if (ws.is_focused && ws.output) root.niriFocusedOutput = ws.output
      })
      niriWorkspaceOutputs = outputs
    } else if (event.WorkspaceActivated && event.WorkspaceActivated.focused) {
      var output = niriWorkspaceOutputs[event.WorkspaceActivated.id]
      if (output) niriFocusedOutput = output
    }
  }

  Process {
    id: niriEvents
    running: root.niri
    command: ["niri", "msg", "--json", "event-stream"]
    stdout: SplitParser {
      onRead: function(line) { root.handleNiri(line) }
    }
    onExited: if (root.niri) niriRetry.start()
  }

  Timer {
    id: niriRetry
    interval: 2000
    onTriggered: niriEvents.running = true
  }
}
