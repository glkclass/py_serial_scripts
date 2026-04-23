import time
import subprocess
import logging
import random


from lib.am_format import sprintf_arr
from lib.am_crc import am_serial_compute_crc
from lib.am_serial_ports import open_port, close_port, cleanup_port_buffer, send_packet, recieve_packet, get_serial_ports
from lib.am_serial_ports import CRC_32_SIZE

from lib.am_serial_ports import _UART_TIMEOUT


# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'
_UART_BAUDRATE_100K = 115200
_UART_BAUDRATE_1M = 115200 * 7


# usb cdc port
_CDC_PORT_ID = '/dev/ttyACM0'
_CDC_PORT_TYPE = 'cdc'


# iic slave port
# _IIC_PORT_ID = '/dev/i2c-8'
# _IIC_PORT_TYPE = 'iic'
# _IIC_DEVICE_ADDR = 0x48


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
AM_CMD_WR_SENSOR_REG = 0x80                         # Write 16-bit([IIC_TX_BYTE0, IIC_TX_BYTE1]) value to Sensor SPI
AM_CMD_WR_CDC_EN = 0x81                             # Enable CDC
AM_CMD_WR_UVC_ENABLE = 0x82                         # Enable UVC
AM_CMD_WR_DDR_DISABLE = 0x83                        # Disable DDR3 memory
AM_CMD_WR_DDR_ENABLE = 0x84                         # Enable DDR3 memory
AM_CMD_WR_DONT_SKIP_BLIND_BALOMETERS = 0x85         # Don't skip blind balometers
AM_CMD_WR_SKIP_BLIND_BALOMETERS = 0x86              # Skip blind balometers
AM_SERIAL_CMD_WR_ENABLE_PAL = 0x87                  # Enable PAL
AM_SERIAL_CMD_WR_DISABLE_PAL = 0x88                 # Disable PAL
AM_SERIAL_CMD_WR_ENABLE_CALIB_UPDATE_MODE = 0x89    # Enable Flash programming mode
AM_SERIAL_CMD_WR_DISABLE_CALIB_UPDATE_MODE = 0x8A   # Disable Flash programming mode
AM_SERIAL_CMD_WR_ENABLE_PRINT_LOG_MODE = 0x8B       # Enable print log to console
AM_SERIAL_CMD_WR_DISABLE_PRINT_LOG_MODE = 0x8C      # Disable print log to console
AM_SERIAL_CMD_WR_PAL_DAC_REG = 0x8D                 # Write Pal DAC register
AM_SERIAL_CMD_WR_MIPI_DPHY_REG = 0x8E               # Write MIPI DPY register
AM_SERIAL_CMD_WR_SET_UART_BAUDRATE = 0x8F           # Set uart baudrate

AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOMINMAX_IMAGE = 0x90   # Calibrated stretched image (auto minmax used)
AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOOFFSET_IMAGE = 0x91   # Calibrated stretched image (auto offset used) Not supported for now.
AM_SERIAL_CMD_WR_SET_PP_CALIB_IMAGE = 0x92              # Calibrated image (no streching)
AM_SERIAL_CMD_WR_SET_PP_RAW_IMAGE = 0x93                # raw image (no calibration)

AM_SERIAL_CMD_WR_ENABLE_TRIGER = 0x94               # Enable trigger
AM_SERIAL_CMD_WR_DISABLE_TRIGER = 0x95              # Disable triger

# Wr Flash cmd
AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE = 0xA0          # Erase 64-KB flash sector
AM_SERIAL_CMD_WR_FLASH_BULK_ERASE = 0xA1            # Erase whole flash
AM_SERIAL_CMD_WR_FLASH_PROGRAM = 0xA2               # Write flash
AM_SERIAL_CMD_WR_FLASH_COPY = 0xA3                  # Copy flash data to DDR

# debug commands
AM_CMD_DBG_WR_PRINT_BBA = 0xC0                      # Print (to Vitis console) Blind balometer acc value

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

IMAGE_HEIGHT = 480

# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def sprintf_status_error(status, rx_packet):
    return f"""Handshake error: b{status:04b}. Failed `feedback packet length`({TXN_LENGTH_STATUS_ERRROR_MASK:04b})\
/ `returned first CMD byte`({TXN_CMD_STATUS_ERRROR_MASK:04b}) / `returned AM status`({TXN_AM_STATUS_ERRROR_MASK:04b}) / `crc`({TXN_CRC_STATUS_ERRROR_MASK:04b}). : {sprintf_arr(rx_packet)}"""


def flash_op(flash_type='Settings', flash_addr=0, size=RTX_DATA_PACKET_MAX_LENGTH, op='compute_crc', **args):
    """
        Desc: Write given number of bytes from DDR RAM to flash memory given address
        Args:
            flash_type: 0 - Settings flash, 1 - Config flash
            flash_addr: staring flash address to write
            size: number of bytes to write. Should be uploaded in advance.
            op: 'compute_crc', 'erase', 'program', 'copy'
            **args: pass through
        Ret: status
    """
    assert op in ['compute_crc', 'erase', 'program', 'copy'], f'Wrong op: {op} !'
    assert flash_type in ['Settings', 'Config'], f"Wrong flash type: {flash_type} !"
    assert 0 == (flash_addr % FLASH_PAGE_SIZE), f"Flash address: 0x{flash_addr:0X} should be multiple of flash page size: {FLASH_PAGE_SIZE} !"
    assert 0 == (size % FLASH_PAGE_SIZE), f"Size: 0x{size:0X} should be multiple of flash page size: {FLASH_PAGE_SIZE} !"
    if 'erase' == op:
        assert 0 == (flash_addr % FLASH_SECTOR_SIZE), f"Flash address: 0x{flash_addr:0X} for erase should be multiple of 64K !"
        assert 0 == (size % FLASH_SECTOR_SIZE), f"Erase size: 0x{size:0X} should be multiple of sector size: {FLASH_SECTOR_SIZE} !"
    assert size > 0, f'Too small size for work: {size}'

    max_size = SETTINGS_FLASH_SIZE if 'Settings' == flash_type else CONFIG_FLASH_SIZE
    assert flash_addr + size <= max_size, f"Too much data:{size} for flash type: {flash_type} addr: {flash_addr:08X}!"

    op_desc = {'compute_crc': 'Compute flash data CRC', 'erase': 'Erase flash', 'program': 'Program flash', 'copy': 'Copy flash data to DDR. May be not supported!!!'}
    cmd = {'compute_crc': AM_SERIAL_CMD_RD_FLASH_CRC, 'erase': AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE, 'program': AM_SERIAL_CMD_WR_FLASH_PROGRAM, 'copy': AM_SERIAL_CMD_WR_FLASH_COPY}

    log.info(f'{op_desc[op]}. Flash type: {flash_type}, addr: 0x{flash_addr:08X}, data size: {size}')

    flash_idx = 0 if 'Settings' == flash_type else 1
    status, rx_packet = execute_txn(tx_packet=[cmd[op], flash_idx,
                                               flash_addr & 0xFF, (flash_addr >> 8) & 0xFF, (flash_addr >> 16) & 0xFF, (flash_addr >> 24) & 0xFF,
                                               size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF, (size >> 24) & 0xFF], rx_packet_size=0, timeout=5, no_am_status_check=True, **args)
    addr_i = flash_addr
    while addr_i < flash_addr + size:
        _, rx_packet = execute_txn(tx_packet=[cmd[op]], tx_packet_size=0, timeout=120, no_am_status_check=True, **args)
        addr_i = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
        progress = int(100 * (addr_i - flash_addr) / size)
        log.info(f'{progress}%..')
    log.info(f'..Done')

    _, rx_packet = execute_txn(tx_packet=[cmd[op]], tx_packet_size=0, timeout=10, no_am_status_check=True, **args)

    if 'compute_crc' == op:
        if len(rx_packet) >= 7:
            return rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
        else:
            return None


