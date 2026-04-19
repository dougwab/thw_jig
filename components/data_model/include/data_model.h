#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float    tensao;
    float    corrente;
    float    temperatura;
    float    umidade;
    bool     thw_valido;
    uint64_t timestamp_ms;
} sample_t;

void     data_model_init(void);
void     data_model_set_adc(float tensao, float corrente);
void     data_model_set_thw(float temperatura, float umidade);
void     data_model_set_thw_invalid(void);
sample_t data_model_get_snapshot(void);
