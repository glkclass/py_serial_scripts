#!/usr/bin python3
import argparse
import logging
import os
import time
from pathlib import Path

from lib.am_crc import am_serial_compute_crc
from lib.am_serial_ports import close_port, open_port
from lib.am_serial_util import (
    _UART_BAUDRATE_1M,
    _UART_BAUDRATE_100K,
    _UART_PORT_ID,
    _UART_PORT_TYPE,
    CONFIG_FLASH_SIZE,
    FLASH_PAGE_SIZE,
    FLASH_SECTOR_SIZE,
    RTX_DATA_PACKET_MAX_LENGTH,
    SETTINGS_FLASH_SIZE,
    SIZEOF_KB,
    am_establish_connection,
    flash_op,
    read_firmware_version,
    read_telemetry_regs,
    receive_data_packet,
    send_data_packet,
    sensor_setup_update_tint,
    set_uart_baudrate,
    system_setup_disable_calib_update_mode,
    system_setup_enable_calib_update_mode,
    system_setup_enable_print_log_mode,
)
from lib.am_serial_util import read_bba_temperature as read_bba_temperature_eu
from lib.am_serial_util import read_fpga_temperature as read_fpga_temperature_eu
from lib.am_serial_util import read_sensor_temperature as read_sensor_temperature_eu
from lib.custom_functions import convert_fpgaTemp_EUtoC

DATA_CHUNK = RTX_DATA_PACKET_MAX_LENGTH


_LOG_LEVEL_INFO = logging.INFO
_LOG_LEVEL_DEBUG = logging.DEBUG

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s : %(message)-128s : %(filename)s, %(lineno)d",
    datefmt="%Y/%m/%d %H:%M:%S",
)
logging.getLogger("lib.am_serial_ports").setLevel(_LOG_LEVEL_INFO)
logging.getLogger("lib.am_serial_util").setLevel(_LOG_LEVEL_INFO)

log = logging.getLogger(__name__)
log.setLevel(_LOG_LEVEL_INFO)


def convert_bba_temp(bba_temp_eu):
    foo = bba_temp_eu * 0.0000366 + 0.5
    temp = foo * (-207.9) + 478.17
    return temp


def read_bba_temperature(**args):
    status, bba_eu = read_bba_temperature_eu(**args)
    bba = bba_eu, convert_bba_temp(bba_eu)
    log.debug(f"Read BBA. EU: 0x{round(bba[0]):04X}. Cels: {bba[1]:3.2f}")
    return bba[1]


def read_fpga_temperature(**args):
    status, temp_eu = read_fpga_temperature_eu(**args)
    temp_celsius = convert_fpgaTemp_EUtoC(temp_eu)
    return temp_celsius


def read_temp(**args):
    fpga_temp = read_fpga_temperature(no_am_status_check=True, **args)
    bba_temp = read_bba_temperature(no_am_status_check=True, **args)
    log.info(f"Fpga temperature: {fpga_temp: 3.1f} C")
    log.info(f"Sensor BBL temperature: {bba_temp: 3.1f} C")
    return fpga_temp, bba_temp


def read_status_reg(cfg={}):
    sr = "Add command to read status register"
    return sr


def check_for_dumm(file_name, cfg, mode="w"):
    assert isinstance(file_name, str), (
        f"Unacceptable file name(<{file_name}>) type({type(file_name)}): Should be 'string'!"
    )
    if "w" == mode:
        assert os.path.exists(file_name), f"File: '{file_name}' doesn't exist"
    assert cfg["flash_type"] in ["Settings", "Config"], (
        f"Wrong flash type: {cfg['flash_type']}"
    )