def flash_bulk_erase(flash_type='Settings', **args):
    """
        Desc: Erase whole flash memory
        Args:
            flash_type: 0 - Settings flash, 1 - Config flash
            **args: pass through
        Ret: status
    """
    assert flash_type in ['Settings', 'Config'], f"Wrong flash type: {flash_type}!"
    log.debug(f'Bulk erase flash type: {flash_type}')

    flash_idx = 0 if 'Settings' == flash_type else 1
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE, flash_idx], **args)

    log.info('..Done')
    return status


def system_setup_enable_triger(**args):
    """
        Desc: Enable Triger
    """
    log.io(f'Enable triger')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_ENABLE_TRIGER], **args)


def system_setup_disable_triger(**args):
    """
        Desc: Disable Triger
    """
    log.info(f'Disable triger')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_DISABLE_TRIGER], **args)


def set_uart_baudrate(baudrate, **args):
    """
        Desc: Set uart baudrate. Max value: (2^24) - 1. Default setting is: 115200
        Args:
            baudrate: Uart baudrate. Depends om current hardware. 1152000 - the max rate that was tested.
            **args: pass through
        Ret: None
    """
    log.info(f'Set uart baudrate: {baudrate}')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_SET_UART_BAUDRATE, baudrate & 0xFF, (baudrate >> 8) & 0xFF, (baudrate >> 16) & 0xFF], rx_packet_size=0, **args)


def system_setup_enable_pal(**args):
    """
        Desc: Enable Pal
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Enable Pal')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_ENABLE_PAL], **args)


def system_setup_disable_pal(**args):
    """
        Desc: Disable Pal
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Disable Pal')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_DISABLE_PAL], **args)


####################################################
def system_setup_raw_image(**args):
    """
        Desc: Disable Calibration
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Setup raw image')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_SET_PP_RAW_IMAGE], **args)


def system_setup_calib_image(**args):
    """
        Desc: Enable Calibration
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Setup calibrated image')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_SET_PP_CALIB_IMAGE], **args)


