"""The daemon: Hyprland's two sockets, served from a niri session.

It creates $XDG_RUNTIME_DIR/hypr/<signature>/.socket.sock (requests) and
.socket2.sock (events), where the real hyprctl and Quickshell's Hyprland
module look for them when HYPRLAND_INSTANCE_SIGNATURE is <signature>.
"""

import asyncio
import json
import os
import signal
import socket
import struct
import sys

from . import niri, niriconfig
from .commands import Commands
from .events import diff, snapshot
from .luahost import LuaHost
from .niri import NiriError
from .view import MonitorIds, View

DEBUG = bool(os.environ.get("NOA_HYPRD_DEBUG"))
LINE_LIMIT = 16 * 1024 * 1024  # one niri event carries every window


def signature(niri_socket=None):
    """One signature per niri process: the socket name carries niri's pid."""
    name = os.path.basename(niri_socket or niri.socket_path())
    return "noa-" + name.removesuffix(".sock").removeprefix("niri.")


def instance_dir(sig=None):
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(runtime, "hypr", sig or signature())


def peer(writer):
    """Who is on the other end of a connection, for the debug log."""
    try:
        creds = writer.get_extra_info("socket").getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid = struct.unpack("3i", creds)[0]
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f"{pid} " + f.read().replace(b"\0", b" ").decode(errors="replace").strip()[:100]
    except (OSError, AttributeError, struct.error):
        return "?"


def log(message):
    print(message, file=sys.stderr, flush=True)


class Daemon:
    def __init__(self):
        self.state = niri.State()
        self.monitor_ids = MonitorIds()
        self.commands = Commands(self.view, log=log)
        self.listeners = set()
        self.host = None
        self.host_queue = None
        self.hosting = None
        self.last = None
        self.outputs_seen = None

    def refresh_outputs(self):
        try:
            self.state.outputs = niri.request("Outputs")
        except NiriError as e:
            log(f"noa-hyprd: can't read niri's outputs: {e}")
        for name in sorted(self.state.outputs):
            self.monitor_ids.get(name)

    def view(self, fresh_outputs=False):
        if fresh_outputs:
            self.refresh_outputs()
        return View(self.state, self.monitor_ids)

    async def handle_request(self, reader, writer):
        try:
            # hyprctl writes its request and waits for the answer without
            # closing its side, so one read is the whole request.
            who = peer(writer) if DEBUG else ""
            raw = await asyncio.wait_for(reader.read(65536), timeout=5)
            answer = await asyncio.to_thread(self.commands.handle, raw.decode(errors="replace"))
            if DEBUG:
                log(f"noa-hyprd: {raw!r} -> {len(answer)} bytes: {answer[:60]!r} [{who}]")
            writer.write(answer.encode())
            await writer.drain()
        except (asyncio.TimeoutError, ConnectionError, OSError):
            pass
        finally:
            writer.close()

    async def handle_listener(self, reader, writer):
        self.listeners.add(writer)
        # Hyprland sends nothing until something changes, and Quickshell only
        # learns the active window from an event, so a new listener is told
        # which window has focus now.
        if self.last and self.last["active"]:
            writer.write(f'activewindowv2>>{self.last["active"]}\n'.encode())
        try:
            await reader.read()  # listeners only read; this returns when one leaves
        except (ConnectionError, OSError):
            pass
        finally:
            self.listeners.discard(writer)
            writer.close()

    def emit(self, lines):
        if not lines:
            return
        data = "".join(line + "\n" for line in lines).encode()
        for writer in list(self.listeners):
            try:
                writer.write(data)
            except (ConnectionError, OSError):
                self.listeners.discard(writer)

    def on_niri_event(self, event):
        known = set(self.state.windows)
        name = self.state.apply(event)
        if name is None:
            return
        if name == "WindowOpenedOrChanged" and self.state.special_seeding:
            window = event[name]["window"]
            if window["id"] not in known:
                asyncio.get_running_loop().run_in_executor(None, self.settle_special, window)
        # niri's stream has no output events. An output coming or going
        # changes which outputs the workspaces are on, and a config reload
        # can change any of them.
        outputs = frozenset(ws.get("output") for ws in self.state.workspaces.values() if ws.get("output"))
        if outputs != self.outputs_seen or name == "ConfigLoaded":
            self.outputs_seen = outputs
            self.refresh_outputs()
        now = snapshot(self.view())
        lines = diff(self.last, now)
        self.emit(lines)
        self.last = now
        if lines and self.host_queue is not None:
            self.host_queue.put_nowait(lines)

    def settle_special(self, window):
        try:
            self.commands.window_opened(window)
        except (NiriError, OSError) as e:
            log(f"noa-hyprd: special workspace: {e}")

    async def start_host(self):
        """Load the Lua config beside the daemon; handlers run one batch at a
        time, off the loop, so a slow one can't hold up requests."""
        if os.environ.get("NOA_HYPRD_LUA") == "0":
            return
        host = LuaHost(self.commands, self.view, entry=os.environ.get("NOA_HYPRD_CONFIG"), log=log)
        if not await asyncio.to_thread(host.start):
            return
        self.host = self.commands.host = host
        self.host_queue = asyncio.Queue()
        log(f"noa-hyprd: Lua config loaded from {host.entry}")
        while True:
            lines = await self.host_queue.get()
            await asyncio.to_thread(host.events, lines)

    async def keep_config(self, path, version):
        """Keep niri's included config in step with the Hyprland config, and
        reload the Lua host with it, so both always come from the same files."""
        seen, first = None, True
        while True:
            try:
                listed = []
                text, files = await asyncio.to_thread(niriconfig.render, signature(), version,
                                                      os.environ.get("NOA_HYPRD_CONFIG"), listed=listed)
                wrong = await asyncio.to_thread(niriconfig.problem, text)
                if wrong:
                    # Keep the part every command needs, drop the rest.
                    log(f"noa-hyprd: niri refuses the generated config, left out: {wrong}")
                    text = niriconfig.head(signature(), version)
                    listed = []
                self.commands.binds = listed
                if await asyncio.to_thread(niriconfig.write, path, text):
                    log(f"noa-hyprd: wrote {path}")
                seen = niriconfig.stamps(files)
            except (RuntimeError, ValueError, OSError) as e:
                log(f"noa-hyprd: can't write {path}: {e}")
                if seen is None:
                    return
                seen = niriconfig.stamps(seen)
            if not first:
                self.restart_host()
            first = False
            while niriconfig.stamps(seen) == seen:
                await asyncio.sleep(2)
            await asyncio.sleep(0.5)  # let whoever is writing finish
            log("noa-hyprd: the Hyprland config changed")

    def restart_host(self):
        if self.hosting:
            self.hosting.cancel()
        if self.host:
            host, self.host = self.host, None
            self.commands.host = None
            host.stop()
        self.host_queue = None
        self.hosting = asyncio.create_task(self.start_host())

    async def follow_niri(self):
        reader, writer = await asyncio.open_unix_connection(niri.socket_path(), limit=LINE_LIMIT)
        writer.write(b'"EventStream"\n')
        await writer.drain()
        first = json.loads(await reader.readline())
        if "Ok" not in first:
            raise NiriError(str(first))
        while True:
            line = await reader.readline()
            if not line:
                return  # niri is gone, and the session with it
            try:
                self.on_niri_event(json.loads(line))
            except Exception as e:  # one odd event must not end the daemon
                log(f"noa-hyprd: skipped a niri event: {type(e).__name__}: {e}")