def upload_data(data=[], cfg={}):
    data_size = len(data)
    log.info(f"Uploading {data_size} bytes to AM/CU")
    n_chunk = data_size / DATA_CHUNK
    n_chunk_i = int(n_chunk / 64)
    i = 0
    left = 0
    right = left + DATA_CHUNK if DATA_CHUNK < data_size else data_size
    while left < data_size:
        send_data_packet(
            addr=left, data_packet=data[left:right], no_am_status_check=True
        )
        left = right
        right = left + DATA_CHUNK if left + DATA_CHUNK < data_size else data_size
        i += 1
        if i >= n_chunk_i:
            i = 0
            log.info(f"{int(100 * left / data_size)}%..")
    log.info("..Done")


def check_data_integrity(args, data, cfg):
    log.info(f"Check data integrity")

    # Check crc
    rx_crc = flash_op(
        flash_type=cfg["flash_type"],
        flash_addr=args.addr,
        size=len(data),
        op="compute_crc",
    )  # read flash data crc
    log.info("Compute gold data crc")
    gold_crc = am_serial_compute_crc(packet=data, crc_size=32, verbose=True)
    if gold_crc == rx_crc:
        log.info(f"CRC gold vs CRC rx: 0x{gold_crc:X} vs 0x{rx_crc:X}")
        log.info("Check integrity: Ok")
    else:
        for i in range(16):
            log.error("Check integrity: Fail. Crc mismatch!!!")
        log.error(f"CRC gold vs CRC rx: 0x{gold_crc:X} vs 0x{rx_crc:X}")

    read_telemetry_regs(no_am_status_check=True)

    # no readout
    # if 'Config' == cfg['flash_type']:  # only for config flash
    #     readout_compare_data(args, data, cfg)


def readout_compare_data(args, data, cfg):
    """Used only for debug since flash data read is not supported"""
    flash_op(
        flash_type=cfg["flash_type"], flash_addr=args.addr, size=len(data), op="copy"
    )  # copy flash data to DDR
    rx_data = receive_data(
        size=len(data),
        cfg=cfg,
    )  # flash data read not supported

    log.info(f"Compute crc ..")
    gold_crc = am_serial_compute_crc(data, crc_size=32)
    rx_crc = am_serial_compute_crc(rx_data, crc_size=32)
    log.info(f"CRC gold: 0x{gold_crc:08X} vs CRC rx data: 0x{rx_crc:08X}")
    read_telemetry_regs(no_am_status_check=True)

    # compare two data buffers
    # for i in range(len(data)):
    #     assert data[i] == rx_data[i]

    # store read out data to file
    foo = Path(args.file)
    file_name = os.path.join(foo.parent, f"{foo.stem}_read_out{foo.suffix}")
    with open(file_name, mode="wb") as fle:
        fle.write(bytes(rx_data))


def receive_data(size, cfg):
    log.info(f"Read {size} bytes from AM")
    n_chunk = size / DATA_CHUNK
    n_chunk_i = int(n_chunk / 64)
    i = 0
    left = 0
    right = left + DATA_CHUNK if DATA_CHUNK < size else size
    bar = []
    while left < size:
        status, foo = receive_data_packet(addr=left, size=right - left)
        bar.extend(foo[4:-4])
        left = right
        right = left + DATA_CHUNK if left + DATA_CHUNK < size else size
        i += 1
        if i > n_chunk_i:
            i = 0
            log.info(f"{int(100 * left / size)}%..")
    log.info("..Done")
    return bar