def system_setup_calib_autoffset_image(**args):
    """
        Desc: Set histogram type to auto minmax
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Setup calibrated auto offset stretched')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOOFFSET_IMAGE], **args)


def system_setup_calib_autominmax_image(**args):
    """
        Desc: Set histogram type to auto offset
        Args:
            **args: pass through
        Ret: None
    """
    log.debug(f'Setup calibrated auto minmax stretched image (not supported for now)')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOMINMAX_IMAGE], **args)


######################################
def read_telemetry_regs(**args):
    """
        Desc:
            read 3 32-bit telemetry regs
    """

    cmd = AM_SERIAL_CMD_RD_TELEMETRY_REG_0
    status, rx_packet = execute_txn(tx_packet=[cmd], **args)
    reg_0 = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
    reg_1 = rx_packet[6] + (rx_packet[7] << 8) + (rx_packet[8] << 16) + (rx_packet[9] << 24)
    reg_2 = rx_packet[10] + (rx_packet[11] << 8) + (rx_packet[12] << 16) + (rx_packet[13] << 24)

    cmd = AM_SERIAL_CMD_RD_TELEMETRY_REG_1
    status, rx_packet = execute_txn(tx_packet=[cmd], **args)
    reg_3 = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
    reg_4 = rx_packet[6] + (rx_packet[7] << 8) + (rx_packet[8] << 16) + (rx_packet[9] << 24)
    reg_5 = rx_packet[10] + (rx_packet[11] << 8) + (rx_packet[12] << 16) + (rx_packet[13] << 24)

    log.info(f"Read Telemetry regs[5:0]: 0x{reg_5:08X} 0x{reg_4:08X} 0x{reg_3:08X} 0x{reg_2:08X} 0x{reg_1:08X} 0x{reg_0:08X}")
    return reg_5, reg_4, reg_3, reg_2, reg_1, reg_0


def read_mipi_dphy_reg(reg_addr, **args):
    """
        Desc: Read MIPI DPHY ReDriver register
        Args:
            reg_addr: 1-Byte MIPI DPHY ReDriver register address
            **args: pass through
        Ret: 1 Byte value
    """
    log.debug(f'Read MIPI DPHY register')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_RD_MIPI_DPHY_REG, reg_addr], **args)
    reg_val = rx_packet[2]
    return status, reg_val


def write_mipi_dphy_reg(reg_addr, reg_val, **args):
    """
        Desc: Write MIPI DPHY ReDriver register
        Args:
            reg_addr: 1-Byte MIPI DPHY ReDriver register address
            reg_val: 1-Byte MIPI DPHY ReDriver register value
            **args: pass through
        Ret: None
    """
    assert reg_addr >= 0 and reg_addr <= 0xFF, f'Register addr({reg_addr}) should be 1-Byte size!'
    assert reg_val >= 0 and reg_val <= 0xFF, f'Register value({reg_val}) should be 1-Byte size!'

    log.debug(f'Write MIPI DPHY register: addr = 0x{reg_addr} / value = 0x{reg_val}')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_MIPI_DPHY_REG, reg_addr, reg_val], **args)


def read_pal_dac_reg(reg_addr, **args):
    """
        Desc: Read Pal DAC register
        Args:
            reg_addr: 1-Byte DAC register address
            **args: pass through
        Ret: 1 Byte value
    """
    log.debug(f'Read Pal DAC register')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_RD_PAL_DAC_REG, reg_addr], **args)
    reg_val = rx_packet[2]
    return status, reg_val


def write_pal_dac_reg(reg_addr, reg_val, **args):
    """
        Desc: Write Pal DAC register
        Args:
            reg_addr: 1-Byte DAC register address
            reg_val: 1-Byte DAC register value
            **args: pass through
        Ret: None
    """
    assert reg_addr >= 0 and reg_addr <= 0xFF, f'Register addr({reg_addr}) should be 1-Byte size!'
    assert reg_val >= 0 and reg_val <= 0xFF, f'Register value({reg_val}) should be 1-Byte size!'

    log.debug(f'Write Pal DAC register: addr = 0x{reg_addr} / value = 0x{reg_val}')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_PAL_DAC_REG, reg_addr, reg_val], **args)


def system_setup_enable_print_log_mode(**args):
    """
        Desc: Enable Print log to console
        Args: **args: pass through
        Ret: None
    """
    log.debug(f'Enable Print log to console')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_ENABLE_PRINT_LOG_MODE], no_rx_packet_size_check = True, no_rx_cmd_check = True, no_report_error=True, **args)


def am_establish_connection(print_log_disable=True, **args):
    """
        Desc:
            Establish a connection with 'am serial' device.
             - Disable logging to uart
             - Generate pause to let 'am serial' device perform a cleaning up of input uart buffers from trash bytes
             - Check the connection is established correctly.
             - If not - repeat the procedure.
            Have to be executed before any communication using uart to let 'am serial handshake' working.
            May take some time.
        Args: **args: pass through
        Ret: None
    """

    n_tries = 3
    try_idx = 0
    random.seed(int(time.time()) % 256)
    while n_tries > try_idx:
        log.info('Trying to establish connection..')
        if print_log_disable:
            system_setup_disable_print_log_mode(**args)
            time.sleep(5)

        cleanup_port_buffer()
        status, _ = read_am_status(no_report_error=True, **args)
        if 0 == status:
            log.info('Connection established.')
            break
        else:
            try_idx += 1
            if try_idx < n_tries:
                pause = random.randint(1, 7)
                log.warning(f'One more try #{try_idx} of {n_tries}. Wait for {pause} sec..')
                time.sleep(pause)
            else:
                log.error("Can't establish 'am serial' connection.")
                assert False


def system_setup_disable_print_log_mode(**args):
    """
        Desc: Disable Print log to console.
        Args: **args: pass through
        Ret: None
    """
    log.info(f'Disable Print log to console')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_DISABLE_PRINT_LOG_MODE], rx_packet_size=0, **args)


def system_setup_enable_calib_update_mode(**args):
    """
        Desc: Enable 'Flash access' mode
        Args: **args: pass through
        Ret: None
    """
    log.debug(f'Enable update of calib tables')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_ENABLE_CALIB_UPDATE_MODE], **args)


def system_setup_disable_calib_update_mode(**args):
    """
        Desc: Disable 'Flash access' mode
        Args: **args: pass through
        Ret: None
    """
    log.info(f'Disable update of calib tables')
    execute_txn(tx_packet=[AM_SERIAL_CMD_WR_DISABLE_CALIB_UPDATE_MODE], **args)


def read_am_status(**args):
    """
        Desc:
            Read AM system status
        Args:
            **args: pass through
        Ret:
            status - execution status
            AM system status: 1 - Ok, 0 - Fail.
    """
    status_opt = {1: 'Ok', 0: 'Fail', None: None}
    log.info(f"Read 'AM system status' flag..")
    cmd = AM_SERIAL_CMD_RD_AM_STATUS
    status, rx_packet = execute_txn(tx_packet=[cmd], **args)
    am_status = rx_packet[2] if 0 == status else None
    am_status = status_opt.get(am_status, None)
    log.info(f"'AM system status' flag: {am_status}")
    return status, am_status


def sensor_setup_send_blind_balometers(**args):
    """
        Desc:
            Update sensor settings
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug(f'Update sensor settings: send blind balometers')
    send_sensor_spi_reg(0xe192, **args)
    send_sensor_spi_reg(0xf000, **args)


