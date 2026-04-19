#include "adc_reader.h"
#include "filter.h"
#include "data_model.h"

#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <math.h>

/* ================= CONFIG ================= */

// GPIO36 → tensão
// GPIO2  → corrente (ADC2)

#define ADC_V_UNIT          ADC_UNIT_1
#define ADC_V_CHANNEL       ADC_CHANNEL_0       // GPIO36

#define ADC_I_UNIT          ADC_UNIT_2
#define ADC_I_CHANNEL       ADC_CHANNEL_2       // GPIO2

#define ADC_ATTEN           ADC_ATTEN_DB_12
#define ADC_BITWIDTH        ADC_BITWIDTH_12

#define SAMPLE_PERIOD_MS    300

// --- MODO DEBUG (Arduino-like) ---
#define ADC_MAX_VALUE       4095.0f
#define VREF                3.3f
#define SHUNT_RESISTANCE    770.0f

// --- Controle ---
#define USE_FILTER          0   // 0 = desligado (debug), 1 = ligado
#define EMA_ALPHA           0.15f

#define VOLTAGE_NOISE_FLOOR 1.0f
#define CURRENT_NOISE_FLOOR 0.0f

static const char *TAG = "adc_reader";

/* ================= STATE ================= */

static adc_oneshot_unit_handle_t s_adc1_handle;
static adc_oneshot_unit_handle_t s_adc2_handle;

static ema_filter_t s_voltage_filter;
static ema_filter_t s_current_filter;

/* ================= TASK ================= */

static void adc_reader_task(void *arg)
{
    TickType_t last_wake = xTaskGetTickCount();

    while (1) {

        /* ---------- TENSÃO (Arduino-style opcional) ---------- */
        int raw_v = 0;
        float voltage = 0.0f;

        if (adc_oneshot_read(s_adc1_handle, ADC_V_CHANNEL, &raw_v) == ESP_OK) {

            // mesmo modelo do Arduino
            voltage = (raw_v * VREF) / ADC_MAX_VALUE;

#if USE_FILTER
            voltage = ema_filter_update(&s_voltage_filter, voltage);
#endif

            if (!isfinite(voltage) || voltage < VOLTAGE_NOISE_FLOOR)
                voltage = 0.0f;
        }

        /* ---------- CORRENTE (igual Arduino) ---------- */
        int raw_i = 0;
        float current = 0.0f;

        if (adc_oneshot_read(s_adc2_handle, ADC_I_CHANNEL, &raw_i) == ESP_OK) {

            float voltage_i = (raw_i * VREF) / ADC_MAX_VALUE;   // V
            current = (voltage_i * 1000.0f) / SHUNT_RESISTANCE; // mA

#if USE_FILTER
            current = ema_filter_update(&s_current_filter, current);
#endif

            if (!isfinite(current) || current < CURRENT_NOISE_FLOOR)
                current = 0.0f;

            // LOG PRINCIPAL DE DEBUG
            ESP_LOGI(TAG,
                "RAW_V=%d RAW_I=%d | V=%.3fV | I=%.3fmA",
                raw_v, raw_i, voltage, current);

        } else {
            ESP_LOGW(TAG, "ADC2 read failed");
        }

        data_model_set_adc(voltage, current);

        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(SAMPLE_PERIOD_MS));
    }
}

/* ================= INIT ================= */

void adc_reader_init(void)
{
#if USE_FILTER
    ema_filter_init(&s_voltage_filter, EMA_ALPHA);
    ema_filter_init(&s_current_filter, EMA_ALPHA);
#endif

    adc_oneshot_unit_init_cfg_t unit1_cfg = {
        .unit_id  = ADC_V_UNIT,
        .ulp_mode = ADC_ULP_MODE_DISABLE,
    };

    adc_oneshot_unit_init_cfg_t unit2_cfg = {
        .unit_id  = ADC_I_UNIT,
        .ulp_mode = ADC_ULP_MODE_DISABLE,
    };

    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit1_cfg, &s_adc1_handle));
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit2_cfg, &s_adc2_handle));

    adc_oneshot_chan_cfg_t chan_cfg = {
        .atten    = ADC_ATTEN,
        .bitwidth = ADC_BITWIDTH,
    };

    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc1_handle,
                                               ADC_V_CHANNEL, &chan_cfg));

    ESP_ERROR_CHECK(adc_oneshot_config_channel(s_adc2_handle,
                                               ADC_I_CHANNEL, &chan_cfg));

    ESP_LOGI(TAG,
        "ADC INIT (Arduino mode) | V:GPIO36 | I:GPIO2 | Shunt=%.0fΩ",
        SHUNT_RESISTANCE);

    xTaskCreatePinnedToCore(adc_reader_task,
                            "adc_reader",
                            3072,
                            NULL,
                            4,
                            NULL,
                            0);
}