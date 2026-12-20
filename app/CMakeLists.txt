cmake_minimum_required(VERSION 3.24)
project(url-filter LANGUAGES C CXX)  # C only for PCRE2

option(URL_FILTER_SANITIZE "Build with the address and undefined-behaviour sanitizers" OFF)

include(FetchContent)
FetchContent_Declare(json
    URL https://github.com/nlohmann/json/releases/download/v3.12.0/json.tar.xz
    URL_HASH SHA256=42f6e95cad6ec532fd372391373363b62a14af6d771056dbfc86160e6dfff7aa)
FetchContent_Declare(pcre2
    URL https://github.com/PCRE2Project/pcre2/releases/download/pcre2-10.50/pcre2-10.50.tar.gz
    URL_HASH SHA256=6b82c13aec938cc8187e31d067277160ebd2262524c3ecd2dbf392511d623e4d)
set(BUILD_SHARED_LIBS OFF)
set(PCRE2_BUILD_PCRE2GREP OFF CACHE INTERNAL "")
set(PCRE2_BUILD_TESTS OFF CACHE INTERNAL "")
set(PCRE2_SUPPORT_UNICODE OFF CACHE INTERNAL "")  # domain names are ASCII
FetchContent_MakeAvailable(json pcre2)
set_target_properties(pcre2-8-static PROPERTIES COMPILE_WARNING_AS_ERROR OFF)

add_executable(url-filter
    src/main.cpp
    src/matching.cpp
    src/message.cpp
    src/policy_parser.cpp
    src/regex.cpp
    src/transport.cpp)
target_compile_features(url-filter PRIVATE cxx_std_17)
set_target_properties(url-filter PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(url-filter PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Wconversion)
target_link_libraries(url-filter PRIVATE nlohmann_json::nlohmann_json pcre2-8-static)

if(URL_FILTER_SANITIZE)
    set(sanitizers -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
    target_compile_options(url-filter PRIVATE ${sanitizers})
    target_compile_options(pcre2-8-static PRIVATE ${sanitizers})
    target_link_options(url-filter PRIVATE ${sanitizers})
else()
    # One self-contained file: no compiler libraries needed on the user's computer.
    target_link_options(url-filter PRIVATE -static)
endif()
