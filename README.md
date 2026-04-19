# THW Jig – Firmware ESP32

---

## Índice

- [Visão Geral](#visão-geral)
- [Arquitetura](#arquitetura)
- [Mapa de GPIO](#mapa-de-gpio)
- [Componentes](#componentes)
  - [data_model](#data_model)
  - [filter](#filter)
  - [parser](#parser)
  - [uart_thw](#uart_thw)
  - [adc_reader](#adc_reader)
  - [output](#output)
- [Tasks FreeRTOS](#tasks-freertos)
- [Fluxo de Dados](#fluxo-de-dados)
- [Formato de Saída (JSON)](#formato-de-saída-json)
- [Filtros Aplicados](#filtros-aplicados)
- [Build & Flash](#build--flash)
- [Referência de Configuração](#referência-de-configuração)
- [Stack Tecnológica](#stack-tecnológica)

---

## Visão Geral

O sistema realiza três funções em paralelo:

1. **Leitura ADC** – mede tensão (GPIO36) e corrente via shunt (GPIO2)
2. **Recepção UART** – recebe dados do dispositivo THW (temperatura + umidade)
3. **Saída JSON** – consolida tudo e envia via UART0 (USB) para o PC

Todas as operações são **não-bloqueantes**, com tasks FreeRTOS rodando em paralelo e sincronização via mutex.

---

## Arquitetura

```
┌──────────────────────────────────────────────────────┐
│                    ESP32 (Firmware)                   │
│                                                      │
│  ┌─────────────┐  ┌─────────────┐  ┌──────────────┐ │
│  │  adc_reader  │  │  uart_thw   │  │   output     │ │
│  │  (Task P4)  │  │  (Task P5)  │  │  (Task P3)   │ │
│  │  Core 0     │  │  Core 1     │  │  Core 0      │ │
│  └──────┬──────┘  └──────┬──────┘  └──────┬───────┘ │
│         │                │                │          │
│         │  ┌─────────┐   │                │          │
│         │  │ filter   │   │                │          │
│         │  │ (EMA /   │   │                │          │
│         │  │  MovAvg) │   │                │          │
│         │  └────┬────┘   │                │          │
│         │       │        │                │          │
│         ▼       ▼        ▼                │          │
│       ┌──────────────────────┐            │          │
│       │    data_model        │◄───────────┘          │
│       │  (sample_t + mutex)  │                       │
│       └──────────────────────┘                       │
│                                                      │
│  ┌─────────────┐                                     │
│  │   parser    │ ← chamado por uart_thw              │
│  │ (strstr +   │                                     │
│  │  sscanf)    │                                     │
│  └─────────────┘                                     │
└──────────────────────────────────────────────────────┘
```

### Estrutura de Diretórios

```
thw_jig/
├── CMakeLists.txt              # Projeto raiz
├── sdkconfig.defaults          # Baudrate console + FreeRTOS Hz
├── README.md
├── main/
│   ├── CMakeLists.txt
│   └── main.c                  # app_main() – inicializa tudo
└── components/
    ├── adc_reader/
    │   ├── CMakeLists.txt
    │   ├── include/adc_reader.h
    │   └── adc_reader.c        # Task ADC + EMA
    ├── data_model/
    │   ├── CMakeLists.txt
    │   ├── include/data_model.h
    │   └── data_model.c        # Struct global + mutex
    ├── filter/
    │   ├── CMakeLists.txt
    │   ├── include/filter.h
    │   └── filter.c            # EMA + Moving Average
    ├── output/
    │   ├── CMakeLists.txt
    │   ├── include/output.h
    │   └── output.c            # JSON via printf (UART0)
    ├── parser/
    │   ├── CMakeLists.txt
    │   ├── include/parser.h
    │   └── parser.c            # Extrai Temp/Humi do log THW
    └── uart_thw/
        ├── CMakeLists.txt
        ├── include/uart_thw.h
        └── uart_thw.c          # UART1 RX + line buffer + parser
```

---

## Mapa de GPIO

### Diagrama de Conexão ESP32 ↔ THW

```
                    ┌─────────────────────┐
                    │       ESP32         │
                    │                     │
  THW TX ──────────►│ GPIO16  (UART1 RX) │  ← Dados THW (921600 baud)
                    │                     │
  Tensão ──────────►│ GPIO36  (ADC1_CH0) │  ← Medição de tensão (0–3.3V)
                    │                     │
  Corrente ────────►│ GPIO2   (ADC2_CH2) │  ← Medição de corrente via shunt
                    │                     │
  USB/PC ◄─────────│ UART0   (TX0/RX0)  │  → Saída JSON (921600 baud)
                    │                     │
                    └─────────────────────┘
```

| GPIO | Função | Direção | Periférico | Descrição |
|------|--------|---------|------------|-----------|
| **GPIO16** | UART1 RX | Entrada | `UART_NUM_1` | Recebe dados seriais do THW a 921600 baud |
| **GPIO36** | ADC1 CH0 | Entrada | `ADC_UNIT_1` | Medição de tensão (atenuação 12dB, 12 bits) |
| **GPIO2** | ADC2 CH2 | Entrada | `ADC_UNIT_2` | Medição de corrente via shunt de 770Ω |
| **TX0** | UART0 TX | Saída | Console | Saída JSON para PC via USB (921600 baud) |
| **RX0** | UART0 RX | Entrada | Console | Comandos do PC (reservado) |

### Notas sobre GPIO

- **GPIO36**: pino somente entrada (input-only), ideal para ADC
- **GPIO2**: pertence ao ADC2, que **não pode ser usado junto com WiFi**. Como o jig não usa WiFi, é seguro
- **GPIO16**: pode conflitar com PSRAM em módulos WROVER. Funciona sem problemas em WROOM

---

## Componentes

### data_model

**Arquivo:** `components/data_model/`  
**Dependências:** `esp_timer`

Modelo de dados central — armazena o estado consolidado do sistema.

```c
typedef struct {
    float    tensao;        // Tensão medida (V)
    float    corrente;      // Corrente medida (mA)
    float    temperatura;   // Temperatura do THW (°C)
    float    umidade;       // Umidade do THW (%)
    bool     thw_valido;    // true se THW está enviando dados válidos
    uint64_t timestamp_ms;  // Timestamp em ms (esp_timer)
} sample_t;
```

**Funções expostas:**

| Função | Descrição |
|--------|-----------|
| `data_model_init()` | Cria mutex, zera struct |
| `data_model_set_adc(tensao, corrente)` | Atualiza valores ADC (thread-safe) |
| `data_model_set_thw(temp, humi)` | Atualiza temp/humi + marca `thw_valido=true` |
| `data_model_set_thw_invalid()` | Marca `thw_valido=false` |
| `data_model_get_snapshot()` | Retorna cópia atômica de `sample_t` |

**Sincronização:** `xSemaphoreCreateMutex` + `xSemaphoreTake`/`xSemaphoreGive`

### filter

**Arquivo:** `components/filter/`  
**Dependências:** nenhuma

Dois tipos de filtro implementados:

#### EMA (Exponential Moving Average)
```c
filtered = alpha * new_sample + (1 - alpha) * previous;
```
- Usado no ADC (tensão e corrente)
- `alpha = 0.15` — resposta moderada, boa rejeição de ruído

#### Moving Average (Média Móvel Simples)
```c
output = sum(últimas N amostras) / N;
```
- Usado nos dados THW (temperatura e umidade)
- `N = 5` — suaviza flutuações entre leituras consecutivas

**Funções expostas:**

| Função | Descrição |
|--------|-----------|
| `ema_filter_init(f, alpha)` | Inicializa filtro EMA |
| `ema_filter_update(f, sample)` | Processa nova amostra, retorna valor filtrado |
| `moving_avg_init(f, size)` | Inicializa média móvel com janela `size` (máx 10) |
| `moving_avg_update(f, sample)` | Processa nova amostra, retorna média |

### parser

**Arquivo:** `components/parser/`  
**Dependências:** nenhuma

Extrai temperatura e umidade dos logs do THW.

**Entrada esperada (exemplo real):**
```
01/01/1970 00:00:00 |    debug |       Process | Temp 23.90 C Humi 64.13 % Ext_io 0 OneWireRead 1
```

**Estratégia de parsing:**
1. `strstr(line, "Temp ")` → localiza início do campo temperatura
2. `sscanf(temp_ptr, "Temp %f", &temp)` → extrai float
3. `strstr(line, "Humi ")` → localiza início do campo umidade
4. `sscanf(humi_ptr, "Humi %f", &humi)` → extrai float

**Validação de faixa:**
- Temperatura: -40°C a +125°C (fora → descarta)
- Umidade: 0% a 100% (fora → descarta)

**Função exposta:**

| Função | Retorno | Descrição |
|--------|---------|-----------|
| `parser_parse_line(line)` | `parsed_thw_t` | Extrai temp/humi; `valid=false` se parsing falha ou valor fora da faixa |

### uart_thw

**Arquivo:** `components/uart_thw/`  
**Dependências:** `esp_driver_uart`, `parser`, `data_model`, `filter`

Recebe dados seriais do dispositivo THW via UART1.

**Configuração:**
- UART: `UART_NUM_1`
- Baudrate: `921600`
- RX pin: `GPIO16`
- TX pin: não utilizado
- Buffer RX: `4096 bytes`

**Funcionamento interno:**
1. `uart_read_bytes()` lê chunks de até 256 bytes (timeout 100ms)
2. Bytes são acumulados em `line_buf[512]` até encontrar `\n` ou `\r`
3. Linha completa é passada para `parser_parse_line()`
4. Se parse válido → aplica filtro média móvel → atualiza `data_model`

### adc_reader

**Arquivo:** `components/adc_reader/`  
**Dependências:** `esp_adc`, `data_model`, `filter`

Leitura dos canais ADC para tensão e corrente.

**API utilizada:** `adc_oneshot` (ESP-IDF 6.0 — nova API)

**Configuração ADC:**
- Resolução: 12 bits (0–4095)
- Atenuação: 12 dB (faixa ~0–3.3V)
- ADC1 Canal 0 → GPIO36 (tensão)
- ADC2 Canal 2 → GPIO2 (corrente)

**Conversão:**
```c
// Tensão
V = raw * (3.3 / 4095.0)

// Corrente (via shunt de 770Ω)
V_pin = raw * (3.3 / 4095.0)
I_mA  = (V_pin * 1000) / 770
```

**Filtro:** EMA com α = 0.15 aplicado em ambos os canais.

**Periodicidade:** 300ms (`vTaskDelayUntil`)

### output

**Arquivo:** `components/output/`  
**Dependências:** `data_model`, `esp_timer`

Formata e envia a saída JSON consolidada via UART0 (console USB).

**Periodicidade:** 500ms

**Funcionamento:**
1. `data_model_get_snapshot()` — lê cópia thread-safe
2. `printf()` com formato JSON — vai direto para UART0
3. `fflush(stdout)` — garante envio imediato

---

## Tasks FreeRTOS

| Task | Prioridade | Core | Stack | Período | Função |
|------|-----------|------|-------|---------|--------|
| `adc_reader` | 4 | 0 | 2048 B | 300 ms | Leitura ADC + EMA → data_model |
| `uart_thw` | 5 | 1 | 4096 B | Contínua (blocking read 100ms) | Rx UART1 → parse → MovAvg → data_model |
| `output` | 3 | 0 | 4096 B | 500 ms | Snapshot data_model → JSON via UART0 |

**Notas:**
- `uart_thw` tem prioridade mais alta (5) porque perda de bytes UART a 921600 baud é inaceitável
- `uart_thw` roda no Core 1 para não competir com ADC e Output no Core 0
- Todas usam `vTaskDelayUntil` (timing determinístico), exceto `uart_thw` que usa timeout de `uart_read_bytes`

---

## Fluxo de Dados

```
THW Device                    ESP32                           PC
    │                           │                              │
    │  UART 921600 baud         │                              │
    │  "Temp 23.90 C Humi..."  │                              │
    ├──────────────────────────►│                              │
    │                    ┌──────┴──────┐                       │
    │                    │  uart_thw   │                       │
    │                    │  task       │                       │
    │                    └──────┬──────┘                       │
    │                           │ parser_parse_line()          │
    │                           │ moving_avg_update()          │
    │                           ▼                              │
    │                    ┌─────────────┐                       │
    │                    │ data_model  │◄── adc_reader task    │
    │                    │ (mutex)     │    (EMA filtered)     │
    │                    └──────┬──────┘                       │
    │                           │                              │
    │                    ┌──────┴──────┐                       │
    │                    │  output     │                       │
    │                    │  task       │                       │
    │                    └──────┬──────┘                       │
    │                           │  JSON via UART0              │
    │                           ├─────────────────────────────►│
    │                           │                              │
```

---

## Formato de Saída (JSON)

Cada 500ms, uma linha JSON é enviada via UART0:

```json
{"ts":12345678,"tensao":3.30,"corrente":1.25,"temp":23.8,"umi":64.2,"valid":true}
```

| Campo | Tipo | Unidade | Descrição |
|-------|------|---------|-----------|
| `ts` | uint64 | ms | Timestamp desde boot (`esp_timer_get_time() / 1000`) |
| `tensao` | float | V | Tensão no GPIO36, filtrada (2 decimais) |
| `corrente` | float | mA | Corrente via shunt 770Ω no GPIO2, filtrada (2 decimais) |
| `temp` | float | °C | Temperatura do THW, média móvel N=5 (1 decimal) |
| `umi` | float | % | Umidade do THW, média móvel N=5 (1 decimal) |
| `valid` | bool | — | `true` se THW está enviando dados válidos |

---

## Filtros Aplicados

### ADC → EMA (α = 0.15)

```
y[n] = 0.15 × x[n] + 0.85 × y[n-1]
```

- Constante de tempo efetiva: ~6 amostras (≈1.8s a 300ms/amostra)
- Remove ruído de alta frequência do ADC
- Resposta suave sem atraso excessivo

### THW → Média Móvel (N = 5)

```
y[n] = (x[n] + x[n-1] + x[n-2] + x[n-3] + x[n-4]) / 5
```

- Suaviza flutuações entre leituras consecutivas do sensor
- Rejeição prévia de valores fora da faixa (-40/+125°C e 0/100%)

---

## Build & Flash

### Pré-requisitos

- ESP-IDF v6.0 instalado
- ESP32 (WROOM recomendado)

### Compilar

```bash
cd /home/dabs/esp/thw_jig
source /home/dabs/esp/esp-idf/export.sh
idf.py set-target esp32
idf.py build
```

### Gravar e Monitorar

```bash
idf.py -p /dev/ttyUSB0 flash monitor
```

### Tamanho do Firmware

| Região | Usado | Livre |
|--------|-------|-------|
| Flash Code (.text) | 75.8 KB | — |
| IRAM | 47.3 KB (36%) | 81.9 KB |
| Flash Data (.rodata) | 42.2 KB | — |
| DRAM (.data + .bss) | 13.5 KB (7.5%) | 163.3 KB |
| **Imagem total** | **172 KB** | — |

---

## Referência de Configuração

### sdkconfig.defaults

```ini
CONFIG_ESP_CONSOLE_UART_BAUDRATE=921600
CONFIG_FREERTOS_HZ=1000
```

### Constantes Relevantes (definidas nos .c)

| Constante | Valor | Local | Descrição |
|-----------|-------|-------|-----------|
| `THW_RX_PIN` | 16 | uart_thw.c | GPIO para UART1 RX |
| `THW_BUF_SIZE` | 4096 | uart_thw.c | Buffer RX da UART do THW |
| `SAMPLE_PERIOD_MS` | 300 | adc_reader.c | Período de amostragem ADC |
| `EMA_ALPHA` | 0.15 | adc_reader.c | Coeficiente EMA para ADC |
| `SHUNT_RESISTANCE` | 770.0 | adc_reader.c | Resistência do shunt (Ω) |
| `OUTPUT_PERIOD_MS` | 500 | output.c | Período de saída JSON |
| Moving Average N | 5 | uart_thw.c | Janela da média móvel THW |

---

## Stack Tecnológica

| Camada | Tecnologia |
|--------|-----------|
| **MCU** | ESP32 (Xtensa LX6, dual-core) |
| **Framework** | ESP-IDF v6.0 |
| **Toolchain** | xtensa-esp-elf-gcc 15.2.0 |
| **RTOS** | FreeRTOS (integrado no IDF) |
| **ADC API** | `adc_oneshot` (nova API v5+) |
| **UART API** | `esp_driver_uart` (`driver/uart.h`) |
| **Sincronização** | FreeRTOS Mutex (`xSemaphore`) |
| **Timing** | `esp_timer_get_time()` + `vTaskDelayUntil()` |
| **Build** | CMake + Ninja (via `idf.py`) |
| **Linguagem** | C (GNU C23) |

---

## Diferenças em relação ao código Arduino original

| Problema (Arduino) | Solução (ESP-IDF) |
|--------------------|--------------------|
| `delay(50)` bloqueante | `vTaskDelayUntil()` — tasks paralelas |
| `String` (fragmenta heap) | Buffers `char[]` estáticos |
| `Serial.print()` espalhados | Saída JSON única no output task |
| Contador artificial (`contador++`) | Timer determinístico do RTOS |
| Sem filtro | EMA no ADC + Moving Average no THW |
| Leitura ADC/UART no mesmo loop | Tasks separadas com prioridade e core definidos |
| `readStringUntil()` bloqueante | `uart_read_bytes()` com timeout |