def sensor_setup_dont_send_blind_balometers(**args):
    """
        Desc:
            Update sensor settings
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug(f'Update sensor settings: don\'t send blind balometers')
    send_sensor_spi_reg(0xe192, **args)
    send_sensor_spi_reg(0xf001, **args)


def system_setup_skip_blind_balometers(**args):
    """
        Desc:
            Remove blind balometers from frame transmitted.
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Skip blind balometers')
    execute_txn(tx_packet=[AM_CMD_WR_SKIP_BLIND_BALOMETERS], **args)


def system_setup_dont_skip_blind_balometers(**args):
    """
        Desc:
            Don't remove blind balometers from frame transmitted (transmit whole frame as it comes)
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Don\'t skip blind balometers')
    execute_txn(tx_packet=[AM_CMD_WR_DONT_SKIP_BLIND_BALOMETERS], **args)


def sensor_setup_update_tint(val_eu, **args):
    """
        Desc:
            Update sensor TINT value
        Args:
            val: TINT value in EU
            **args: pass through
        Ret:
            None
    """
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Register value should be 12-bit max: {val_eu}'
    val_reg = SENSOR_SPI_TINT_REG_ADDR + val_eu
    log.debug(f'Update TINT reg:  0x{val_reg:04X}')
    send_sensor_spi_reg(val_reg, **args)


def sensor_setup_update_gsk(val_eu, **args):
    """
        Desc:
            Update sensor GSK value
        Args:
            val: GSK value in EU
            **args: pass through
        Ret:
            None
    """
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Register value should be 12-bit max: {val_eu}'
    val_reg = SENSOR_SPI_GSK_REG_ADDR + val_eu
    log.debug(f'Update GSK reg:  0x{val_reg:04X}')
    send_sensor_spi_reg(val_reg, **args)


def sensor_setup_update_gfid(val_eu, **args):
    """
        Desc:
            Update sensor GFID value
        Args:
            val_eu: GFID value in EU
            **args: pass through
        Ret:
            None
    """
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Register value should be 12-bit max: {val_eu}'
    val_reg = SENSOR_SPI_GFID_REG_ADDR + val_eu
    log.debug(f'Update GFID reg: 0x{val_reg:04X}')
    send_sensor_spi_reg(val_reg, **args)


def system_setup_disable_ddr_memory(**args):
    """
        Desc:
            Disable DDR3 memory (assert input reset signal)
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Disable DDR memory')
    execute_txn(tx_packet=[AM_CMD_WR_DDR_DISABLE], **args)


