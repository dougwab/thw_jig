#include "uart_thw.h"
#include "parser.h"
#include "data_model.h"
#include "filter.h"

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <string.h>

#define THW_UART_NUM   UART_NUM_1
#define THW_RX_PIN     16
#define THW_BUF_SIZE   4096
#define THW_LINE_MAX   512
#define THW_TIMEOUT_MS 1500
#define THW_STATIC_SAMPLE_LIMIT 20

static const char *TAG = "uart_thw";

static moving_avg_filter_t s_temp_filter;
static moving_avg_filter_t s_humi_filter;

static uint64_t now_ms(void)
{
    return esp_timer_get_time() / 1000;
}

static void invalidate_thw_reading(void)
{
    moving_avg_init(&s_temp_filter, 5);
    moving_avg_init(&s_humi_filter, 5);
    data_model_set_thw_invalid();
}

static void uart_thw_task(void *arg)
{
    uint8_t rx_buf[256];
    char    line_buf[THW_LINE_MAX];
    int     line_pos = 0;
    uint64_t last_valid_sample_ms = 0;
    float    last_temp = 0.0f;
    float    last_humi = 0.0f;
    int      same_sample_count = 0;
    bool     have_last_sample = false;
    bool     thw_marked_invalid = true;

    while (1) {
        uint64_t current_ms = now_ms();
        int len = uart_read_bytes(THW_UART_NUM, rx_buf, sizeof(rx_buf),
                                  pdMS_TO_TICKS(100));

        if (last_valid_sample_ms != 0 &&
            (current_ms - last_valid_sample_ms) > THW_TIMEOUT_MS) {
            if (!thw_marked_invalid) {
                ESP_LOGW(TAG, "THW timeout: no fresh frame for %d ms",
                         THW_TIMEOUT_MS);
                invalidate_thw_reading();
                thw_marked_invalid = true;
            }
            last_valid_sample_ms = 0;
            have_last_sample = false;
            same_sample_count = 0;
        }

        if (len <= 0) {
            continue;
        }

        for (int i = 0; i < len; i++) {
            uint8_t c = rx_buf[i];

            if (c == '\n' || c == '\r') {
                if (line_pos > 0) {
                    line_buf[line_pos] = '\0';

                    parsed_thw_t parsed = parser_parse_line(line_buf);
                    if (parsed.valid) {
                        if (have_last_sample &&
                            parsed.temperatura == last_temp &&
                            parsed.umidade == last_humi) {
                            same_sample_count++;
                        } else {
                            same_sample_count = 1;
                            last_temp = parsed.temperatura;
                            last_humi = parsed.umidade;
                            have_last_sample = true;
                        }

                        if (same_sample_count >= THW_STATIC_SAMPLE_LIMIT) {
                            if (!thw_marked_invalid) {
                                ESP_LOGW(TAG,
                                         "THW stuck: %d identical frames in sequence",
                                         same_sample_count);
                                invalidate_thw_reading();
                                thw_marked_invalid = true;
                            }
                            line_pos = 0;
                            continue;
                        }

                        float temp = moving_avg_update(&s_temp_filter,
                                                       parsed.temperatura);
                        float humi = moving_avg_update(&s_humi_filter,
                                                       parsed.umidade);
                        data_model_set_thw(temp, humi);
                        last_valid_sample_ms = current_ms;
                        thw_marked_invalid = false;
                    }

                    line_pos = 0;
                }
            } else {
                if (line_pos < THW_LINE_MAX - 1) {
                    line_buf[line_pos++] = (char)c;
                }
            }
        }
    }
}

void uart_thw_init(void)
{
    moving_avg_init(&s_temp_filter, 5);
    moving_avg_init(&s_humi_filter, 5);

    gpio_config_t rx_gpio_config = {
        .pin_bit_mask = 1ULL << THW_RX_PIN,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };

    ESP_ERROR_CHECK(gpio_config(&rx_gpio_config));

    uart_config_t uart_config = {
        .baud_rate  = 921600,
        .data_bits  = UART_DATA_8_BITS,
        .parity     = UART_PARITY_DISABLE,
        .stop_bits  = UART_STOP_BITS_1,
        .flow_ctrl  = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_APB,
    };

    ESP_ERROR_CHECK(uart_param_config(THW_UART_NUM, &uart_config));
    ESP_ERROR_CHECK(uart_set_pin(THW_UART_NUM,
                                 UART_PIN_NO_CHANGE, /* TX not used   */
                                 THW_RX_PIN,         /* RX = GPIO16   */
                                 UART_PIN_NO_CHANGE,
                                 UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(uart_driver_install(THW_UART_NUM, THW_BUF_SIZE,
                                        0, 0, NULL, 0));

    ESP_LOGI(TAG, "UART%d initialized (RX=GPIO%d, baud=%d)",
             THW_UART_NUM, THW_RX_PIN, 921600);

    xTaskCreatePinnedToCore(uart_thw_task, "uart_thw", 4096, NULL, 5,
                            NULL, 1);
}
