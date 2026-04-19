#include <stdio.h>
#include "esp_log.h"

#include "data_model.h"
#include "adc_reader.h"
#include "uart_thw.h"
#include "output.h"

static const char *TAG = "app_main";

void app_main(void)
{
    ESP_LOGI(TAG, "THW Jig firmware starting...");

    data_model_init();
    adc_reader_init();
    uart_thw_init();
    output_init();

    /* Suppress ALL logs after init so JSON output stays clean on UART0 */
    esp_log_level_set("*", ESP_LOG_NONE);

    ESP_LOGW(TAG, "All tasks running. JSON output active on UART0.");
}
