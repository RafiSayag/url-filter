// Turns one JSON request into one JSON response. Knows nothing about transport.
#pragma once

#include <string>

std::string handleRequest(const std::string& request);

// The response to a message that is too long to be read.
std::string tooLongResponse();
