#include "data_model.h"

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "esp_timer.h"

#include <string.h>

static sample_t         s_sample;
static SemaphoreHandle_t s_mutex;

void data_model_init(void)
{
    s_mutex = xSemaphoreCreateMutex();
    configASSERT(s_mutex);
    memset(&s_sample, 0, sizeof(s_sample));
}

void data_model_set_adc(float tensao, float corrente)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_sample.tensao       = tensao;
    s_sample.corrente     = corrente;
    s_sample.timestamp_ms = esp_timer_get_time() / 1000;
    xSemaphoreGive(s_mutex);
}

void data_model_set_thw(float temperatura, float umidade)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_sample.temperatura  = temperatura;
    s_sample.umidade      = umidade;
    s_sample.thw_valido   = true;
    s_sample.timestamp_ms = esp_timer_get_time() / 1000;
    xSemaphoreGive(s_mutex);
}

void data_model_set_thw_invalid(void)
{
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    s_sample.thw_valido = false;
    xSemaphoreGive(s_mutex);
}

sample_t data_model_get_snapshot(void)
{
    sample_t snap;
    xSemaphoreTake(s_mutex, portMAX_DELAY);
    snap = s_sample;
    xSemaphoreGive(s_mutex);
    return snap;
}
