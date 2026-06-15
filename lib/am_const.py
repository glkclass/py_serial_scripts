from enum import Enum



# uart port
# _UART_PORT_ID = '/dev/ttyUSB0'
# _UART_PORT_TYPE = 'uart'
# _UART_BAUDRATE_100K = 115200
# _UART_BAUDRATE_1M = 115200 * 7


# usb cdc port
# _CDC_PORT_ID = '/dev/ttyACM0'
# _CDC_PORT_TYPE = 'cdc'


RX_DATA_PACKET_HANDSHAKE_LENGTH = 4
RTX_DATA_PACKET_MAX_LENGTH = 4096  # max size of data packet to send / receive


# Txn status error masks
TXN_LENGTH_STATUS_ERRROR_MASK = 1
TXN_CMD_STATUS_ERRROR_MASK = 2
TXN_AM_STATUS_ERRROR_MASK = 4
TXN_CRC_STATUS_ERRROR_MASK = 8


# Flash size consts
SETTINGS_FLASH_SIZE = pow(2, 26)  # 2^26 Bytes = 64 MBytes.'Settings flash' size
CONFIG_FLASH_SIZE = pow(2, 22)  # 2^22 Bytes = 4 MBytes. 'Config flash' size
FLASH24_SIZE = pow(2, 24)  # 2^24 Bytes = 16 MBytes. Max flash size using 24-bit addressing
FLASH32_SIZE = pow(2, 32)  # 2^32 Bytes = 4 GBytes. Max flash size using 32-bit addressing
FLASH_PAGE_SIZE = pow(2, 8)
FLASH_SECTOR_SIZE = pow(2, 16)
SIZEOF_KB = pow(2, 10)


# Dummy const
NOT_USED = 0xCC


# AM transaction tx/rx data size
N_TX_BYTES = 16
N_RX_BYTES = 16

CRC_IDX = 15  # Index of last packet byte containing CRC


#error consts
AM_SERIAL_CMD_DUMMY = 0xCC                          #  Uinitialized byte
AM_SERIAL_SYSTEM_STATUS_ERROR_MASK = 1              #  Ok status
AM_SERIAL_UNSUPPORTED_COMMAND_ERROR = 2             #  Non existing command
AM_SERIAL_CRC_ERROR = 4                             #  Wrong crc
AM_SERIAL_DATA_OVERFLOW_ERROR = 8                   #  Too large amount of data to write or read


# Sensor SPI reg addresses
SENSOR_SPI_GSK_REG_ADDR = 0x2000
SENSOR_SPI_GFID_REG_ADDR = 0x3000
SENSOR_SPI_TINT_REG_ADDR = 0x1000


