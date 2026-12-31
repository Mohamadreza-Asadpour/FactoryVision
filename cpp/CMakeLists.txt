cmake_minimum_required(VERSION 3.15)
project(FactoryVisionCore VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

option(FV_BUILD_TESTS "Build the GoogleTest unit tests" ON)
option(FV_BUILD_BINDINGS "Build the pybind11 Python extension" ON)

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------
find_package(OpenCV REQUIRED COMPONENTS core imgproc)

if(FV_BUILD_BINDINGS)
    find_package(Python3 COMPONENTS Interpreter Development.Module REQUIRED)
    # pybind11 is usually installed with `pip install pybind11`. If it is not
    # visible to CMake, query the interpreter for the config directory.
    find_package(pybind11 CONFIG QUIET)
    if(NOT pybind11_FOUND)
        execute_process(
            COMMAND ${Python3_EXECUTABLE} -m pybind11 --cmakedir
            OUTPUT_VARIABLE PYBIND11_DIR_HINT
            OUTPUT_STRIP_TRAILING_WHITESPACE
            RESULT_VARIABLE PYBIND11_QUERY_RESULT
        )
        if(PYBIND11_QUERY_RESULT EQUAL 0)
            find_package(pybind11 CONFIG REQUIRED PATHS ${PYBIND11_DIR_HINT} NO_DEFAULT_PATH)
        else()
            message(FATAL_ERROR "pybind11 not found. Install it with: pip install pybind11")
        endif()
    endif()
endif()

# ---------------------------------------------------------------------------
# Core static library (shared by the Python extension and the tests)
# ---------------------------------------------------------------------------
add_library(fv_core STATIC
    src/image_processor.cpp
    src/geometry_engine.cpp
    src/frame_buffer.cpp
    src/defect_preprocessor.cpp
    src/camera_processor.cpp
)
target_include_directories(fv_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(fv_core PUBLIC ${OpenCV_LIBS})

# ---------------------------------------------------------------------------
# Python extension: factoryvision_core
# ---------------------------------------------------------------------------
if(FV_BUILD_BINDINGS)
    pybind11_add_module(factoryvision_core bindings/pybind_module.cpp)
    target_include_directories(factoryvision_core PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(factoryvision_core PRIVATE fv_core)
    set_target_properties(factoryvision_core PROPERTIES
        LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})
endif()

# ---------------------------------------------------------------------------
# Tests (GoogleTest via FetchContent)
# ---------------------------------------------------------------------------
if(FV_BUILD_TESTS)
    option(FV_GTEST_LOCAL_DIR "Use a pre-cloned googletest source directory" "")
    if(FV_GTEST_LOCAL_DIR)
        add_subdirectory(${FV_GTEST_LOCAL_DIR} ${CMAKE_BINARY_DIR}/googletest-build EXCLUDE_FROM_ALL)
    else()
        include(FetchContent)
        FetchContent_Declare(
            googletest
            URL https://github.com/google/googletest/archive/refs/tags/v1.14.0.tar.gz
            DOWNLOAD_EXTRACT_TIMESTAMP TRUE
        )
        set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
        FetchContent_MakeAvailable(googletest)
    endif()

    enable_testing()
    add_executable(fv_tests
        tests/test_main.cpp
        tests/test_image_processor.cpp
        tests/test_geometry_engine.cpp
        tests/test_frame_buffer.cpp
        tests/test_defect_preprocessor.cpp
        tests/test_camera_processor.cpp
        tests/test_thread_pool.cpp
    )
    target_include_directories(fv_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(fv_tests PRIVATE fv_core gtest)

    include(GoogleTest)
    gtest_discover_tests(fv_tests)
endif()

# ---------------------------------------------------------------------------
# Install rules
# ---------------------------------------------------------------------------
include(GNUInstallDirs)
install(TARGETS fv_core ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR})
install(DIRECTORY include/fv DESTINATION ${CMAKE_INSTALL_INCLUDEDIR})

message(STATUS "FactoryVisionCore ${PROJECT_VERSION}")
message(STATUS "  OpenCV     : ${OpenCV_VERSION}")
message(STATUS "  Tests      : ${FV_BUILD_TESTS}")
message(STATUS "  Bindings   : ${FV_BUILD_BINDINGS}")
