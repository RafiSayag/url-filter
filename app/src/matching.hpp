// Decides whether a policy allows a domain. Knows nothing about JSON or transport.
#pragma once

#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "regex.hpp"

enum class Verdict { Allowed, Blocked };
enum class ListKind { Allow, Deny };

struct Entry {
    std::string domain;               // normalized
    std::optional<Regex> subdomains;  // absent: the domain and all its subdomains
};

struct Policy {
    ListKind kind;
    std::vector<Entry> entries;
};

// Lower case, without one trailing dot. Empty result if it is not a valid host name.
std::optional<std::string> normalizeDomain(std::string_view name);

// The domain must be normalized. Throws RequestError if a regex takes too many steps.
Verdict evaluate(const Policy& policy, std::string_view domain);
