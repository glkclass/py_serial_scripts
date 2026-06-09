#!/bin/python3

import logging
import argparse
import os

# import sys
# sys.path.extend(['scrpt', '/home/anton.voloshchuk/design/misc/oct640m-17-2nuc/capture'])

import matplotlib.pyplot as plt

# import time
from lib.scrpt.file import save as file_save
from lib.scrpt.util import get_time as util_get_time
from lib.scrpt.path import mkdir as path_mkdir

from lib.am_const import Cmd as CMD

from lib.custom_functions import convert_sensorVtemp_EUtoV, convert_sensorVtemp_VtoC
from lib.custom_functions import convert_GSK_volts_to_eu, convert_GFID_volts_to_eu


# from am_serial_util import run_cmd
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


def read_bba_temperature(port_id, **args):
    status, bbl_eu = read_bba_temperature_eu(port_id=port_id, **args)
    bbl = bbl_eu, convert_sensor_temp_bbl_eu_to_celsius(bbl_eu)
    log.debug(f'Read BBL. EU: 0x{round(bbl[0]):04X}. Cels: {bbl[1]:3.2f}')
    return bbl[1]


def read_fpga_temperature(port_id, **args):
    status, temp_eu = read_fpga_temperature_eu(port_id=port_id, **args)
    temp_celsius = convert_fpga_temp_eu_to_celsius(temp_eu)
    return temp_celsius


def read_sensor_temperature(port_id, **args):
    status, temp_eu = read_sensor_temperature_eu(port_id=port_id, **args)
    temp_celsius = convert_sensorVtemp_VtoC(convert_sensorVtemp_EUtoV(temp_eu), "K618")
    return temp_celsius


def sensor_setup_update_gsk(port_id, val, **args):
    log.debug(f'Update GSK value: {val:1.4f} Volts')
    val_eu = convert_GSK_volts_to_eu(val, "K618")
    sensor_setup_update_gsk_eu(val_eu)


def sensor_setup_update_gfid(port_id, val, **args):
    log.debug(f'Update GFID value:  {val:1.4f} Volts')
    val_eu = convert_GFID_volts_to_eu(val, "K618")
    sensor_setup_update_gfid_eu(val_eu)


def open_port_100k(port_id, **args):
    open_port(port_id=port_id, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_100K, **args)


def open_port_1m(port_id, **args):
    open_port(port_id=port_id, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_1M, **args)


def read_temp(port_id, **args):
    fpga_temp = read_fpga_temperature(port_id=port_id, no_am_status_check=True, **args)
    bba_temp = read_bba_temperature(port_id=port_id, no_am_status_check=True, **args)
    log.info(f'Fpga temperature: {fpga_temp: 3.1f} C')
    log.info(f'Sensor BBL temperature: {bba_temp: 3.1f} C')
    return fpga_temp, bba_temp


def send_sensor_stop_sequence(port_id, **args):
    log.info('Send sensor "Stop sequence"..')
    sensor_setup_update_tint(val_eu=0, **args)


def calc_bbl_temp(bbl_eu):
    bbl_eu = int(bbl_eu, 16)
    log.info(f'Calc BBL temp. BBL EU value: 0x{round(bbl_eu):04X}. Temp Cels: {convert_sensor_temp_bbl_eu_to_celsius(bbl_eu):3.2f}')


