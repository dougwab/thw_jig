idf_component_register(
    SRCS "adc_reader.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_adc data_model filter
)
