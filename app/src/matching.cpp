#include "matching.hpp"

#include <algorithm>

#include "error.hpp"

namespace {

constexpr std::size_t kMaxName = 253;
constexpr std::size_t kMaxLabel = 63;

// Locale-independent, unlike std::isalnum and std::tolower.
char toLower(char c) {
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

bool isNameCharacter(char c) {
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' || c == '_';
}

bool matches(const Entry& entry, std::string_view name) {
    std::string_view subdomain;
    if (name != entry.domain) {
        // The character before the entry's domain must be a dot, so that
        // "badexample.com" does not match "example.com".
        if (name.size() <= entry.domain.size() + 1) return false;
        const std::size_t dot = name.size() - entry.domain.size() - 1;
        if (name[dot] != '.' || name.substr(dot + 1) != entry.domain) return false;
        subdomain = name.substr(0, dot);
    }
    if (!entry.subdomains) return true;
    try {
        return entry.subdomains->matches(subdomain);
    } catch (const RegexError& error) {
        // Not a policy error: the same regex can work for other domains
        throw RequestError("INTERNAL_ERROR", "REGEX_FAILED",
                           "the regex of " + quoted(entry.domain) + " cannot be used for this domain: " + error.what());
    }
}

}  // namespace

std::optional<std::string> normalizeDomain(std::string_view name) {
    if (!name.empty() && name.back() == '.') name.remove_suffix(1);
    if (name.empty() || name.size() > kMaxName) return std::nullopt;

    std::string result(name);
    std::transform(result.begin(), result.end(), result.begin(), toLower);

    std::size_t label = 0;
    for (const char c : result) {
        if (c == '.') {
            if (label == 0) return std::nullopt;
            label = 0;
        } else if (!isNameCharacter(c) || ++label > kMaxLabel) {
            return std::nullopt;
        }
    }
    if (label == 0) return std::nullopt;
    return result;
}

Verdict evaluate(const Policy& policy, std::string_view domain) {
    const bool listed = std::any_of(policy.entries.begin(), policy.entries.end(),
                                    [domain](const Entry& entry) { return matches(entry, domain); });
    return listed == (policy.kind == ListKind::Allow) ? Verdict::Allowed : Verdict::Blocked;
}