def compare_two_ones(args):
    """Access AM device using 'am serial' protocol """

    args.port = '/dev/ttyUSB0'
    open_port_100k(args.port)
    am_establish_connection(print_log_disable=True)
    # system_setup_disable_calib_update_mode(no_am_status_check=True)
    log.info(f'Firmware version: {read_firmware_version(no_am_status_check=True)[1]}')
    read_temp()


    args.port = '/dev/ttyUSB1'
    open_port_100k(args.port)
    am_establish_connection(print_log_disable=True)
    # system_setup_disable_calib_update_mode(no_am_status_check=True)
    log.info(f'Firmware version: {read_firmware_version(no_am_status_check=True)[1]}')
    read_temp()

    N_RUNS = 15
    tm0 = util_get_time()['now']
    temp = {'fpga_0': [], 'fpga_1': [], 'sensor_0': [], 'sensor_1': [], 'bba': []}

    plt.ion()
    plt.grid()
    plt.ylabel('C')

    for i in range(N_RUNS):
        log.info(i)
        read_temp()
        temp['fpga_0'].append(read_fpga_temperature(args.port, no_am_status_check=True))
        temp['sensor_0'].append(read_sensor_temperature(args.port, no_am_status_check=True))
        read_temp()
        temp['fpga_1'].append(read_fpga_temperature(no_am_status_check=True))
        temp['sensor_1'].append(read_sensor_temperature(no_am_status_check=True))
        plt.plot(temp['fpga_0'])
        plt.plot(temp['fpga_1'])
        plt.plot(temp['sensor_0'])
        plt.plot(temp['sensor_1'])
        plt.draw()
        plt.pause(1)

        if 0 == i % 10:
            tm1 = util_get_time()['now']
            path_mkdir('/tmp/compare_two_ones')
            file_save(temp, f"/tmp/compare_two_ones/temp_{tm0} {tm1 - tm0}.json", 'json')

    send_sensor_stop_sequence()
    # system_setup_enable_calib_update_mode(, no_am_status_check=True)
    # system_setup_enable_print_log_mode(, no_am_status_check=True)
    close_port()

    send_sensor_stop_sequence()
    # system_setup_enable_calib_update_mode(no_am_status_check=True)
    # system_setup_enable_print_log_mode(port_idx=1, no_am_status_check=True)
    close_port()


def compare_fpga_vs_bba_temperature():

    fpga_temp, bba_temp = read_temp()

    N_RUNS = 15
    tm0 = util_get_time()['now']
    temp = {'fpga': [], 'bba': []}

    plt.ion()
    plt.grid()
    plt.ylabel('C')

    for i in range(N_RUNS):
        log.info(i)
        fpga_temp, bba_temp = read_temp()
        temp['fpga'].append(fpga_temp)
        temp['bba'].append(bba_temp)
        plt.plot(temp['fpga'])
        plt.plot(temp['bba'])
        plt.draw()
        plt.pause(1)

        if 0 == i % 10:
            tm1 = util_get_time()['now']
            path_mkdir('/tmp/compare_fpga_vs_bba_temperature')
            file_save(temp, f"/tmp/compare_fpga_vs_bba_temperature/temp_{tm0} {tm1 - tm0}.json", 'json')

    # send_sensor_stop_sequence()


def run_debug(args):
    pass
    # log.info(f'firmware version: {read_firmware_version(no_am_status_check=NO_RX_CMD_CHECK)[1]}')

    args.port = '/dev/ttyUSB0'
    open_port_100k(args.port)
    # open_port_1m(args.port)

    am_establish_connection(port_id=args.port, print_log_disable=True, no_am_status_check=True)
    system_setup_disable_activity_mode(port_id=args.port, no_am_status_check=True)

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



    # send_sensor_stop_sequence(no_am_status_check=True)

    # compare_fpga_vs_bba_temperature()

    # read_am_status()

    # system_setup_enable_triger(no_am_status_check=True)
    # system_setup_disable_triger(no_am_status_check=True)

    # system_setup_enable_pal(port_id=args.port)


    # system_setup_raw_image(port_id=args.port, no_am_status_check=True)
    # system_setup_calib_image(port_id=args.port, no_am_status_check=True)
    # system_setup_calib_autoffset_image(no_am_status_check=True)
    # system_setup_calib_autominmax_image(no_am_status_check=True)

    system_setup_enable_activity_mode(port_id=args.port, no_am_status_check=True)
    system_setup_enable_print_log_mode(port_id=args.port, no_am_status_check=True)
    close_port(port_id=args.port)


