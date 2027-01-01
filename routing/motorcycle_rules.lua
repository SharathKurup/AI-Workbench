-- Motorcycle rules for OSRM, built on its own car profile (/opt/car.lua).
-- motorcycle.lua and motorcycle_scenic.lua both use this file.
--
-- OSRM keeps two numbers for each road:
--   speed: used for the travel time
--   rate:  used to choose the road. A higher rate makes a road more attractive.
-- The scenic profile changes only the rate, so its times stay honest.

local car = require('car')
local Rules = {}

-- Usual riding speed in km/h on a clear road. Signed limits and bad surfaces can lower it.
local SPEEDS = {
  motorway = 60, motorway_link = 40, -- only used where motorcycles are clearly allowed
  trunk = 60, trunk_link = 35,
  primary = 55, primary_link = 30,
  secondary = 48, secondary_link = 25,
  tertiary = 40, tertiary_link = 20,
  unclassified = 28, residential = 20, living_street = 10, service = 12
}

-- Scenic profile: how attractive each type of road is, compared with its speed.
local SCENIC_ROADS = {
  motorway = 0.5, trunk = 0.65, primary = 0.9, secondary = 1.15,
  tertiary = 1.1, unclassified = 0.85, residential = 0.7
}
-- And how attractive its surroundings are, as marked by mark_scenic.py (0 to 3).
local SCENIC_LEVELS = { [0] = 0.8, [1] = 1.0, [2] = 1.25, [3] = 1.5 }

local ROUGH = {
  unpaved = true, gravel = true, ground = true, dirt = true, earth = true, sand = true,
  mud = true, grass = true, rocky = true, stone = true, clay = true, pebblestone = true
}
local ALLOWED = { yes = true, designated = true, permissive = true }

function Rules.setup()
  local profile = car.setup()
  -- The first tag found decides, so a motorcycle ban wins over a general permission.
  profile.access_tags_hierarchy = Sequence { 'motorcycle', 'motor_vehicle', 'vehicle', 'access' }
  profile.restrictions = Sequence { 'motorcycle', 'motor_vehicle', 'vehicle' }
  profile.properties.left_hand_driving = true
  profile.speeds = Sequence { highway = SPEEDS }
  profile.vehicle_height, profile.vehicle_width = 1.6, 0.9
  profile.vehicle_length, profile.vehicle_weight = 2.2, 400
  -- Nothing to exclude: motorways are left out below, and motorcycles pay no toll on national highways.
  profile.excludable = Sequence {}
  profile.classes = Sequence { 'toll', 'motorway', 'ferry', 'restricted', 'tunnel', 'scenic' }
  return profile
end

local function rate(speed, factor)
  return speed * factor / 3.6
end

function Rules.process_way(scenic)
  return function(profile, way, result, relations)
    local highway = way:get_value_by_key('highway')
    if (highway == 'motorway' or highway == 'motorway_link')
        and not ALLOWED[way:get_value_by_key('motorcycle') or ''] then
      return
    end

    car.process_way(profile, way, result, relations)
    local top = highway and SPEEDS[highway]
    if not top then return end -- ferries keep the car rules

    local factor = 1
    local service = way:get_value_by_key('service')
    if service and profile.service_penalties[service] then
      factor = profile.service_penalties[service]
    elseif way:get_value_by_key('lanes') == '1' then
      factor = 0.9 -- narrow, but far less of a problem than for a car
    end

    local level = tonumber(way:get_value_by_key('aiw:scenic') or '') or 0
    if scenic then
      local road = highway:gsub('_link$', '')
      factor = factor * (SCENIC_ROADS[road] or 0.7) * (SCENIC_LEVELS[level] or 1)
      if ROUGH[way:get_value_by_key('surface') or ''] then factor = factor * 0.5 end
    end

    if result.forward_speed > 0 then
      result.forward_speed = math.min(result.forward_speed, top)
      result.forward_rate = rate(result.forward_speed, factor)
    end
    if result.backward_speed > 0 then
      result.backward_speed = math.min(result.backward_speed, top)
      result.backward_rate = rate(result.backward_speed, factor)
    end
    if level >= 2 then -- lets the app say how much of a route is scenic
      result.forward_classes['scenic'] = true
      result.backward_classes['scenic'] = true
    end
  end
end

function Rules.profile(scenic)
  return {
    setup = Rules.setup,
    process_way = Rules.process_way(scenic),
    process_node = car.process_node,
    process_turn = car.process_turn
  }
end

return Rules
