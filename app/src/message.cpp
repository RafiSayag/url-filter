#include "message.hpp"

#include <nlohmann/json.hpp>

#include "error.hpp"
#include "matching.hpp"
#include "policy_parser.hpp"

namespace {

using nlohmann::json;

json parse(const std::string& text) {
    try {
        return json::parse(text);
    } catch (const json::parse_error&) {
        throw RequestError("INVALID_REQUEST", "BAD_JSON", "the message is not valid JSON");
    }
}

[[noreturn]] void badField(const std::string& message) {
    throw RequestError("INVALID_REQUEST", "BAD_FIELD", message);
}

bool isValidId(const json& request) {
    const auto id = request.find("id");
    return id != request.end() && id->is_number_unsigned();
}

void checkRequestFields(const json& request) {
    for (const auto& item : request.items()) {
        if (item.key() != "id" && item.key() != "policy" && item.key() != "domain") {
            badField("unknown field " + quoted(item.key()));
        }
    }
    if (!isValidId(request)) badField("'id' must be present and be a non-negative integer");
    if (!request.contains("policy") || !request["policy"].is_object()) badField("'policy' must be present and be an object");
    if (!request.contains("domain") || !request["domain"].is_string()) badField("'domain' must be present and be a string");
}

const char* check(const json& request) {
    checkRequestFields(request);
    const Policy policy = parsePolicy(request["policy"]);

    const auto& name = request["domain"].get_ref<const std::string&>();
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
        const json request = parse(text);
        if (!request.is_object()) badField("the message must be an object");
        if (isValidId(request)) id = request["id"];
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
