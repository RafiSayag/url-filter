// Decides whether a policy allows a domain. Knows nothing about JSON or transport.
#pragma once

#include <optional>
#include <regex>
#include <string>
#include <string_view>
#include <vector>

enum class Verdict { Allowed, Blocked };
enum class ListKind { Allow, Deny };

struct Entry {
    std::string domain;                    // normalized
    std::optional<std::regex> subdomains;  // absent: the domain and all its subdomains
};

struct Policy {
    ListKind kind;
    std::vector<Entry> entries;
};

// Lower case, without one trailing dot. Empty result if it is not a valid host name.
std::optional<std::string> normalizeDomain(std::string_view name);

// std::regex uses the stack in proportion to the length and nesting of a regex, and
// crashes when it runs out. Names are at most 253 characters, so this is plenty.
constexpr std::size_t kMaxRegex = 1000;

// Throws std::regex_error if the text is not a valid regex or is longer than kMaxRegex.
std::regex compileSubdomains(const std::string& text);

// The domain must be normalized.
Verdict evaluate(const Policy& policy, std::string_view domain);
