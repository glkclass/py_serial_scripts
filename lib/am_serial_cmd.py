import time
import logging

from lib.am_serial_ports import _UART_PORT_TYPE, _UART_PORT_ID, _UART_BAUDRATE_115K
from lib.am_serial_ports import open_port, close_port
from lib.am_const import SENSOR_SPI_TINT_REG_ADDR, SENSOR_SPI_GSK_REG_ADDR, SENSOR_SPI_GFID_REG_ADDR
from lib.am_const import Cmd as CMD
from lib.am_serial_util import execute_txn

# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def send_am_cmd(port_id, cmd, verbose=True):
    if verbose:
        log.info(f'Send cmd: {cmd.name}')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[cmd.value])


def proxy_board_setup_write_spi_reg(port_id, reg_val):
    assert (0x0000 <= reg_val <= 0xFFFF), f'Wrong proxy board SPI register value: 0x{reg_val:0X}. Should not exceed 16-bit: 4-bit addr + 12-bit value '
    log.debug(f"Update Sensor SPI register. Reg addr/value = 0x{reg_val:04X}")
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_WR_SENSOR_REG.value, reg_val & 0xFF, (reg_val >> 8) & 0xFF])
    time.sleep(0.2)  # 200 ms pause to be more than pause generated in Vitis code (10 ms according to Sensor datasheet)


def proxy_board_setup_send_blind_balometers(port_id):
    log.info(f'Update sensor settings: send blind balometers')
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=0xe192)
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=0xf000)


def proxy_board_setup_dont_send_blind_balometers(port_id):
    log.info(f"Update sensor settings: don't send blind balometers")
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=0xe192)
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=0xf001)


def proxy_board_setup_update_tint(port_id, val_eu):
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Wrong proxy board param value 0x{val_eu:0X}. Should not exceed 12-bit.'
    val_reg = SENSOR_SPI_TINT_REG_ADDR + val_eu
    log.info(f'Update sensor settings: TINT reg:  0x{val_reg:04X}')
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=val_reg)


def proxy_board_setup_update_gsk(port_id, val_eu):
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Wrong proxy board param value 0x{val_eu:0X}. Should not exceed 12-bit.'
    val_reg = SENSOR_SPI_GSK_REG_ADDR + val_eu
    log.info(f'Update sensor settings: GSK reg:  0x{val_reg:04X}')
    proxy_board_setup_write_spi_reg(port_id=port_id, reg_val=val_reg)


def proxy_board_setup_update_gfid(port_id, val_eu):
    assert val_eu >= 0 and val_eu <= 0xFFF, f'Wrong proxy board param value 0x{val_eu:0X}. Should not exceed 12-bit.'
    val_reg = SENSOR_SPI_GFID_REG_ADDR + val_eu
    log.info(f'Update sensor settings: GFID reg: 0x{val_reg:04X}')
    proxy_board_setup_write_spi_reg(port_id=port_id, val_eu=val_reg)


def system_setup_skip_blind_balometers(port_id):
    log.info("Update sensor settings: skip blind balometers")
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_WR_SKIP_BLIND_BALOMETERS.value])


def system_setup_dont_skip_blind_balometers(port_id):
    log.info("Update sensor settings: Dont skip blind balometers")
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_WR_DONT_SKIP_BLIND_BALOMETERS.value])


def system_setup_enable_activity_mode(port_id):
    log.info(f'Enable OCT640M activity')
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_ENABLE_ACTIVITY_MODE.value])


def system_setup_disable_activity_mode(port_id):
    log.info(f'Disable OCT640M activity')
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_DISABLE_ACTIVITY_MODE.value])


def system_setup_enable_print_log_mode(port_id):
    log.info(f'Enable Print log to console')
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_ENABLE_PRINT_LOG_MODE.value],
                no_rx_packet_size_check=True,
                no_rx_cmd_check=True,
                no_report_error=True)


def system_setup_enable_triger(port_id):
    log.info(f'Enable triger')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_ENABLE_TRIGER.value])


def system_setup_disable_triger(port_id):
    log.info(f'Disable triger')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_DISABLE_TRIGER.value])


def system_setup_enable_pal(port_id):
    log.info(f'Enable Pal')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_ENABLE_PAL.value])


def system_setup_disable_pal(port_id):
    log.debug(f'Disable Pal')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_DISABLE_PAL.value])


def system_setup_raw_image(port_id):
    log.debug(f'Setup raw image')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_SET_PP_RAW_IMAGE.value])


def system_setup_calib_image(port_id):
    log.debug(f'Setup calibrated image')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_SET_PP_CALIB_IMAGE.value])


def system_setup_calib_autoffset_image(port_id):
    log.debug(f'Setup calibrated auto offset stretched')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOOFFSET_IMAGE.value])


