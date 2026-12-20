#include "policy_parser.hpp"

#include <nlohmann/json.hpp>

#include "error.hpp"

namespace {

using nlohmann::json;

[[noreturn]] void fail(const char* detail, const std::string& message) {
    throw RequestError("INVALID_POLICY", detail, message);
}

Entry parseEntry(const json& value, const std::string& where) {
    if (!value.is_object()) fail("BAD_FIELD", where + ": must be an object");
    for (const auto& item : value.items()) {
        if (item.key() != "domain" && item.key() != "subdomains") {
            fail("UNKNOWN_FIELD", where + ": unknown field " + quoted(item.key()));
        }
    }

    const auto domain = value.find("domain");
    if (domain == value.end() || !domain->is_string()) {
        fail("BAD_FIELD", where + ": 'domain' must be present and be a string");
    }
    const auto subdomains = value.find("subdomains");
    if (subdomains != value.end() && !subdomains->is_string()) {
        fail("BAD_FIELD", where + ": 'subdomains' must be a string");
    }

    const auto& domainText = domain->get_ref<const std::string&>();
    auto normalized = normalizeDomain(domainText);
    if (!normalized) fail("BAD_DOMAIN", where + ": " + quoted(domainText) + " is not a plain domain name");

    Entry entry{std::move(*normalized), std::nullopt};
    if (subdomains != value.end()) {
        const auto& regexText = subdomains->get_ref<const std::string&>();
        if (regexText.size() > kMaxRegex) {
            fail("BAD_REGEX", where + ": the regex is longer than " + std::to_string(kMaxRegex) + " characters");
        }
        try {
            entry.subdomains = compileSubdomains(regexText);
        } catch (const std::regex_error&) {
            std::string message = where + ": " + quoted(regexText) + " is not a valid regex";
            if (regexText == "*") message += "; use '.*' for any subdomain";
            fail("BAD_REGEX", message);
        }
    }
    return entry;
}

}  // namespace

Policy parsePolicy(const json& value) {
    // The version comes first, so that a newer policy is reported as such.
    const auto version = value.find("version");
    if (version == value.end() || !version->is_number_integer() || *version != 1) {
        fail("UNSUPPORTED_VERSION", "'version' must be 1");
    }
    for (const auto& item : value.items()) {
        if (item.key() != "version" && item.key() != "allow" && item.key() != "deny") {
            fail("UNKNOWN_FIELD", "unknown field " + quoted(item.key()));
        }
    }
    const bool allow = value.contains("allow");
    if (allow == value.contains("deny")) fail("LIST_COUNT", "exactly one of 'allow' and 'deny' is required");

    const std::string name = allow ? "allow" : "deny";
    const json& list = value.at(name);
    if (!list.is_array()) fail("BAD_FIELD", "'" + name + "' must be an array");

    Policy policy{allow ? ListKind::Allow : ListKind::Deny, {}};
    policy.entries.reserve(list.size());
    for (std::size_t i = 0; i < list.size(); ++i) {
        policy.entries.push_back(parseEntry(list[i], name + "[" + std::to_string(i) + "]"));
    }
    return policy;
}
