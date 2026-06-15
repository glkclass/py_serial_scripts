#!/bin/python3

import logging
import argparse
import os

from lib.am_serial_ports import _UART_PORT_ID, _UART_PORT_TYPE, _UART_BAUDRATE_100K
from lib.am_serial_ports import open_port, close_port

from lib.am_serial_util import am_establish_connection

from lib.am_serial_cmd import proxy_board_setup_update_tint, read_am_firmware_version
from lib.am_serial_cmd import system_setup_raw_image, system_setup_calib_image
from lib.am_serial_cmd import system_setup_calib_autoffset_image, system_setup_calib_autominmax_image
from lib.am_serial_cmd import system_setup_disable_triger, system_setup_enable_triger
from lib.am_serial_cmd import system_setup_disable_activity_mode, system_setup_enable_activity_mode
from lib.am_serial_cmd import system_setup_enable_print_log_mode, read_temp

if 'AVV_DEBUG' in os.environ:
    from lib.am_serial_debug import run_am_serial_c_debug


logging.basicConfig(
    level=logging.DEBUG,
    style="{",
    format="{asctime} {levelname:7} | {message} | {pathname}, {lineno}",
    datefmt="%H:%M:%S",
)

logging.getLogger('lib.am_serial_ports').setLevel(logging.INFO)
logging.getLogger('lib.am_serial_util').setLevel(logging.INFO)
logging.getLogger('lib.am_serial_cmd').setLevel(logging.INFO)
log = logging.getLogger(__name__)
log.setLevel(logging.INFO)


def execute_task(args):
    if 'AVV_DEBUG' in os.environ:
        # Used for Sublime debug
        run_am_serial_c_debug(args)
    else:
        # Access OCT640m using serial port
        open_port(port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_100K)
        am_establish_connection(port_id=args.port, print_log_disable=True)
        system_setup_disable_activity_mode(port_id=args.port)

        if 'test' == args.task:
            log.info(f'Firmware version: {read_am_firmware_version(port_id=args.port)[1]}')
        elif 'read_temp' == args.task:
            read_temp(port_id=args.port)
        elif 'stop_sensor' == args.task:
            log.info('Send sensor "Stop sequence"..')
            proxy_board_setup_update_tint(port_id=args.port, val_eu=0)
        elif 'set_raw_image' == args.task:
            system_setup_raw_image(port_id=args.port)
        elif 'set_calib_image' == args.task:
            system_setup_calib_image(port_id=args.port)
        elif 'set_calib_autooffset_image' == args.task:
            system_setup_calib_autoffset_image(port_id=args.port)
        elif 'set_calib_autominmax_image' == args.task:
            system_setup_calib_autominmax_image(port_id=args.port)
        elif 'disable_trigger' == args.task:
            system_setup_disable_triger(port_id=args.port)
        elif 'enable_trigger' == args.task:
            system_setup_enable_triger(port_id=args.port)
        else:
            log.error(f'Unimplemented task: {args.task}')

        system_setup_enable_activity_mode(port_id=args.port)
        system_setup_enable_print_log_mode(port_id=args.port)
        close_port(port_id=args.port)


class CustomArgumentFormatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


if __name__ == "__main__":
    tasks = ['test', 'read_temp', 'stop_sensor', 'set_raw_image', 'set_calib_image', 'set_calib_autominmax_image', 'set_calib_autooffset_image', 'disable_trigger', 'enable_trigger']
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

    args = parser.parse_args()

    assert args.task in tasks, f'Unsupported task: {args.task}'
    execute_task(args)
    log.info('Buy')