def system_setup_calib_autominmax_image(port_id):
    log.debug(f'Setup calibrated auto minmax stretched image (not supported for now)')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_SET_PP_CALIB_AUTOMINMAX_IMAGE.value])


def set_oct_uart_baudrate(port_id, baudrate):
    log.info(f'Set oct uart baudrate: {baudrate}')
    execute_txn(port_id=port_id,
                tx_packet=[CMD.AM_SERIAL_CMD_WR_SET_UART_BAUDRATE.value, baudrate & 0xFF, (baudrate >> 8) & 0xFF, (baudrate >> 16) & 0xFF],
                rx_packet_size=0)


def read_telemetry_regs(port_id):
    """
        Desc:
            read six 32-bit telemetry regs
    """

    cmd = CMD.AM_SERIAL_CMD_RD_TELEMETRY_REG_0.value
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[cmd])
    reg_0 = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
    reg_1 = rx_packet[6] + (rx_packet[7] << 8) + (rx_packet[8] << 16) + (rx_packet[9] << 24)
    reg_2 = rx_packet[10] + (rx_packet[11] << 8) + (rx_packet[12] << 16) + (rx_packet[13] << 24)

    cmd = CMD.AM_SERIAL_CMD_RD_TELEMETRY_REG_1.value
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[cmd])
    reg_3 = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
    reg_4 = rx_packet[6] + (rx_packet[7] << 8) + (rx_packet[8] << 16) + (rx_packet[9] << 24)
    reg_5 = rx_packet[10] + (rx_packet[11] << 8) + (rx_packet[12] << 16) + (rx_packet[13] << 24)

    log.info(f"Read Telemetry regs[5:0]: 0x{reg_5:08X} 0x{reg_4:08X} 0x{reg_3:08X} 0x{reg_2:08X} 0x{reg_1:08X} 0x{reg_0:08X}")
    return reg_5, reg_4, reg_3, reg_2, reg_1, reg_0


def read_mipi_dphy_reg(port_id, reg_addr):
    assert reg_addr < 0xFF, f"Wrong MIPI CSI register address {reg_addr}. Should nor exceed 8-bit."
    log.info(f'Read MIPI CSI DPHY register')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_RD_MIPI_DPHY_REG.value, reg_addr])
    reg_val = rx_packet[2]
    return status, reg_val


def read_pal_dac_reg(port_id, reg_addr):
    assert reg_addr < 0xFF, f"Wrong PAL DAC register address {reg_addr}. Should nor exceed 8-bit."
    log.info(f'Read Pal DAC register')
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_RD_PAL_DAC_REG.value, reg_addr])
    reg_val = rx_packet[2]
    return status, reg_val


def read_am_firmware_version(port_id):
    log.info(f"Read AM firmware version")
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_RD_FIRMWARE_VERSION.value])
    am_version = rx_packet[2] + (rx_packet[3] >> 8) + (rx_packet[4] >> 16)
    # log.info(f"AM firmware version: {(am_version >> 16) & 0xFF}.{(am_version >> 8) & 0xFF}.{am_version & 0xFF}")
    return status, am_version


def read_bbl_temperature(port_id):
    log.debug(f"Read BBL temperature")
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_RD_BBA.value])
    bbl_temp = (rx_packet[3] << 8) + rx_packet[2] if 0 == status else None
    # log.info(f"BBL temperature: 0x{bbl_temp:04X}")
    return status, bbl_temp


def read_fpga_temperature(port_id):
    log.debug(f"Read FPGA temperature")
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_CMD_RD_FPGA_TEMP.value])
    fpga_temp = (rx_packet[3] << 8) + rx_packet[2] if 0 == status else None
    # log.info(f"FPGA temperature: 0x{fpga_temp:04X}")
    return status, fpga_temp


def convert_fpga_temp_eu_to_celsius(fpgaTempEU):
    fpgaTemp = ((fpgaTempEU * 503.975) / 65536) - 273.15
    return fpgaTemp


def convert_sensor_temp_bbl_eu_to_celsius(bba_temp_eu):
    foo = bba_temp_eu * 0.0000366 + 0.5
    temp = foo * (-207.9) + 478.17
    return temp


def read_temp(port_id):
    _, fpga_temp_eu = read_fpga_temperature(port_id=port_id)
    fpga_temp_celsius = convert_fpga_temp_eu_to_celsius(fpga_temp_eu)
    log.info(f'Fpga temperature: {fpga_temp_celsius: 3.1f} C')
    _, bbl_eu = read_bbl_temperature(port_id=port_id)
    bbl = convert_sensor_temp_bbl_eu_to_celsius(bbl_eu)
    log.info(f'Sensor BBL temperature: {bbl: 3.1f} C')


if __name__ == "__main__":
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_115K)
    close_port()
    log.debug("Bye")