def system_setup_enable_ddr_memory(**args):
    """
        Desc:
            Enable DDR3 memory (de-assert input reset signal)
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Enable DDR memory')
    execute_txn(tx_packet=[AM_CMD_WR_DDR_ENABLE], **args)


def read_bb_transmitted(**args):
    """
        Desc:
            read 'Blind balometers transmitted' flag
        Args:
            **args: pass through
        Ret:
            1-bit flag: 1 - transmitted; 0 - are not transmitted
    """

    cmd = AM_SERIAL_CMD_RD_BB_TRANSMITTED

    status, rx_packet = execute_txn(tx_packet=[cmd], **args)

    flag = rx_packet[2]
    log.debug(f"Read 'Blind balometers transmitted' flag: {flag}")
    return status, flag


def read_firmware_version(**args):
    """
        Desc:
            read FPGA and Micocode firmware versions
        Args:
            **args: pass through
        Ret:
            Two firmware versions (FPGA and Microcode) in format a.b.c <-> 10.10.12 bit: {'fpga': (int, int, int), 'mc':(int, int, int)}
    """

    VFW = 10, 10, 12  # version field width
    VFM = 0x3FF, 0x3FF, 0xFFF  # version field mask

    log.debug(f"Read firmware version")
    cmd = AM_CMD_RD_FIRMWARE_VERSION
    status, rx_packet = execute_txn(tx_packet=[cmd], **args)

    ver = [(rx_packet[4 * i + 5] << 24) + (rx_packet[4 * i + 4] << 16) + (rx_packet[4 * i + 3] << 8) + rx_packet[4 * i + 2] for i in range(2)]  # get 32bit versions 
    ver = [((ver[i] >> (VFW[1] + VFW[2])) & VFM[0], (ver[i] >> (VFW[2])) & VFM[1], ver[i] & VFM[2]) for i in range(2)]  # convert to 10.10.12 bit format
    ver = {'fpga': ver[0], 'mc': ver[1]}
    log.debug(f"Firmware version. FPGA: {ver['fpga'][0]}.{ver['fpga'][1]}.{ver['fpga'][2]}, Microcode: {ver['mc'][0]}.{ver['mc'][1]}.{ver['mc'][2]}")
    return status, ver


def read_bba_temperature(**args):
    """
        Desc:
            read blind balometers temperature
        Args:
            **args: pass through
        Ret:
            Averaged 16bit value of 2 blind balometers in EU
    """
    cmd = AM_CMD_RD_BBA

    status, rx_packet = execute_txn(tx_packet=[cmd], **args)

    bba = (rx_packet[3] << 8) + rx_packet[2]
    log.debug(f'Read BBA. 0x{bba:04X}')
    return status, bba


def read_temperature(cmd, **args):
    """
        Desc:
            read FPGA or Sensor temperature
        Args:
            cmd: 1-byte 'Read temperature' command
            **args: pass through
        Ret:
            Temperature in EU
    """
    assert AM_CMD_RD_FPGA_TEMP == cmd or AM_CMD_RD_SENSOR_TEMP == cmd, f'Wrong command {cmd} to read temperature'
    status, rx_packet = execute_txn(tx_packet=[cmd], **args)
    temp = (rx_packet[3] << 8) + rx_packet[2]
    src = {AM_CMD_RD_FPGA_TEMP: 'FPGA', AM_CMD_RD_SENSOR_TEMP: 'Sensor'}[cmd]
    log.debug(f'Read {src} temperature: 0x{temp:04X}')
    return status, temp


def read_fpga_temperature(**args):
    return read_temperature(AM_CMD_RD_FPGA_TEMP, **args)


def read_sensor_temperature(**args):
    return read_temperature(AM_CMD_RD_SENSOR_TEMP, **args)


def system_setup_enable_uvc(**args):
    """
        Desc:
            Enable UVC mode of USB 1.1
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Enable UVC mode')
    execute_txn(tx_packet=[AM_CMD_WR_UVC_ENABLE], **args)


def system_setup_enable_cdc(**args):
    """
        Desc:
            Enable CDC mode of USB 1.1
        Args:
            **args: pass through
        Ret:
            None
    """
    log.debug('Enable CDC mode')
    execute_txn(tx_packet=[AM_CMD_WR_CDC_EN], **args)