def upload_file_to_flash(args, cfg={}):
    with open(args.file, mode="rb") as file:
        file_data = file.read()
    file_data = [item for item in file_data]
    file_data_size = len(file_data)

    assert args.file_offs < file_data_size, (
        f"Too large input file offset: {args.file_offs}"
    )
    file_data = file_data[args.file_offs :]  # add input file offset

    assert file_data_size > 0, f"No data was read from file: {args.file}"
    assert args.size >= 0 and args.size <= file_data_size, (
        f"Wrong size: {args.size} of data to upload from file of size: {file_data_size}"
    )
    data_size = file_data_size if 0 == args.size else args.size
    data = file_data[0:data_size]

    # Extend data to be multiple of flash page size
    tail = data_size % FLASH_SECTOR_SIZE
    if tail > 0:
        data.extend([0xFF] * (FLASH_SECTOR_SIZE - tail))
        data_size = len(data)

    assert args.addr >= 0 and 0 == (args.addr % FLASH_SECTOR_SIZE), (
        f"Unaligned starting address: 0x{args.addr:08X} for erasing! Only {int(FLASH_SECTOR_SIZE / SIZEOF_KB)}KB-aligned addresses are accepted!"
    )
    if "Settings" == cfg["flash_type"]:
        assert (data_size + args.addr) <= SETTINGS_FLASH_SIZE, (
            f"Too much data: {data_size} B to upload to flash of size: {SETTINGS_FLASH_SIZE} B starting from address: {args.addr}"
        )
    if "Config" == cfg["flash_type"]:
        assert (data_size + args.addr) <= CONFIG_FLASH_SIZE, (
            f"Too much data: {data_size} B to upload to flash of size: {CONFIG_FLASH_SIZE} B starting from address: {args.addr}"
        )

    log.info("Write:")
    log.info(f"    flash: {cfg['flash_type']}")
    log.info(f"    file: '{args.file}'")
    log.info(f"    size: {data_size}")
    log.info(f"    addr: 0x{args.addr:08X}")
    log.info(f"    port: {args.port}")
    log.info(f"    baudrate: {args.baudrate_host}")

    t_start = time.time()

    upload_data(data, cfg=cfg)
    flash_op(
        flash_type=cfg["flash_type"], flash_addr=args.addr, size=data_size, op="erase"
    )
    flash_op(
        flash_type=cfg["flash_type"], flash_addr=args.addr, size=data_size, op="program"
    )
    check_data_integrity(args, data, cfg)

    duration = round(time.time() - t_start)
    log.info(
        f"Duration: {int(duration / 3600):02d}h {int((duration % 3600) / 60):02d}m {duration % 60:02d}s. Buy."
    )


def download_file_from_flash(args, cfg={}):
    foo = Path(args.file)
    file_name = os.path.join(foo.parent, f"{foo.stem}_read_out{foo.suffix}")

    size = args.size
    assert size > 0, f"Wrong data size {size} to read!"
    size = (
        size - (size % FLASH_PAGE_SIZE) + FLASH_PAGE_SIZE
        if 0 != (size % FLASH_PAGE_SIZE)
        else size
    )

    assert args.addr >= 0 and 0 == (args.addr % FLASH_PAGE_SIZE), (
        f"Unaligned starting address: 0x{args.addr:08X} for reading! Only {int(FLASH_PAGE_SIZE / SIZEOF_KB)}KB-aligned addresses are accepted!"
    )

    log.info(f"Read:")
    log.info(f"    flash: {cfg['flash_type']}")
    log.info(f"    file: '{file_name}'")
    log.info(f"    size: {size}")
    log.info(f"    addr: 0x{args.addr:08X}")
    log.info(f"    port: {args.port}")
    log.info(f"    baudrate: {args.baudrate_host}")

    t_start = time.time()
    flash_op(
        flash_type=cfg["flash_type"], flash_addr=args.addr, size=size, op="copy"
    )  # copy flash data to DDR
    rx_data = receive_data(size=size, cfg=cfg)  # flash data read not supported
    log.info(f"Store {len(rx_data)} bytes received from AM to {file_name}.")
    with open(file_name, mode="wb") as fle:
        fle.write(bytes(rx_data))
    duration = round(time.time() - t_start)
    log.info(
        f"Duration: {int(duration / 3600):02d}h {int((duration % 3600) / 60):02d}m {duration % 60:02d}s. Buy."
    )


def send_sensor_stop_sequence(**args):
    log.info('Send sensor "Stop sequence"..')
    sensor_setup_update_tint(0, **args)


def down_file(args, cfg):
    bin_folder = "bin"
    args.file = os.path.join(bin_folder, "readout_file.bin")
    args.addr = 0 * 1024 * 1024
    args.size = 1 * 1024 * 1024
    cfg["flash_type"] = "Settings"  # Config
    args.mode = "r"
    check_for_dumm(args.file, cfg, "r")
    download_file_from_flash(args, cfg)


