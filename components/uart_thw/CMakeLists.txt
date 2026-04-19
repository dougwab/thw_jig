idf_component_register(
    SRCS "uart_thw.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_driver_uart esp_driver_gpio parser data_model filter
)
