cmake_minimum_required(VERSION 3.24)
project(url-filter LANGUAGES CXX)

option(URL_FILTER_SANITIZE "Build with the address and undefined-behaviour sanitizers" OFF)

include(FetchContent)
FetchContent_Declare(json
    URL https://github.com/nlohmann/json/releases/download/v3.12.0/json.tar.xz
    URL_HASH SHA256=42f6e95cad6ec532fd372391373363b62a14af6d771056dbfc86160e6dfff7aa)
FetchContent_MakeAvailable(json)

add_executable(url-filter
    src/main.cpp
    src/matching.cpp
    src/message.cpp
    src/policy_parser.cpp
    src/transport.cpp)
target_compile_features(url-filter PRIVATE cxx_std_17)
set_target_properties(url-filter PROPERTIES CXX_EXTENSIONS OFF)
target_compile_options(url-filter PRIVATE -Wall -Wextra -Wpedantic -Wshadow -Wconversion)
target_link_libraries(url-filter PRIVATE nlohmann_json::nlohmann_json)

if(URL_FILTER_SANITIZE)
    set(sanitizers -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer)
    target_compile_options(url-filter PRIVATE ${sanitizers})
    target_link_options(url-filter PRIVATE ${sanitizers})
else()
    # One self-contained file: no compiler libraries needed on the user's computer.
    target_link_options(url-filter PRIVATE -static)
endif()