def send_sensor_spi_reg(reg_val, **args):
    """
        Desc:
            send Sensor SPI register value (16 bits)
        Args:
            reg_val: Sensor SPI register value (16 bits)
            **args: pass through
        Ret:
            None
    """
    assert (0x0000 <= reg_val <= 0xFFFF), f'Register addr + value should be 16-bit max: {reg_val}'

    execute_txn(tx_packet=[AM_CMD_WR_SENSOR_REG, reg_val & 0xFF, (reg_val >> 8) & 0xFF], **args)
    time.sleep(0.2)  # 200 ms pause to be more than pause generated in Vitis code (10 ms according to Sensor datasheet)
    # log.debug(f"Send Sensor SPI register: 0x{reg_val:04x}")


def send_data_packet(addr=0, data_packet=[], **args):
    """
        Desc: Send data packet up to 64MB to am.
        Args:
            addr: DDR memory tmp buffer offset to store data packet to
            data_packet: data packet
            **args: pass through
        Ret: status
    """
    assert isinstance(data_packet, (list, tuple)), f'Wrong data packet type: {type(data_packet)}!'
    packet_size = len(data_packet)
    assert packet_size <= RTX_DATA_PACKET_MAX_LENGTH, f"Too large size of data packet: {packet_size}!"
    assert addr <= SETTINGS_FLASH_SIZE, f"Too large addr of data packet: {addr}!"
    log.debug(f'Send data packet of size: {packet_size}')

    status, _ = execute_txn(tx_packet=[AM_SERIAL_CMD_WR_DATA_PACKET,
                                       packet_size & 0xFF, (packet_size >> 8) & 0xFF, (packet_size >> 16) & 0xFF, (packet_size >> 24) & 0xFF,
                                       addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF, (addr >> 24) & 0xFF],
                                       
                            **args)
    if 0 != status:
        return

    status, _ = execute_txn(tx_packet=data_packet, tx_packet_size=packet_size, tx_crc_size=32, **args)
    # log.info('..Done')
    return status


def receive_data_packet(addr=0, size=RTX_DATA_PACKET_MAX_LENGTH, **args):
    """
        Desc: Receive data packet up to 64MB to am.
        Args:
            addr: DDR memory tmp buffer offset to read data packet from
            size: size of data packet to receive
            **args: pass through
        Ret: status, read data packet_size
    """
    assert size <= RTX_DATA_PACKET_MAX_LENGTH, f"Too large size of data packet for receving: {size}!"
    assert addr <= SETTINGS_FLASH_SIZE, f"Too large addr of data packet: {addr}!"
    log.debug(f'Receive data packet of size: {size}')
    status, rx_packet = execute_txn(tx_packet=[AM_SERIAL_CMD_RD_DATA_PACKET,
                                               size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF, (size >> 24) & 0xFF,
                                               addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF, (addr >> 24) & 0xFF],
                                    rx_packet_size=RX_DATA_PACKET_HANDSHAKE_LENGTH + size + CRC_32_SIZE, rx_crc_size=32, **args)

    log.debug(f'{sprintf_arr(rx_packet)}')
    log.debug('..Done')
    return status, rx_packet


