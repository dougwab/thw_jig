#pragma once

#include <stdbool.h>

typedef struct {
    float temperatura;
    float umidade;
    bool  valid;
} parsed_thw_t;

/**
 * Parse a THW log line.
 * Expected pattern: "... Temp XX.XX C ... Humi YY.YY % ..."
 * Returns valid=true only if both values are within sane ranges.
 */
parsed_thw_t parser_parse_line(const char *line);
