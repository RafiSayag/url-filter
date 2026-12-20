// An error reported to the caller. The codes are defined in docs/design.md.
#pragma once

#include <stdexcept>
#include <string>

struct RequestError : std::runtime_error {
    RequestError(std::string errorCode, std::string errorDetail, const std::string& message)
        : std::runtime_error(message), code(std::move(errorCode)), detail(std::move(errorDetail)) {}

    std::string code;
    std::string detail;
};

// Quotes text from the request for use in a message, shortened to a sensible length.
inline std::string quoted(const std::string& text) {
    constexpr std::size_t kMax = 60;
    if (text.size() <= kMax) return "'" + text + "'";
    std::size_t end = kMax;
    while (end > 0 && (static_cast<unsigned char>(text[end]) & 0xC0) == 0x80) --end;  // keep UTF-8 whole
    return "'" + text.substr(0, end) + "...'";
}
