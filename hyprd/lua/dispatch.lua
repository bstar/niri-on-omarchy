-- Evaluate one Hyprland Lua dispatch expression, such as
--   hl.dsp.focus({ workspace = "3" })
--   hl.dsp.focus({ window = hl.get_window("address:0x1f") })
-- and print what it asks for as JSON: {"dsp": "focus", "args": {...}}.
-- Nothing is carried out here; noa-hyprd turns the result into a niri action.
--
-- Omarchy's shell sends its dispatches in this form because its Hyprland is
-- configured in Lua. The expression only sees `hl`, so it can't reach the
-- system. Usage: lua dispatch.lua '<expression>'

package.path = arg[0]:match("^(.*)/[^/]*$") .. "/?.lua;" .. package.path
local common = require("common")

local hl = setmetatable({
  dsp = common.dsp(""),
  -- Window lookups stay selectors; the daemon knows niri's windows.
  get_window = function(selector) return { __window = tostring(selector) } end,
  get_active_window = function() return { __window = "activewindow" } end,
}, {
  __index = function(_, key)
    error("hl." .. tostring(key) .. " is not available in a dispatch", 2)
  end,
})

local chunk, problem = load("return " .. (arg[1] or ""), "=dispatch", "t", { hl = hl, tostring = tostring, tonumber = tonumber })
if not chunk then
  io.stderr:write(problem, "\n")
  os.exit(1)
end
local ok, result = pcall(chunk)
if not ok then
  io.stderr:write(tostring(result), "\n")
  os.exit(1)
end
if type(result) ~= "table" or not rawget(result, "__dsp") then
  io.stderr:write("not a dispatcher call\n")
  os.exit(1)
end
local ok_encode, text = pcall(common.encode, { dsp = result.__dsp, args = result.args })
if not ok_encode then
  io.stderr:write(tostring(text), "\n")
  os.exit(1)
end
print(text)
