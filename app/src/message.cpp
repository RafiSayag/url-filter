#include "message.hpp"

#include <nlohmann/json.hpp>
#include <optional>
#include <set>
#include <vector>

#include "error.hpp"
#include "matching.hpp"
#include "policy_parser.hpp"

namespace {

using nlohmann::json;

struct ParsedRequest {
    json value;
    std::optional<std::string> repeatedField;        // in the request itself
    std::optional<std::string> repeatedPolicyField;  // anywhere inside the policy
};

// The JSON library silently keeps the last of two repeated fields, so they are
// detected while it parses.
ParsedRequest parse(const std::string& text) {
    ParsedRequest result;
    std::vector<std::set<std::string>> openObjects;
    std::string topLevelField;

    const auto watch = [&](int, json::parse_event_t event, json& parsed) {
        if (event == json::parse_event_t::object_start) {
            openObjects.emplace_back();
        } else if (event == json::parse_event_t::object_end) {
            openObjects.pop_back();
        } else if (event == json::parse_event_t::key) {
            const auto& key = parsed.get_ref<const std::string&>();
            const bool topLevel = openObjects.size() == 1;
            if (topLevel) topLevelField = key;
            if (!openObjects.back().insert(key).second) {
                if (topLevel) result.repeatedField = key;
                else if (topLevelField == "policy") result.repeatedPolicyField = key;
            }
        }
        return true;
    };

    try {
        result.value = json::parse(text, watch);
    } catch (const json::parse_error&) {
        throw RequestError("INVALID_REQUEST", "BAD_JSON", "the message is not valid JSON");
    }
    return result;
}

[[noreturn]] void badField(const std::string& message) {
    throw RequestError("INVALID_REQUEST", "BAD_FIELD", message);
}

bool isValidId(const json& request) {
    const auto id = request.find("id");
    return id != request.end() && id->is_number_unsigned();
}

void checkRequestFields(const ParsedRequest& request) {
    const json& value = request.value;
    if (request.repeatedField) badField("repeated field " + quoted(*request.repeatedField));
    for (const auto& item : value.items()) {
        if (item.key() != "id" && item.key() != "policy" && item.key() != "domain") {
            badField("unknown field " + quoted(item.key()));
        }
    }
    if (!isValidId(value)) badField("'id' must be present and be a non-negative integer");
    if (!value.contains("policy") || !value["policy"].is_object()) badField("'policy' must be present and be an object");
    if (!value.contains("domain") || !value["domain"].is_string()) badField("'domain' must be present and be a string");
}

const char* check(const ParsedRequest& request) {
    checkRequestFields(request);
    if (request.repeatedPolicyField) {
        throw RequestError("INVALID_POLICY", "REPEATED_FIELD", "repeated field " + quoted(*request.repeatedPolicyField));
    }
    const Policy policy = parsePolicy(request.value["policy"]);

    const auto& name = request.value["domain"].get_ref<const std::string&>();
    const auto domain = normalizeDomain(name);
    if (!domain) throw RequestError("INVALID_DOMAIN", "BAD_NAME", quoted(name) + " is not a valid host name");

    return evaluate(policy, *domain) == Verdict::Allowed ? "ALLOWED" : "BLOCKED";
}

std::string errorResponse(const json& id, const std::string& code, const std::string& detail, const std::string& message) {
    const json response = {{"id", id}, {"error", {{"code", code}, {"detail", detail}, {"message", message}}}};
    return response.dump(-1, ' ', false, json::error_handler_t::replace);
}

}  // namespace

std::string handleRequest(const std::string& text) {
    json id = nullptr;
    try {
        const ParsedRequest request = parse(text);
        if (!request.value.is_object()) badField("the message must be an object");
        if (isValidId(request.value) && request.repeatedField != "id") id = request.value["id"];
        return json{{"id", id}, {"verdict", check(request)}}.dump();
    } catch (const RequestError& error) {
        return errorResponse(id, error.code, error.detail, error.what());
    } catch (const std::exception& error) {
        return errorResponse(id, "INTERNAL_ERROR", "UNEXPECTED", error.what());
    }
}

std::string tooLongResponse() {
    return errorResponse(nullptr, "INVALID_REQUEST", "BAD_JSON", "the message is too long");
}