class Cmd(Enum):
    # 1-byte read commands starting from 0x00
    # 0x5A and 0x5B command codes are forbidden since they are reserved for am serial flash communication protocol !!!
    AM_SERIAL_CMD_WR_DATA_PACKET = 0x5C                 # Write large data packet from host to am
    AM_SERIAL_CMD_RD_DATA_PACKET = 0x5D                 # Read large data packet from am to host

    AM_CMD_RD_FPGA_TEMP = 0x00                          # Read FPGA temperature
    AM_CMD_RD_SENSOR_TEMP = 0x01                        # Read Sensor temperature
    AM_CMD_RD_BBA = 0x02                                # Read 3 Blind balometers values
    AM_CMD_RD_FIRMWARE_VERSION = 0x03                   # Read FPGA and Microcode firmware versions
    AM_SERIAL_CMD_RD_BB_TRANSMITTED = 0x04              # Read flag indicating blind balometers are transmitted
    AM_SERIAL_CMD_RD_AM_STATUS = 0x05                   # Read AM system status
    AM_SERIAL_CMD_RD_PAL_DAC_REG = 0x06                 # Read Pal DAC register
    AM_SERIAL_CMD_RD_MIPI_DPHY_REG = 0x07               # Read MIPI DPHY register

    # Rd Flash cmd
    AM_SERIAL_CMD_RD_FLASH_CRC = 0x20                   # Read flash crc

    AM_SERIAL_CMD_RD_TELEMETRY_REG_0 = 0x70               # Read Telemetry regs
    AM_SERIAL_CMD_RD_TELEMETRY_REG_1 = 0x71               # Read Telemetry regs

    # 1-byte write commands starting from 0x80
    AM_CMD_WR_SENSOR_REG = 0x80                             # Write 16-bit([IIC_TX_BYTE0, IIC_TX_BYTE1]) value to Sensor SPI
    AM_CMD_WR_CDC_EN = 0x81                                 # Enable CDC
    AM_CMD_WR_UVC_ENABLE = 0x82                             # Enable UVC
    AM_CMD_WR_DDR_DISABLE = 0x83                            # Disable DDR3 memory
    AM_CMD_WR_DDR_ENABLE = 0x84                             # Enable DDR3 memory
    AM_CMD_WR_DONT_SKIP_BLIND_BALOMETERS = 0x85             # Don't skip blind balometers
    AM_CMD_WR_SKIP_BLIND_BALOMETERS = 0x86                  # Skip blind balometers
    AM_SERIAL_CMD_WR_ENABLE_PAL = 0x87                      # Enable PAL
    AM_SERIAL_CMD_WR_DISABLE_PAL = 0x88                     # Disable PAL
    AM_SERIAL_CMD_WR_ENABLE_ACTIVITY_MODE = 0x89            # Enable Flash programming mode
    AM_SERIAL_CMD_WR_DISABLE_ACTIVITY_MODE = 0x8A           # Disable Flash programming mode
    AM_SERIAL_CMD_WR_ENABLE_PRINT_LOG_MODE = 0x8B           # Enable print log to console
    AM_SERIAL_CMD_WR_DISABLE_PRINT_LOG_MODE = 0x8C          # Disable print log to console
    AM_SERIAL_CMD_WR_PAL_DAC_REG = 0x8D                     # Write Pal DAC register
    AM_SERIAL_CMD_WR_MIPI_DPHY_REG = 0x8E                   # Write MIPI DPY register
    AM_SERIAL_CMD_WR_SET_UART_BAUDRATE = 0x8F               # Set uart baudrate

    AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOMINMAX_IMAGE = 0x90   # Calibrated stretched image (auto minmax used)
    AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOOFFSET_IMAGE = 0x91   # Calibrated stretched image (auto offset used) Not supported for now.
    AM_SERIAL_CMD_WR_SET_PP_CALIB_IMAGE = 0x92              # Calibrated image (no streching)
    AM_SERIAL_CMD_WR_SET_PP_RAW_IMAGE = 0x93                # raw image (no calibration)

    AM_SERIAL_CMD_WR_ENABLE_TRIGER = 0x94
    AM_SERIAL_CMD_WR_DISABLE_TRIGER = 0x95

    AM_SERIAL_CMD_WR_MIPI_CSI_PHY_RST_ON = 0x96
    AM_SERIAL_CMD_WR_MIPI_CSI_PHY_RST_OFF = 0x97

    AM_SERIAL_CMD_WR_MIPI_CSI_STREAMING_ON = 0x98
    AM_SERIAL_CMD_WR_MIPI_CSI_STREAMING_OFF = 0x99

    AM_SERIAL_CMD_WR_MIPI_CSI_ULPS_ON = 0x9A
    AM_SERIAL_CMD_WR_MIPI_CSI_ULPS_OFF = 0x9B

    AM_SERIAL_CMD_WR_FLASHING_LED_ON = 0x9C
    AM_SERIAL_CMD_WR_FLASHING_LED_OFF = 0x9D

    AM_SERIAL_CMD_WR_ACTIVATE_MIPI_CSI_TX = 0xB0
    AM_SERIAL_CMD_WR_DEACTIVATE_MIPI_CSI_TX = 0xB1
    AM_SERIAL_CMD_WR_RESET_MIPI_CSI_TX = 0xB2

    # Wr Flash cmd
    AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE = 0xA0          # Erase 64-KB flash sector
    AM_SERIAL_CMD_WR_FLASH_BULK_ERASE = 0xA1            # Erase whole flash
    AM_SERIAL_CMD_WR_FLASH_PROGRAM = 0xA2               # Write flash
    AM_SERIAL_CMD_WR_FLASH_COPY = 0xA3                  # Copy flash data to DDR

    # debug commands
    AM_CMD_DBG_WR_PRINT_BBA = 0xC0                      # Print (to Vitis console) Blind balometer acc value
