// Niri on Omarchy: workspace and window state from niri, for bar widgets.
//
// Quickshell has a Hyprland module but none for niri, so this follows
// `niri msg --json event-stream`: the first events carry the full state, the
// rest are changes. A widget loads it with a Loader only when NIRI_SOCKET is
// set, so under Hyprland this file is never read.
//
// Bindings that call the lookup functions re-evaluate on every change,
// because each function reads `revision`.

import QtQuick
import Quickshell
import Quickshell.Io

Item {
  id: niri
  visible: false

  // id -> workspace object as niri reports it (id, idx, name, output,
  // is_active, is_focused, is_urgent, active_window_id).
  property var workspaces: ({})
  // window id -> workspace id.
  property var windowWorkspace: ({})
  property int revision: 0

  // The workspace for bar slot `number` on `output`: the one named
  // String(number) if the config names workspaces, else the number'th one on
  // that output. `local` is the slot's 1-based position on the output.
  function workspaceFor(number, output, local) {
    revision
    var byIdx = null
    for (var id in workspaces) {
      var ws = workspaces[id]
      if (ws.name === String(number)) return ws
      if (!byIdx && ws.name === null && ws.output === output && ws.idx === local) byIdx = ws
    }
    return byIdx
  }

  function occupied(ws) {
    revision
    if (!ws) return false
    for (var win in windowWorkspace)
      if (windowWorkspace[win] === ws.id) return true
    return false
  }

  // Active means shown on its output; niri keeps one active per output.
  function active(ws) {
    revision
    return !!ws && !!workspaces[ws.id] && workspaces[ws.id].is_active
  }

  // Focus by id over niri's socket. `niri msg action focus-workspace` reads a
  // number as an index on the focused monitor, so it can't reach a workspace
  // named "14" on another monitor, and `focus-monitor` warps the pointer to
  // the middle of the screen. (Not named focus: that is every Item's own
  // property and would hide the function.)
  function focusWorkspace(ws) {
    if (!ws) return
    Quickshell.execDetached(["python3", "-c",
      "import json, os, socket, sys\n"
      + "s = socket.socket(socket.AF_UNIX)\n"
      + "s.connect(os.environ['NIRI_SOCKET'])\n"
      + "s.sendall((json.dumps({'Action': {'FocusWorkspace': {'reference': {'Id': int(sys.argv[1])}}}}) + '\\n').encode())\n"
      + "s.makefile().readline()\n",
      String(ws.id)])
  }

  function handle(line) {
    var event
    try { event = JSON.parse(line) } catch (e) { return }

    if (event.WorkspacesChanged) {
      var all = {}
      event.WorkspacesChanged.workspaces.forEach(function(ws) { all[ws.id] = ws })
      workspaces = all
    } else if (event.WorkspaceActivated) {
      var target = workspaces[event.WorkspaceActivated.id]
      if (!target) return
      var focused = event.WorkspaceActivated.focused
      for (var id in workspaces) {
        var ws = workspaces[id]
        if (ws.output === target.output) ws.is_active = (ws === target)
        if (focused) ws.is_focused = (ws === target)
      }
    } else if (event.WorkspaceUrgencyChanged) {
      var urgent = workspaces[event.WorkspaceUrgencyChanged.id]
      if (urgent) urgent.is_urgent = event.WorkspaceUrgencyChanged.urgent
    } else if (event.WindowsChanged) {
      var map = {}
      event.WindowsChanged.windows.forEach(function(w) { map[w.id] = w.workspace_id })
      windowWorkspace = map
    } else if (event.WindowOpenedOrChanged) {
      var w = event.WindowOpenedOrChanged.window
      windowWorkspace[w.id] = w.workspace_id
    } else if (event.WindowClosed) {
      delete windowWorkspace[event.WindowClosed.id]
    } else {
      return
    }
    revision++
  }

  Process {
    id: stream
    command: ["niri", "msg", "--json", "event-stream"]
    running: true
    stdout: SplitParser {
      onRead: function(line) { niri.handle(line) }
    }
    // niri restarting its socket, or a hiccup: reconnect.
    onExited: retry.start()
  }

  Timer {
    id: retry
    interval: 2000
    onTriggered: stream.running = true
  }
}
