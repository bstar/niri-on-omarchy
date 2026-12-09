pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io

// Which compositor the shell runs under, and the focused output's name, for
// code that would otherwise ask Quickshell.Hyprland directly.
//
// Added by niri-on-omarchy. Under Hyprland, and under niri with noa-hyprd, it
// reads Quickshell.Hyprland as before; under niri without the daemon it
// follows `niri msg --json event-stream`, which also keeps niri's window
// list for notification click-to-focus.
Singleton {
  id: root

  // In the niri session HYPRLAND_INSTANCE_SIGNATURE names noa-hyprd, which
  // answers Hyprland's IPC from niri, so `hyprland` is true there as well and
  // the shell runs as it does under Hyprland. `niri` is the fallback for a
  // niri session whose daemon didn't start (noa-launch-shell unsets the
  // signature then).
  readonly property bool hyprland: !!Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE")
  readonly property bool niri: !hyprland && !!Quickshell.env("NIRI_SOCKET")
  // Hyprland's focus grab protocol: Hyprland has it, and niri does with this
  // project's patch (noa-launch-shell sets NOA_FOCUS_GRAB from niri's version).
  readonly property bool focusGrab: hyprland && String(Quickshell.env("NOA_FOCUS_GRAB") || "") !== "0"

  readonly property string focusedOutput: hyprland
    ? (Hyprland.focusedMonitor ? String(Hyprland.focusedMonitor.name || "") : "")
    : niriFocusedOutput

  // Where notifications show, from niri's `environment {}` block:
  //   NOA_NOTIFICATIONS_OUTPUT  an output name ("DP-4"); unset follows focus
  //   NOA_NOTIFICATIONS_CORNER  "top-right" (default) or "bottom-right"
  //   NOA_NOTIFICATIONS_MARGIN  extra pixels between the deck and the screen's
  //                             right and bottom edges, to clear window
  //                             borders (default 0)
  readonly property string notificationOutput: String(Quickshell.env("NOA_NOTIFICATIONS_OUTPUT") || "")
  readonly property string notificationCorner:
    String(Quickshell.env("NOA_NOTIFICATIONS_CORNER") || "") === "bottom-right" ? "bottom-right" : "top-right"

  readonly property int notificationMargin: Math.max(0, parseInt(Quickshell.env("NOA_NOTIFICATIONS_MARGIN") || "0") || 0)

  property string niriFocusedOutput: ""
  property var niriWorkspaceOutputs: ({})
  // niri's windows by id, as `niri msg --json windows` reports them.
  property var niriWindows: ({})

  function setNiriWindow(win) {
    var next = Object.assign({}, niriWindows)
    if (win.is_focused) {
      for (var id in next)
        if (next[id].is_focused) next[id] = Object.assign({}, next[id], { is_focused: false })
    }
    next[win.id] = win
    niriWindows = next
  }

  function focusNiriWindow(id) {
    if (!niri || !(Number(id) > 0)) return
    Quickshell.execDetached(["niri", "msg", "action", "focus-window", "--id", String(Number(id))])
  }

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
    } else if (event.WindowsChanged) {
      var windows = {}
      event.WindowsChanged.windows.forEach(function(w) { windows[w.id] = w })
      niriWindows = windows
    } else if (event.WindowOpenedOrChanged) {
      setNiriWindow(event.WindowOpenedOrChanged.window)
    } else if (event.WindowClosed) {
      var left = Object.assign({}, niriWindows)
      delete left[event.WindowClosed.id]
      niriWindows = left
    } else if (event.WindowFocusChanged) {
      var focused = event.WindowFocusChanged.id
      var all = {}
      for (var id in niriWindows)
        all[id] = Object.assign({}, niriWindows[id], { is_focused: Number(id) === focused })
      niriWindows = all
    } else if (event.WindowFocusTimestampChanged) {
      var e = event.WindowFocusTimestampChanged
      if (niriWindows[e.id])
        setNiriWindow(Object.assign({}, niriWindows[e.id], { focus_timestamp: e.focus_timestamp }))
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
