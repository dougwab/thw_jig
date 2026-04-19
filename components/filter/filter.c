#include "filter.h"

/* ── EMA ─────────────────────────────────────────────────────────── */

void ema_filter_init(ema_filter_t *f, float alpha)
{
    f->alpha       = alpha;
    f->value       = 0.0f;
    f->initialized = false;
}

float ema_filter_update(ema_filter_t *f, float sample)
{
    if (!f->initialized) {
        f->value       = sample;
        f->initialized = true;
    } else {
        f->value = f->alpha * sample + (1.0f - f->alpha) * f->value;
    }
    return f->value;
}

/* ── Moving Average ──────────────────────────────────────────────── */

void moving_avg_init(moving_avg_filter_t *f, int size)
{
    f->size  = (size > MOVING_AVG_MAX_SIZE) ? MOVING_AVG_MAX_SIZE : size;
    f->index = 0;
    f->count = 0;
    f->sum   = 0.0f;
    for (int i = 0; i < MOVING_AVG_MAX_SIZE; i++) {
        f->buffer[i] = 0.0f;
    }
}

float moving_avg_update(moving_avg_filter_t *f, float sample)
{
    f->sum -= f->buffer[f->index];
    f->buffer[f->index] = sample;
    f->sum += sample;
    f->index = (f->index + 1) % f->size;
    if (f->count < f->size) {
        f->count++;
    }
    return f->sum / (float)f->count;
}
