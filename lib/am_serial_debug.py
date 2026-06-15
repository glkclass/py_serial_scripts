#!/bin/python3

import logging

from lib.scrpt.file import save as file_save
from lib.scrpt.util import get_time as util_get_time
from lib.scrpt.path import mkdir as path_mkdir

from lib.am_const import Cmd as CMD

from lib.custom_functions import convert_sensorVtemp_EUtoV, convert_sensorVtemp_VtoC
from lib.custom_functions import convert_GSK_volts_to_eu, convert_GFID_volts_to_eu

from lib.am_crc import am_serial_compute_crc

from lib.am_format import sprintf_arr

from lib.am_serial_util import send_cmd
from lib.am_serial_util import convert_sensor_temp_bbl_eu_to_celsius, convert_fpga_temp_eu_to_celsius
from lib.am_serial_util import sensor_setup_update_tint, read_firmware_version, read_bb_transmitted, read_am_status
from lib.am_serial_util import read_pal_dac_reg, write_pal_dac_reg, read_mipi_dphy_reg
from lib.am_serial_util import read_fpga_temperature as read_fpga_temperature_eu, read_sensor_temperature as read_sensor_temperature_eu, read_bba_temperature as read_bba_temperature_eu
from lib.am_serial_util import sensor_setup_update_gsk as sensor_setup_update_gsk_eu, sensor_setup_update_gfid as sensor_setup_update_gfid_eu
from lib.am_serial_util import sensor_setup_send_blind_balometers, sensor_setup_dont_send_blind_balometers
from lib.am_serial_util import system_setup_dont_skip_blind_balometers, system_setup_skip_blind_balometers
from lib.am_serial_util import system_setup_enable_triger, system_setup_disable_triger
from lib.am_serial_util import system_setup_enable_pal, system_setup_disable_pal
from lib.am_serial_util import system_setup_raw_image, system_setup_calib_image, system_setup_calib_autoffset_image, system_setup_calib_autominmax_image
from lib.am_serial_util import system_setup_enable_print_log_mode, system_setup_disable_print_log_mode, am_establish_connection, system_setup_enable_activity_mode, system_setup_disable_activity_mode
from lib.am_serial_util import send_data_packet, receive_data_packet
from lib.am_serial_util import RTX_DATA_PACKET_MAX_LENGTH
from lib.am_serial_util import _UART_BAUDRATE_100K, _UART_BAUDRATE_1M

from lib.am_serial_ports import open_port, close_port, get_serial_ports

# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'


_LOG_LEVEL_INFO = logging.INFO
_LOG_LEVEL_DEBUG = logging.DEBUG

logging.basicConfig(
    level=logging.DEBUG,
    style="{",
    format="{asctime} {levelname:7} | {message} | {pathname}, {lineno}",
    datefmt="%H:%M:%S",
)

logging.getLogger('lib.am_serial_ports').setLevel(_LOG_LEVEL_INFO)
logging.getLogger('lib.am_serial_util').setLevel(_LOG_LEVEL_INFO)

log = logging.getLogger(__name__)
log.setLevel(_LOG_LEVEL_INFO)