def execute_task(args):
    """Access OCT device using 'am serial' protocol """
    log.info(f'Task: {args.task}')

    if 'run_debug' == args.task:
        run_debug(args)
    elif 'calc_bbl_temp' == args.task:
        calc_bbl_temp(args.bbl)
    elif 'compare_two_ones' == args.task:
        compare_two_ones(args)
    else:
        open_port_100k(args.port)
        am_establish_connection(port_id=args.port, print_log_disable=True)
        system_setup_disable_activity_mode(port_id=args.port, no_am_status_check=True)

        if 'test' == args.task:
            log.info(f'Firmware version: {read_firmware_version(port_id=args.port, no_am_status_check=True)[1]}')
        elif 'read_temp' == args.task:
            read_temp(port_id=args.port)
        elif 'stop_sensor' == args.task:
            send_sensor_stop_sequence(port_id=args.port, no_am_status_check=True)
        elif 'set_raw_image' == args.task:
            system_setup_raw_image(port_id=args.port, no_am_status_check=True)
        elif 'set_calib_image' == args.task:
            system_setup_calib_image(port_id=args.port, no_am_status_check=True)
        elif 'set_calib_autooffset_image' == args.task:
            system_setup_calib_autoffset_image(port_id=args.port, no_am_status_check=True)
        elif 'set_calib_autominmax_image' == args.task:
            system_setup_calib_autominmax_image(port_id=args.port, no_am_status_check=True)
        elif 'disable_trigger' == args.task:
            system_setup_disable_triger(port_id=args.port, no_am_status_check=True)
        elif 'enable_trigger' == args.task:
            system_setup_enable_triger(port_id=args.port, no_am_status_check=True)
        else:
            log.error(f'Unimplemented task: {args.task}')

        system_setup_enable_activity_mode(port_id=args.port, no_am_status_check=True)
        system_setup_enable_print_log_mode(port_id=args.port, no_am_status_check=True)
        close_port(port_id=args.port)


class CustomArgumentFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


if __name__ == "__main__":
    tasks = ['test', 'read_temp', 'stop_sensor', 'set_raw_image', 'set_calib_image', 'set_calib_autominmax_image', 'set_calib_autooffset_image', 'disable_trigger', 'enable_trigger', 'calc_bbl_temp', 'run_debug']
    use_cases = f"""
How to use.
    Using this script we can read / write any parameters from / to AM device.
    The procedure is the next:
        1) Connect to AM using serial port (default port: {_UART_PORT_ID} (can be changed), baudrate: {_UART_BAUDRATE_100K}). May take some time: tens of seconds.
        2) Disable update of calibration coefficients & logging
        3) Read or write data from / to AM
        4) Enable update of calibration coefficients & logging

    Case 1:
        Check connection (connect to AM, read firmware version) using default serial port({_UART_PORT_ID})
        <python3 {os.path.basename(__file__)}>

    Case 2:
        Read FPGA and Sensor temperatures using serial port /dev/ttyUSB1
        <python3 {os.path.basename(__file__)} --task read_temp --port /dev/ttyUSB1>

    Case 3:
        Send 'Stop sequence to sensor'
        <python3 {os.path.basename(__file__)} --task stop_sensor --port /dev/ttyUSB1>

    Case 4: 
        Setup image post processing mode: no calibration - no streching (raw image)
        <python3 {os.path.basename(__file__)} --task set_raw_image --port /dev/ttyUSB1>

    Case 5:
        Setup image post processing mode: calibration - no streching
        <python3 {os.path.basename(__file__)} --task set_calib_imagev>

    Case 6:
        Setup image post processing mode: calibration - Auto minmax streching
        <python3 {os.path.basename(__file__)} --task set_calib_autominmax_image --port /dev/ttyUSB1>

    Case 7:
        Setup image post processing mode: calibration - Auto offset streching
        <python3 {os.path.basename(__file__)} --task set_calib_autooffset_image --port /dev/ttyUSB1>

    Case 8:
        Disable trigger
        <python3 {os.path.basename(__file__)} --task disable_trigger --port /dev/ttyUSB1>

    Case 9:
        Enable trigger
        <python3 {os.path.basename(__file__)} --task enable_trigger --port /dev/ttyUSB1>
    """

    parser = argparse.ArgumentParser(description="""Read / write access to OCT640 device.""",
                                     # formatter_class=argparse.RawDescriptionHelpFormatter,
                                     formatter_class=CustomArgumentFormatter,
                                     epilog=use_cases)

    parser.add_argument('-t', '--task', type=str, choices=tasks, help=f"""
Task to run: {tasks}""", default='test')

    parser.add_argument('-p', '--port', type=str, help=f"""
Serial port to communicate with AM device: smth like {_UART_PORT_ID} or any other serial port""", default=_UART_PORT_ID)

    parser.add_argument('-bbl', '--bbl', type=str, help=f"""
Blind balometers 16-bit value""", default=0x0000)

    args = parser.parse_args()

    # Used for ST debug
    if os.environ.get('AVV_DEBUG', None) is not None:
        args.task = 'run_debug'

    assert args.task in tasks, f'Unsupported task: {args.task}'
    execute_task(args)
    log.info('Buy')
