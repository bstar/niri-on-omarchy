-- Shared by dispatch.lua and host.lua: Hyprland's dispatcher tree as plain
-- records, and a JSON encoder for what they collect.

local M = {}

-- hl.dsp.window.move({...}) evaluates to { __dsp = "window.move", args = {...} }.
function M.dsp(path)
  return setmetatable({}, {
    __index = function(_, key)
      return M.dsp(path == "" and key or path .. "." .. key)
    end,
    __call = function(_, args)
      return { __dsp = path, args = args }
    end,
  })
end

-- on_function, when given, turns a function into something encodable.
function M.encode(value, on_function, depth)
  depth = depth or 0
  local kind = type(value)
  if kind == "nil" then
    return "null"
  elseif kind == "boolean" then
    return tostring(value)
  elseif kind == "number" then
    if value ~= value or value == math.huge or value == -math.huge then
      return "null"
    end
    return math.type(value) == "integer" and tostring(value) or string.format("%.14g", value)
  elseif kind == "string" then
    return '"' .. value:gsub('[%c"\\]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
  elseif kind == "function" and on_function then
    return M.encode(on_function(value), nil, depth + 1)
  elseif kind == "table" then
    if depth > 12 then
      return "null"
    end
    if rawlen(value) > 0 then
      local items = {}
      for _, item in ipairs(value) do
        items[#items + 1] = M.encode(item, on_function, depth + 1)
      end
      return "[" .. table.concat(items, ",") .. "]"
    end
    local keys, items = {}, {}
    for key in next, value do
      if type(key) == "string" or type(key) == "number" then
        keys[#keys + 1] = key
      end
    end
    table.sort(keys, function(a, b) return tostring(a) < tostring(b) end)
    for _, key in ipairs(keys) do
      items[#items + 1] = M.encode(tostring(key)) .. ":" .. M.encode(rawget(value, key), on_function, depth + 1)
    end
    return "{" .. table.concat(items, ",") .. "}"
  end
  error("can't encode a " .. kind)
end

-- A JSON reader for what the daemon sends: one value per line.
function M.decode(text)
  local pos = 1
  local value

  local function fail(what)
    error("bad JSON at " .. pos .. ": " .. what, 0)
  end

  local function space()
    pos = text:find("%S", pos) or #text + 1
  end

  local escapes = { b = "\b", f = "\f", n = "\n", r = "\r", t = "\t" }

  local function str()
    local out = {}
    pos = pos + 1
    while true do
      local stop = text:find('["\\]', pos)
      if not stop then fail("unterminated string") end
      out[#out + 1] = text:sub(pos, stop - 1)
      if text:sub(stop, stop) == '"' then
        pos = stop + 1
        return table.concat(out)
      end
      local c = text:sub(stop + 1, stop + 1)
      if c == "u" then
        local code = tonumber(text:sub(stop + 2, stop + 5), 16)
        if not code then fail("bad \\u escape") end
        pos = stop + 6
        if code >= 0xD800 and code < 0xDC00 and text:sub(pos, pos + 1) == "\\u" then
          local low = tonumber(text:sub(pos + 2, pos + 5), 16)
          if low and low >= 0xDC00 and low < 0xE000 then
            code = 0x10000 + (code - 0xD800) * 0x400 + (low - 0xDC00)
            pos = pos + 6
          end
        end
        out[#out + 1] = utf8.char(code)
      else
        out[#out + 1] = escapes[c] or c
        pos = stop + 2
      end
    end
  end

  function value()
    space()
    local c = text:sub(pos, pos)
    if c == "{" then
      local out = {}
      pos = pos + 1
      space()
      if text:sub(pos, pos) == "}" then pos = pos + 1 return out end
      while true do
        space()
        if text:sub(pos, pos) ~= '"' then fail("expected a key") end
        local key = str()
        space()
        if text:sub(pos, pos) ~= ":" then fail("expected ':'") end
        pos = pos + 1
        out[key] = value()
        space()
        local sep = text:sub(pos, pos)
        pos = pos + 1
        if sep == "}" then return out end
        if sep ~= "," then fail("expected ',' or '}'") end
      end
    elseif c == "[" then
      local out, n = {}, 0
      pos = pos + 1
      space()
      if text:sub(pos, pos) == "]" then pos = pos + 1 return out end
      while true do
        n = n + 1
        out[n] = value()
        space()
        local sep = text:sub(pos, pos)
        pos = pos + 1
        if sep == "]" then return out end
        if sep ~= "," then fail("expected ',' or ']'") end
      end
    elseif c == '"' then
      return str()
    elseif text:sub(pos, pos + 3) == "true" then
      pos = pos + 4
      return true
    elseif text:sub(pos, pos + 4) == "false" then
      pos = pos + 5
      return false
    elseif text:sub(pos, pos + 3) == "null" then
      pos = pos + 4
      return nil
    end
    local number = text:match("^-?%d+%.?%d*[eE]?[+-]?%d*", pos)
    if not number or not tonumber(number) then fail("unexpected '" .. c .. "'") end
    pos = pos + #number
    return math.tointeger(tonumber(number)) or tonumber(number)
  end

  local result = value()
  space()
  if pos <= #text then fail("trailing text") end
  return result
end

return M