def execute_txn(port_idx=0,
                tx_packet=[],
                tx_packet_size=N_TX_BYTES - 1,
                rx_packet_size=N_RX_BYTES,
                tx_crc_size=8,
                rx_crc_size=8,
                no_rx_packet_size_check=False,
                no_rx_cmd_check=False,
                no_am_status_check=False,
                no_report_error=False,
                **args):
    """
        Desc:
            execute complex AM transaction: write 'tx_packet_size' bytes then read 'rx_packet_size' bytes
            AM device returns just written 'command' in byte #0 of read data to check consistency
        Args:
            tx_packet: up to 'tx_packet_size' bytes of write data
            port_idx: port index
        Ret:
            Read data: 
                status - execution status
                rx_packet - 'rx_packet_size' read bytes
    """

    port_type = get_serial_ports().get(port_idx, {'type': None})['type']
    status = 0
    if port_type in (_UART_PORT_TYPE, _CDC_PORT_TYPE):

        if tx_packet_size > 0:
            # checkin tx packet
            assert (len(tx_packet)) <= tx_packet_size
            for item in tx_packet:
                assert (0x00 <= item <= 0xFF)

            if (len(tx_packet) < tx_packet_size):
                tx_packet.extend((tx_packet_size - len(tx_packet)) * [NOT_USED])

            crc = am_serial_compute_crc(tx_packet, crc_size=tx_crc_size)
            crc = [crc & 0xFF, (crc >> 8) & 0xFF, (crc >> 16) & 0xFF, (crc >> 24) & 0xFF] if 32 == tx_crc_size else [crc]
            # log.debug('Start txn sending..')
            send_packet(packet=tx_packet, port_idx=port_idx, **args)
            send_packet(packet=crc, port_idx=port_idx, **args)
            # log.debug('Done')

        if rx_packet_size > 0:
            # log.debug('Start txn receiving')
            status, rx_packet = recieve_packet(
                n_byte=rx_packet_size,
                port_idx=port_idx,
                no_rx_packet_size_check=no_rx_packet_size_check,
                **args)

            if no_rx_packet_size_check:
                log.debug(f'No rx packet size check')
                return 0, rx_packet
            elif 0 != status:
                log.error(f'Rx packet size check failed !')
                assert no_report_error | (0 == status), sprintf_status_error(status, rx_packet)
                return status, rx_packet

            # Check rx packet integrity

            if not no_rx_cmd_check:
                status = status if tx_packet[0] == rx_packet[0] else status | TXN_CMD_STATUS_ERRROR_MASK
                if 0 != status:
                    log.error(f'Rx packet cmd check status failed')

            if not no_am_status_check and rx_packet_size > 1:
                status = status if 0 == (rx_packet[1] & AM_SERIAL_SYSTEM_STATUS_ERROR_MASK) else status | TXN_AM_STATUS_ERRROR_MASK
                if 0 != status:
                    log.error(f'AM status check failed !')

            # Check crc
            if 8 == rx_crc_size:
                if rx_packet_size > 1:
                    status = status if am_serial_compute_crc(rx_packet, packet_size=len(rx_packet) - 1, crc_size=8) == rx_packet[-1] else status | TXN_CRC_STATUS_ERRROR_MASK
                else:
                    status = status | TXN_CRC_STATUS_ERRROR_MASK
                    log.error(f"Not enough data in packet to compute crc-8: {rx_packet_size}")
            elif 32 == rx_crc_size:
                if rx_packet_size > 4:
                    calc_crc = am_serial_compute_crc(rx_packet, packet_size=len(rx_packet) - 4, crc_size=32)
                    rx_crc = (rx_packet[-1] << 24) + (rx_packet[-2] << 16) + (rx_packet[-3] << 8) + rx_packet[-4]
                    if calc_crc != rx_crc:
                        status = status | TXN_CRC_STATUS_ERRROR_MASK
                        log.error(f'rx crc: 0x{rx_crc:8x} != calculated crc: 0x{calc_crc:8x}')
                else:
                    status = status | TXN_CRC_STATUS_ERRROR_MASK
                    log.error(f"Not enough data in packet to compute crc-32: {rx_packet_size}")
            elif 0 == rx_crc_size:
                log.info('No crc check')

            log.debug(f'{status=:04b}')
            assert no_report_error | (0 == status), sprintf_status_error(status, rx_packet)
            return status, rx_packet
        else:
            log.debug(f'No rx packet receive')
            return 0, None
    else:
        assert False, f'No opened port with such index {port_idx} in {get_serial_ports()}'


def set_uart_rate_1M(print_log_disable=True):
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_100K)
    am_establish_connection(print_log_disable=print_log_disable)  # This command is mandatory for correct work and should be called before any other commands !!!
    set_uart_baudrate(_UART_BAUDRATE_1M)
    close_port()


def run_cmd(cmd):
    log.debug(subprocess.run(
        cmd, shell=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, universal_newlines=True, close_fds=True).stdout)


if __name__ == "__main__":
    pass
    # run_cmd('lsusb')
    # run_cmd('i2cdetect -l')
    # run_cmd('ls -la')
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_100K)
    close_port()
    log.debug("Bye")
