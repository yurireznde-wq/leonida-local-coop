cmake_minimum_required(VERSION 3.10)
project(leonida_p2_probe C CXX)

add_executable(leonida_p2_probe.elf main.cpp)
set_target_properties(leonida_p2_probe.elf PROPERTIES OUTPUT_NAME leonida_p2_probe.elf)