def up_settings_file(args, cfg):
    args.file = os.path.join(
        "..", "calibration/bin", "26030015_flash_firmware_0.8.0.bin"
    )
    cfg["flash_type"] = "Settings"  # Settings
    # args.file_offs = 34 * 1024 * 1024
    # args.addr = 34 * 1024 * 1024
    # args.size = 1 * 1024 * 1024
    args.mode = "w"
    check_for_dumm(args.file, cfg)
    upload_file_to_flash(args, cfg)


def up_cu_config_file(args, cfg, ver=None):
    bin_folder = "bin"

    args.file = os.path.join(bin_folder, f"oct640_cu_top{ver}.bin")

    cfg["flash_type"] = "Config"
    args.mode = "w"
    check_for_dumm(args.file, cfg)
    upload_file_to_flash(args, cfg)


def up_am_config_file(args, cfg, name):
    bin_folder = "bin"
    args.file = os.path.join(bin_folder, name)
    cfg["flash_type"] = "Config"
    args.mode = "w"
    check_for_dumm(args.file, cfg)
    upload_file_to_flash(args, cfg)


def run_debug(args, cfg):
    #
    # down_file(args, cfg)

    #
    up_cu_config_file(args, cfg, "_0_3_0")
    # up_cu_config_file(args, cfg, "")
    # up_am_config_file(args, cfg, 'oct640_am_top_0_15_0.bin')

    #
    # up_settings_file(args, cfg)


class CustomArgumentFormatter(
    argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter
):
    pass


