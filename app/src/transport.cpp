#include "transport.hpp"

#include <cstdint>
#include <cstdio>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

void prepareStreams() {
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);
    _setmode(_fileno(stdout), _O_BINARY);
#endif
}

ReadResult readFrame(std::string& body) {
    std::uint32_t length = 0;
    const std::size_t header = std::fread(&length, 1, sizeof length, stdin);
    if (header == 0) return ReadResult::End;
    if (header < sizeof length) return ReadResult::Truncated;
    if (length > kMaxFrame) return ReadResult::TooLong;

    body.resize(length);
    return std::fread(body.data(), 1, length, stdin) == length ? ReadResult::Frame : ReadResult::Truncated;
}

bool writeFrame(const std::string& body) {
    const auto length = static_cast<std::uint32_t>(body.size());
    return std::fwrite(&length, 1, sizeof length, stdout) == sizeof length &&
           std::fwrite(body.data(), 1, body.size(), stdout) == body.size() && std::fflush(stdout) == 0;
}