def claim(directory):
    """Make the instance directory ours. False if another daemon serves it."""
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, ".socket.sock")
    if os.path.exists(path):
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.connect(path)
                return False
            except OSError:
                pass  # left behind by a daemon that died
    for name in (".socket.sock", ".socket2.sock"):
        try:
            os.unlink(os.path.join(directory, name))
        except FileNotFoundError:
            pass
    return True


async def serve(kdl_path=None):
    """`kdl_path`: the file niri's config includes, to keep up to date."""
    directory = instance_dir()
    if not claim(directory):
        log(f"noa-hyprd: already running for {directory}")
        return 0
    daemon = Daemon()
    version = niri.request("Version")
    daemon.state.features = niri.features(version)
    daemon.refresh_outputs()
    requests = await asyncio.start_unix_server(daemon.handle_request, os.path.join(directory, ".socket.sock"))
    events = await asyncio.start_unix_server(daemon.handle_listener, os.path.join(directory, ".socket2.sock"))
    # hyprctl's `instances` reads this: pid, then the Wayland display.
    with open(os.path.join(directory, "hyprland.lock"), "w") as lock:
        lock.write(f"{os.getpid()}\n{os.environ.get('WAYLAND_DISPLAY', '')}\n")
    log(f"noa-hyprd: serving {directory}")

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        loop.add_signal_handler(sig, stop.set)
    follow = asyncio.create_task(daemon.follow_niri())
    daemon.hosting = asyncio.create_task(daemon.start_host())
    keeping = asyncio.create_task(daemon.keep_config(kdl_path, version)) if kdl_path else None
    stopped = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait({follow, stopped}, return_when=asyncio.FIRST_COMPLETED)
        if follow.done() and follow.exception():
            log(f"noa-hyprd: lost niri: {follow.exception()}")
            return 1
        return 0
    finally:
        follow.cancel()
        stopped.cancel()
        if daemon.hosting:
            daemon.hosting.cancel()
        if keeping:
            keeping.cancel()
        if daemon.host:
            daemon.host.stop()
        requests.close()
        events.close()
        for name in (".socket.sock", ".socket2.sock", "hyprland.lock"):
            try:
                os.unlink(os.path.join(directory, name))
            except FileNotFoundError:
                pass
        try:
            os.rmdir(directory)
        except OSError:
            pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--signature"]:
        print(signature())
        return 0
    if argv[:1] == ["binds"]:
        from . import binds
        return binds.main(argv[1:])
    kdl_path = None
    if argv == ["--session"]:
        kdl_path = niriconfig.default_path()
    elif len(argv) == 2 and argv[0] == "--session":
        kdl_path = argv[1]
    elif argv:
        print("usage: noa-hyprd [--session [file] | --signature | binds [--json | --kdl] [hyprland.lua]]", file=sys.stderr)
        return 2
    try:
        return asyncio.run(serve(kdl_path))
    except NiriError as e:
        log(f"noa-hyprd: {e}")
        return 1
