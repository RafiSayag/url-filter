// Chrome's native messaging: frames on stdin and stdout, each a 32-bit length in
// native byte order followed by that many bytes.
#pragma once

#include <cstddef>
#include <string>

constexpr std::size_t kMaxFrame = 1024 * 1024;

enum class ReadResult {
    Frame,      // a complete frame was read
    End,        // the input ended between frames
    Truncated,  // the input ended inside a frame
    TooLong,    // the frame is longer than kMaxFrame and was not read
};

// Call once, before anything else. Stops Windows from altering bytes.
void prepareStreams();

ReadResult readFrame(std::string& body);

// False if the other side no longer reads.
bool writeFrame(const std::string& body);