def run_am_serial_c_debug(args):

    args.port = '/dev/ttyUSB0'
    open_port(port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_100K, **args)

    am_establish_connection(port_id=args.port, print_log_disable=True)
    system_setup_disable_activity_mode(port_id=args.port)

    # read_temp(port_id=args.port, )

    # send_cmd(AM_SERIAL_CMD_WR_FLASHING_LED_ON)
    # send_cmd(AM_SERIAL_CMD_WR_FLASHING_LED_OFF)

    # for idx in range(30):
    #     log.info(idx)
    #     send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_STREAMING_OFF)
    #     time.sleep(1)
    #     # send_cmd(CMD.AM_SERIAL_CMD_WR_DEACTIVATE_MIPI_CSI_TX)
    #     time.sleep(1)
    #     # send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_ULPS_ON)
    #     time.sleep(1)
    #     send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_PHY_RST_OFF)
    #     time.sleep(5)


    #     send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_PHY_RST_ON)
    #     time.sleep(1)
    #     # send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_ULPS_OFF)
    #     time.sleep(1)
    #     # send_cmd(CMD.AM_SERIAL_CMD_WR_ACTIVATE_MIPI_CSI_TX)
    #     # send_cmd(CMD.AM_SERIAL_CMD_WR_RESET_MIPI_CSI_TX, verbose=False)
    #     time.sleep(1)
    #     send_cmd(CMD.AM_SERIAL_CMD_WR_MIPI_CSI_STREAMING_ON)
    #     time.sleep(5)



    # send_sensor_stop_sequence()

    # compare_fpga_vs_bba_temperature()

    # read_am_status()

    # system_setup_enable_triger()
    system_setup_disable_triger(port_id=args.port)

    # system_setup_enable_pal(port_id=args.port)


    # system_setup_raw_image(port_id=args.port)
    # system_setup_calib_image(port_id=args.port)
    # system_setup_calib_autoffset_image()
    # system_setup_calib_autominmax_image()

    system_setup_enable_activity_mode(port_id=args.port)
    system_setup_enable_print_log_mode(port_id=args.port)
    close_port(port_id=args.port)


def down_file(args):
    bin_folder = "bin"
    args.file = os.path.join(bin_folder, "readout_file.bin")
    args.addr = 0 * 1024 * 1024
    args.size = 1 * 1024 * 1024
    args.flash_type = "Settings"
    args.mode = "r"
    check_for_dumm(args, "r")
    download_file_from_flash(args)


def up_settings_file(args):
    args.file = os.path.join('..', 'calibration/bin', '24020031_flash_firmware_0.7.0.bin')
    args.flash_type = 'Settings'
    # args.addr = 0* 1024 * 1024
    # args.size = 2 * 1024 * 1024
    args.mode = 'w'
    check_for_dumm(args)
    upload_file_to_flash(args)


def up_cu_config_file(args, name=None):
    bin_folder = 'bin'
    assert name is not None
    args.file = os.path.join(bin_folder, name)
    args.flash_type = 'Config'
    args.mode = 'w'
    check_for_dumm(args)
    upload_file_to_flash(args)


def up_am_config_file(args, name):
    bin_folder = 'bin'
    args.file = os.path.join(bin_folder, name)
    args.flash_type = 'Config'
    args.mode = 'w'
    check_for_dumm(args)
    upload_file_to_flash(args)


def run_am_serial_fc_debug(args):

    if True:  # setup connection
        open_port(
            port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=args.baudrate_am
        )
        am_establish_connection(
            port_id=args.port, print_log_disable=True,
        )
        send_sensor_stop_sequence(port_id=args.port, no_rx_cmd_check=True)
        system_setup_disable_activity_mode(
            port_id=args.port, no_rx_cmd_check=True
        )
        set_oct_uart_baudrate(port_id=args.port, baudrate=args.baudrate_host)
        set_port_baudrate(port_id=args.port, baudrate=args.baudrate_host)
        time.sleep(3)
        am_establish_connection(
            port_id=args.port, print_log_disable=True,
        )


    #
    # down_file(args)

    #
    up_cu_config_file(args, "oct640_cu_top.bin")
    # up_cu_config_file(args, "oct640_cu_top_0_2_0.bin")
    # up_cu_config_file(args, "oct640_cu_top_0.4.0-check-done.1+23.Branch.feature-check-done.Sha.425940bcb56841ce3a244947fdcc75e39a3a906f.bin")

    # up_am_config_file(args, 'oct640_am_top_0_14_0.bin')
    # up_am_config_file(args, 'top_pal_v2.bin')


    #
    # up_settings_file(args)

    close_port(args.port)


if __name__ == "__main__":
    run_debug()