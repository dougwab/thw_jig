#pragma once

#include <stdbool.h>

/*
 * Exponential Moving Average (EMA) filter
 * filtered = alpha * new_sample + (1 - alpha) * previous
 */
typedef struct {
    float alpha;
    float value;
    bool  initialized;
} ema_filter_t;

void  ema_filter_init(ema_filter_t *f, float alpha);
float ema_filter_update(ema_filter_t *f, float sample);

/*
 * Simple Moving Average filter
 */
#define MOVING_AVG_MAX_SIZE 10

typedef struct {
    float buffer[MOVING_AVG_MAX_SIZE];
    int   size;
    int   index;
    int   count;
    float sum;
} moving_avg_filter_t;

void  moving_avg_init(moving_avg_filter_t *f, int size);
float moving_avg_update(moving_avg_filter_t *f, float sample);
