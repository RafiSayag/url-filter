// Turns the JSON form of a policy into a Policy, rejecting anything unexpected.
#pragma once

#include <nlohmann/json_fwd.hpp>

#include "matching.hpp"

// Throws RequestError with code INVALID_POLICY. The JSON must be an object without
// repeated fields, which can only be detected while parsing the text.
Policy parsePolicy(const nlohmann::json& json);
