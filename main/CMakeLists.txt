idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES adc_reader uart_thw output data_model
)
