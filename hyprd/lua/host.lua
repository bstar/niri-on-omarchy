-- Load a Hyprland Lua config (Omarchy's) against a stand-in `hl` that only
-- records what the config asks for, and print the record as JSON.
--
--   lua host.lua ~/.config/hypr/hyprland.lua
--   lua host.lua --live ~/.config/hypr/hyprland.lua
--
-- With --live it then stays, holding the config's functions, and the daemon
-- (noa_hyprd/luahost.py) talks to it in JSON lines over stdin and stdout:
--
--   daemon: {"call":"bind","keys":"SUPER + A"}     run that bind's function
--           {"call":"eval","code":"o.universal_paste"}
--           {"call":"event","name":"window.open","args":[...]}
--           {"call":"timer","id":3}
--   host:   {"rpc":"dispatch","dsp":"focus","args":{...}}   and waits for a line
--           {"rpc":"get","what":"active_window","args":[]}  and waits for a line
--           {"note":"timer","id":3,"ms":16,"repeat":true,"enabled":true}
--           {"done":true} or {"done":true,"error":"..."}    the call is over
--
-- Nothing is applied and nothing is written: files opened for writing go
-- nowhere, os.execute/remove/rename do nothing. io.popen still runs, because
-- the config probes the machine with it (hardware checks, listing its own
-- files); every command it ran is in the output under "popen".
--
-- Without --live, queries (hl.get_active_window and the like) have no
-- session to ask, so they answer nil or an empty list. Code that needs them
-- runs later, from binds and event handlers, which are recorded, not called.

local here = arg[0]:match("^(.*)/[^/]*$")
package.path = here .. "/?.lua;" .. package.path
local common = require("common")

local live = arg[1] == "--live"
local entry = arg[live and 2 or 1]
if not entry then
  io.stderr:write("usage: lua host.lua [--live] <hyprland.lua>\n")
  os.exit(2)
end

-- The daemon's line of the conversation. The config's own output must not
-- get into it, so print and writes to stdout go to stderr.
local out, input, err = io.stdout, io.stdin, io.stderr
if live then
  out:setvbuf("line")
  print = function(...)
    local parts = {}
    for i = 1, select("#", ...) do
      parts[i] = tostring((select(i, ...)))
    end
    err:write(table.concat(parts, "\t"), "\n")
  end
  io.stdout = err
  io.write = function(...) return err:write(...) end
  io.read = function() return nil end
  io.stdin = nil
end

local function send(message)
  out:write(common.encode(message), "\n")
  out:flush()
end

local function rpc(message)
  send(message)
  local line = input:read("l")
  if not line then
    os.exit(0)  -- the daemon is gone
  end
  return common.decode(line)
end

local record = { binds = {}, unbinds = {}, calls = {}, popen = {}, problems = {}, writes = {} }

-- Side effects the config must not have here.

local real_open, real_popen = io.open, io.popen
local sink = setmetatable({}, { __index = function() return function() return true end end })

-- The shell's list of global shortcuts. Hyprland reaches the shell through
-- hyprland_global_shortcuts_v1, which only niri with the global-shortcuts
-- patch has; without the list, Omarchy's helpers fall back to the command
-- that does the same.
local shortcuts = "/default/omarchy/shortcuts"
local global_shortcuts = os.getenv("NOA_HYPRD_GLOBAL_SHORTCUTS") == "1"

io.open = function(path, mode)
  if mode and mode:find("[wa+]") then
    record.writes[#record.writes + 1] = tostring(path)
    return sink
  end
  if not global_shortcuts and type(path) == "string" and path:sub(-#shortcuts) == shortcuts then
    return nil, "not used under niri"
  end
  return real_open(path, mode)
end
io.popen = function(command, mode)
  if mode and mode:find("w") then
    return sink
  end
  record.popen[#record.popen + 1] = command
  return real_popen(command, mode)
end
os.execute = function() return true, "exit", 0 end
os.remove = function() return nil, "not removed" end
os.rename = function() return nil, "not renamed" end

-- The stand-in.

local handle = setmetatable({}, { __index = function() return function() end end })
local lists = { get_windows = true, get_monitors = true, get_workspaces = true, get_workspace_windows = true, get_layers = true }

local function note(name, ...)
  local list = record.calls[name]
  if not list then
    list = {}
    record.calls[name] = list
  end
  list[#list + 1] = { n = select("#", ...), ... }
end

local function recorder(path)
  return setmetatable({}, {
    __index = function(_, key)
      return recorder(path .. "." .. key)
    end,
    __call = function(_, ...)
      note(path, ...)
      return handle
    end,
  })
end

local functions = {}  -- bind order -> its function
local handlers = {}   -- event name -> functions
local timers = {}     -- id -> { fn, ms, repeating, enabled }

local function timer_note(id)
  local t = timers[id]
  send({ note = "timer", id = id, ms = t.ms, ["repeat"] = t.repeating, enabled = t.enabled })
end

local function dispatch(node)
  if type(node) == "function" then
    return node()
  end
  if type(node) ~= "table" or not rawget(node, "__dsp") then
    return false
  end
  local reply = rpc({ rpc = "dispatch", dsp = node.__dsp, args = node.args })
  return reply and reply.ok or false
end

local bind_order = 0
local stub = {
  dsp = common.dsp(""),
  bind = function(keys, action, opts)
    bind_order = bind_order + 1
    record.binds[#record.binds + 1] = { order = bind_order, keys = keys, action = action, opts = opts }
    if type(action) == "function" then
      functions[bind_order] = action
    end
    return handle
  end,
  unbind = function(keys)
    bind_order = bind_order + 1
    record.unbinds[#record.unbinds + 1] = { order = bind_order, keys = keys }
  end,
}

if live then
  stub.dispatch = dispatch
  stub.exec_cmd = function(command)
    return dispatch({ __dsp = "exec_cmd", args = command })
  end
  stub.on = function(name, fn)
    note("on", name, fn)
    if type(fn) == "function" then
      handlers[name] = handlers[name] or {}
      table.insert(handlers[name], fn)
    end
    return handle
  end
  stub.timer = function(fn, opts)
    note("timer", fn, opts)
    opts = type(opts) == "table" and opts or {}
    local id = #timers + 1
    timers[id] = { fn = fn, ms = tonumber(opts.timeout) or 0, repeating = opts.type == "repeat", enabled = true }
    timer_note(id)
    return {
      set_enabled = function(_, enabled)
        if timers[id].enabled ~= (enabled and true or false) then
          timers[id].enabled = enabled and true or false
          timer_note(id)
        end
      end,
      set_timeout = function(_, ms)
        timers[id].ms = tonumber(ms) or timers[id].ms
        timer_note(id)
      end,
    }
  end
end

hl = setmetatable(stub, {
  __index = function(_, key)
    if key:match("^get_") then
      return function(...)
        note(key, ...)
        if live and key ~= "get_config" then
          local reply = rpc({ rpc = "get", what = key:sub(5), args = { ... } })
          local value = reply and reply.value
          if value == nil and lists[key] then
            return {}
          end
          return value
        end
        if lists[key] then
          return {}
        end
        return nil
      end
    end
    return recorder(key)
  end,
})

-- Run the config. A module that fails is noted and the rest still loads.

local real_require = require
function require(name)
  local ok, result = pcall(real_require, name)
  if ok then
    return result
  end
  record.problems[#record.problems + 1] = { module = name, error = tostring(result) }
  package.loaded[name] = true
  return true
end

-- The files the config is made of, for whoever wants to know when it changes.
record.files = { entry }
local real_dofile = dofile
function dofile(path)
  if type(path) == "string" then
    record.files[#record.files + 1] = path
  end
  return real_dofile(path)
end

local ok, problem = pcall(dofile, entry)
if not ok then
  record.problems[#record.problems + 1] = { module = entry, error = tostring(problem) }
end
dofile = real_dofile
for name in pairs(package.loaded) do
  local path = type(name) == "string" and package.searchpath(name, package.path)
  if path then
    record.files[#record.files + 1] = path
  end
end

-- Omarchy keeps, for each bind that is a Lua function, the command or the
-- Lua expression that does the same (for its keybindings menu).
local commands = type(o) == "table" and o.bind_commands or {}
local expressions = type(o) == "table" and o.bind_expressions or {}
local function describe(fn)
  return { __function = true, command = commands[fn], expression = expressions[fn] }
end

-- Arguments may hold nils, so lists carry their length in `n`.
for _, list in pairs(record.calls) do
  for i, call in ipairs(list) do
    local args = {}
    for j = 1, call.n do
      args[j] = call[j] == nil and "\0nil" or call[j]
    end
    list[i] = args
  end
end

local text = common.encode(record, describe):gsub('"\\u0000nil"', "null")
if not live then
  out:write(text, "\n")
  os.exit(0)
end

-- Live: the record first, then one call at a time, for as long as the daemon
-- keeps its end open.

out:write('{"ready":', text, "}\n")
out:flush()

local function normal(keys)
  local parts = {}
  for part in tostring(keys):gmatch("[^+]+") do
    parts[#parts + 1] = part:match("^%s*(.-)%s*$"):upper()
  end
  return table.concat(parts, " + ")
end

local calls = {}

function calls.bind(request)
  -- The last function bound to these keys that an unbind hasn't removed
  -- since; a bind for the key's release is a different bind.
  local wanted, found, at = normal(request.keys), nil, 0
  for _, bind in ipairs(record.binds) do
    local release = type(bind.opts) == "table" and bind.opts.release or false
    if normal(bind.keys) == wanted and functions[bind.order] and (release and true or false) == (request.release or false) then
      found, at = functions[bind.order], bind.order
    end
  end
  for _, unbind in ipairs(record.unbinds) do
    if unbind.order > at and normal(unbind.keys) == wanted then
      found = nil
    end
  end
  if not found then
    error("no Lua function is bound to " .. tostring(request.keys), 0)
  end
  found()
end

function calls.eval(request)
  local chunk = load("return " .. request.code, "=eval", "t") or assert(load(request.code, "=eval", "t"))
  local result = chunk()
  if type(result) == "function" or (type(result) == "table" and rawget(result, "__dsp")) then
    dispatch(result)
  end
end

function calls.event(request)
  local args = request.args or {}
  for _, fn in ipairs(handlers[request.name] or {}) do
    local ok, problem = pcall(fn, table.unpack(args, 1, request.n or #args))
    if not ok then
      err:write("noa-hyprd: hl.on(" .. request.name .. "): " .. tostring(problem) .. "\n")
    end
  end
end

function calls.timer(request)
  local t = timers[request.id]
  if not t or not t.enabled then
    return
  end
  if not t.repeating then
    t.enabled = false
  end
  t.fn()
end

for line in input:lines() do
  local ok, request = pcall(common.decode, line)
  local fn = ok and type(request) == "table" and calls[request.call]
  if not fn then
    send({ done = true, error = "not a call" })
  else
    local good, problem = xpcall(fn, function(e) return tostring(e) end, request)
    send({ done = true, error = (not good) and problem or nil })
  end
end