if __name__ == "__main__":
    use_cases = f"""
How to use.
    Two baudrates can be used: low-speed 115200 b/s (default AM device setup) and high-speed 806400 b/s.
    For big data packets (like 64Mb for coefficients) it's better to use high-speed rate.
    If 'baudrate_host' and 'baudrate_am' are different we have the next procedure of connection:
        1. Script establishes connection at 'baudrate_am'
        2. Script sends command to change AM device baudrate from 'baudrate_am' to 'baudrate_host'
        3. Script re-establishes connection at 'baudrate_host'.
        This updated AM device baudrate setup works untill 'Power Off'.


    Case 1.
        Write file to AM device Configuration flash using given uart 'port', 'file' and uart high-speed baudrate: 806400. Should take ~ 1 min for full size firmware image (less than 2MB).

        < python3 {os.path.basename(__file__)} -p {_UART_PORT_ID} -ft Config -f path_to_file >


    Case 2.
        Write file to AM device Settings flash using given uart 'port', 'file' and uart high-speed baudrate: 806400. Should take ~ 40 mins for full size 64MB file.

        < python3 {os.path.basename(__file__)} -p /dev/ttyUSB1 -ft Settings -f path_to_file >


    Case 3.
        Write file to AM device Configuration flash using given uart 'port', 'file' and uart low-speed baudrate: 115200. Should take ~10 mins for full size firmware image (less than 2MB).

        < python3 {os.path.basename(__file__)} -p /dev/ttyUSB2 -ft Config -b_h 115200 -f path_2_file >


    Case 4.
        Write file to AM device Config flash using given uart 'port', 'file' and uart high speed baudrate: 806400. Provided the AM device already has same high-speed baudrate (806400) setup.
        Can be used if the first write try was failed due to some reasons but script managed to change AM device baudrate from 115200 (default low-speed AM device setup) to 806400 (high-speed setup).
        In such a case we don't need to send command to increase AM device baudrate untill 'Power Off'. After 'Power Off' AM device reverts low-speed default setup: 115200.

        < python3 {os.path.basename(__file__)} -p /dev/ttyUSB3 -ft Config -b_am 806400 -f path_2_file >
    """

    parser = argparse.ArgumentParser(
        description="""Write binary file to AM Settings or Config flash.""",
        # formatter_class=argparse.RawDescriptionHelpFormatter,
        formatter_class=CustomArgumentFormatter,
        epilog=use_cases,
    )

    parser.add_argument(
        "-m",
        "--mode",
        type=str,
        choices=["w", "r", "test", "debug"],
        help="""
Work mode: 'w' - write file to AM device flash; 'test' - 'read flash status register' quick test; 'debug' - run debug func""",
        default="w",
    )
    parser.add_argument(
        "-b_am",
        "--baudrate_am",
        type=int,
        choices=[_UART_BAUDRATE_100K, _UART_BAUDRATE_1M],
        help="AM device has given baudrate setup",
        default=_UART_BAUDRATE_100K,
    )
    parser.add_argument(
        "-b_h",
        "--baudrate_host",
        type=int,
        choices=[_UART_BAUDRATE_100K, _UART_BAUDRATE_1M],
        help="Use given baudrate for communication with AM device",
        default=_UART_BAUDRATE_1M,
    )
    parser.add_argument(
        "-ft",
        "--flash_type",
        type=str,
        choices=["Settings", "Config"],
        help="Type of flash to communicate: Settings or Config flash",
        default="Settings",
    )
    parser.add_argument(
        "-f", "--file", type=str, help="Path to binary file to read data from"
    )
    parser.add_argument(
        "-a",
        "--addr",
        type=int,
        help="Starting flash address for data to write.",
        default=0,
    )
    parser.add_argument(
        "--file_offs",
        type=int,
        help="Starting file address for data to read.",
        default=0,
    )
    parser.add_argument(
        "-s",
        "--size",
        type=int,
        help="Size of data to be written in bytes. If 0 - size of file will be used",
        default=0,
    )
    parser.add_argument(
        "-p",
        "--port",
        type=str,
        help=f"""
Serial port to communicate with hardware: smth like /dev/ttyUSB0 or /dev/ttyUSB1 (type: {_UART_PORT_TYPE}) or any other serial port""",
        default=_UART_PORT_ID,
    )

    args = parser.parse_args()

    # Used for Sublime debug
    if os.environ.get("AVV_DEBUG", None) is not None:
        args.mode = "debug"

    # setup global config
    cfg = {"flash_type": args.flash_type, "spi_bus": 4}
    # args.baudrate_am = _UART_BAUDRATE_1M

    # establish connection
    if args.baudrate_am == args.baudrate_host:
        open_port(
            port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=args.baudrate_host
        )
        am_establish_connection(
            no_rx_cmd_check=True, no_am_status_check=True, print_log_disable=True
        )  # should be called at the start
        send_sensor_stop_sequence(no_rx_cmd_check=True, no_am_status_check=True)
        system_setup_disable_calib_update_mode(
            no_rx_cmd_check=True, no_am_status_check=True
        )
    else:
        open_port(
            port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=args.baudrate_am
        )
        am_establish_connection(
            no_rx_cmd_check=True, no_am_status_check=True, print_log_disable=True
        )  # should be called at the start
        send_sensor_stop_sequence(no_rx_cmd_check=True, no_am_status_check=True)
        system_setup_disable_calib_update_mode(
            no_rx_cmd_check=True, no_am_status_check=True
        )
        set_uart_baudrate(args.baudrate_host, no_am_status_check=True)
        close_port()
        open_port(
            port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=args.baudrate_host
        )
        time.sleep(3)
        am_establish_connection(
            no_am_status_check=True, print_log_disable=True
        )  # should be called at the start

    read_temp()

    if "w" == args.mode:
        pass
        check_for_dumm(args.file, cfg)
        upload_file_to_flash(args, cfg)
    elif "r" == args.mode:
        pass
        check_for_dumm(args.file, cfg, "r")
        download_file_from_flash(args, cfg)
    elif "test" == args.mode:
        log.info(
            f"Firmware version: {read_firmware_version(no_am_status_check=False)[1]}"
        )
    elif "debug" == args.mode:
        log.info(f"Run debug func")
        run_debug(args, cfg)

    close_port()
