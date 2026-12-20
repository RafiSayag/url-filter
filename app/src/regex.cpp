#include "regex.hpp"

#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>

#include <array>
#include <cstdint>
#include <new>

namespace {

// Some regexes take exponential time. This stops the worst ones that we know after less
// than 0.1 s. Ordinary regexes on names of up to 253 characters need far fewer steps.
constexpr std::uint32_t kMaxSteps = 20'000;

struct FreeMatch {
    void operator()(pcre2_match_data* data) const { pcre2_match_data_free(data); }
    void operator()(pcre2_match_context* context) const { pcre2_match_context_free(context); }
};

PCRE2_SPTR pointer(std::string_view text) {
    return reinterpret_cast<PCRE2_SPTR>(text.data());
}

std::string messageOf(int error) {
    std::array<PCRE2_UCHAR, 256> buffer{};
    pcre2_get_error_message(error, buffer.data(), buffer.size());
    return reinterpret_cast<const char*>(buffer.data());
}

}  // namespace

void Regex::Free::operator()(void* code) const {
    pcre2_code_free(static_cast<pcre2_code*>(code));
}

Regex::Regex(std::string_view text) {
    if (text.size() > kMaxRegex) throw RegexError("longer than " + std::to_string(kMaxRegex) + " characters");

    constexpr std::uint32_t options = PCRE2_CASELESS | PCRE2_ANCHORED | PCRE2_ENDANCHORED;
    int error = 0;
    PCRE2_SIZE position = 0;
    code_.reset(pcre2_compile(pointer(text), text.size(), options, &error, &position, nullptr));
    if (!code_) throw RegexError(messageOf(error));
}

bool Regex::matches(std::string_view text) const {
    const std::unique_ptr<pcre2_match_data, FreeMatch> data(pcre2_match_data_create(1, nullptr));
    const std::unique_ptr<pcre2_match_context, FreeMatch> context(pcre2_match_context_create(nullptr));
    if (!data || !context) throw std::bad_alloc();
    pcre2_set_match_limit(context.get(), kMaxSteps);

    const int result = pcre2_match(static_cast<const pcre2_code*>(code_.get()), pointer(text), text.size(), 0, 0,
                                   data.get(), context.get());
    if (result == PCRE2_ERROR_NOMATCH) return false;
    if (result < 0) throw RegexError(messageOf(result));
    return true;
}
