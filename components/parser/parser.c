#include "parser.h"
#include <string.h>
#include <stdio.h>

parsed_thw_t parser_parse_line(const char *line)
{
    parsed_thw_t result = { .valid = false };

    const char *temp_ptr = strstr(line, "Temp ");
    const char *humi_ptr = strstr(line, "Humi ");

    if (!temp_ptr || !humi_ptr) {
        return result;
    }

    float temp, humi;

    if (sscanf(temp_ptr, "Temp %f", &temp) != 1) {
        return result;
    }
    if (sscanf(humi_ptr, "Humi %f", &humi) != 1) {
        return result;
    }

    /* Reject clearly invalid readings */
    if (temp < -40.0f || temp > 125.0f) {
        return result;
    }
    if (humi < 0.0f || humi > 100.0f) {
        return result;
    }

    result.temperatura = temp;
    result.umidade     = humi;
    result.valid       = true;
    return result;
}
