// A regex that matches whole texts, ignoring case. The only file that uses PCRE2 is regex.cpp.
#pragma once

#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>

struct RegexError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

// Keeps the cost of one regex low. Real ones are far shorter.
constexpr std::size_t kMaxRegex = 1000;

class Regex {
public:
    // Throws RegexError if the text is not a valid regex or is longer than kMaxRegex.
    explicit Regex(std::string_view text);

    // Throws RegexError if matching takes too many steps.
    bool matches(std::string_view text) const;

private:
    struct Free {
        void operator()(void* code) const;
    };
    std::unique_ptr<void, Free> code_;
};
