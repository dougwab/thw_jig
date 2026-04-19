#include "output.h"
#include "data_model.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <stdio.h>
#include <string.h>
#include <inttypes.h>

#define OUTPUT_PERIOD_MS  500
#define OUTPUT_BUF_SIZE   256

static void output_task(void *arg)
{
    TickType_t last_wake = xTaskGetTickCount();
    char buf[OUTPUT_BUF_SIZE];

    while (1) {
        sample_t snap = data_model_get_snapshot();

        /* status: null when both tensao and corrente are zero,
         *         "ok" otherwise. Lets the external app detect
         *         whether the ADC channels are actually reading. */
        bool adc_null = (snap.tensao == 0.0f && snap.corrente == 0.0f);

        int n = snprintf(buf, sizeof(buf),
                         "{\"ts\":%" PRIu64 ","
                         "\"tensao\":%.2f,"
                         "\"corrente\":%.2f,"
                         "\"temp\":%.1f,"
                         "\"umi\":%.1f,"
                         "\"valid\":%s,"
                         "\"status\":%s}\n",
                         snap.timestamp_ms,
                         snap.tensao,
                         snap.corrente,
                         snap.temperatura,
                         snap.umidade,
                         snap.thw_valido ? "true" : "false",
                         adc_null ? "null" : "\"ok\"");

        /* Single atomic write — avoids partial/interleaved output */
        if (n > 0 && n < (int)sizeof(buf)) {
            fwrite(buf, 1, (size_t)n, stdout);
            fflush(stdout);
        }

        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(OUTPUT_PERIOD_MS));
    }
}

void output_init(void)
{
    xTaskCreatePinnedToCore(output_task, "output", 4096, NULL, 3,
                            NULL, 0);
}
