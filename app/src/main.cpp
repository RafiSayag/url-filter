#include <cstdio>
#include <string>

#include "message.hpp"
#include "transport.hpp"

// Chrome passes arguments of its own, which are ignored.
int main() {
    prepareStreams();

    std::string request;
    for (;;) {
        switch (readFrame(request)) {
            case ReadResult::Frame:
                if (!writeFrame(handleRequest(request))) return 1;
                break;
            case ReadResult::End:
                return 0;
            case ReadResult::Truncated:
                std::fputs("url-filter: the input ended inside a message\n", stderr);
                return 1;
            case ReadResult::TooLong:
                std::fputs("url-filter: message too long\n", stderr);
                writeFrame(tooLongResponse());
                return 1;
        }
    }
}
