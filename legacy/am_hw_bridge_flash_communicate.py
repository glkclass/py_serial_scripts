#!/usr/bin python3
import os
import time
import sys
import logging
import argparse

from am_serial_flash_debug import run_debug_download_file, run_debug_upload_file_config_flash, run_debug_upload_file_coeff_flash, run_debug_upload_file_coeff_flash_cdc

from am_serial_ports import open_port, close_port, get_serial_ports, fprintf, am_serial_compute_crc_8bit

from am_serial_util import system_setup_enable_calib_update_mode, system_setup_disable_calib_update_mode, read_am_status
from am_serial_util import system_setup_enable_print_log_mode, am_establish_connection, set_uart_baudrate

from am_serial_flash_util import get_flag, get_tx_packet
from am_serial_flash_util import send_txn
from am_serial_flash_util import BRIDGE_PACKET_CRC, RESPONSE_IDX, WRITE_ENABLE_OFFS, WRITE_IN_PROGRESS_OFFS
from am_serial_flash_util import FLASH_SECTOR_SIZE, FLASH_PAGE_SIZE, SETTINGS_FLASH_SIZE, CONFIG_FLASH_SIZE, SIZEOF_KB
from am_serial_flash_util import ReadCmd, EraseCmd, ProgramCmd

_LOG_LEVEL_INFO = logging.INFO
_LOG_LEVEL_DEBUG = logging.DEBUG

# usb cdc port
_CDC_PORT_ID = '/dev/ttyACM0'
_CDC_PORT_TYPE = 'usb_cdc'

# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'
_UART_BAUDRATE = 115200
_UART_BAUDRATE_1M = 1152000
_UART_TIMEOUT = 5


formatter = logging.Formatter('%(asctime)s %(levelname)s : %(message)-128s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
logging.getLogger('am_serial_ports').setLevel(_LOG_LEVEL_INFO)
logging.getLogger('am_serial_flash_debug').setLevel(_LOG_LEVEL_INFO)
logging.getLogger('am_serial_util').setLevel(_LOG_LEVEL_INFO)
logging.getLogger('am_serial_flash_util').setLevel(_LOG_LEVEL_INFO)

logging.getLogger(__name__).setLevel(_LOG_LEVEL_DEBUG)
log = logging.getLogger(__name__)

ch = logging.StreamHandler()
ch.setFormatter(formatter)
log.addHandler(ch)
fh = logging.FileHandler(os.path.splitext(os.path.basename(__file__))[0] + '.log', 'w')
fh.setFormatter(formatter)
log.addHandler(fh)


def read_status_reg(cfg={}):
    status, response = send_txn(get_tx_packet('READ_STATUS_REGISTER', cfg=cfg))
    status_reg = response[RESPONSE_IDX]
    log.debug(f"{fprintf(response)}")
    return status_reg


def poll_status(cfg={}):
    log.debug('Poll status..')
    # return time.sleep(1)
    for i in range(10000):
        status_reg = read_status_reg(cfg=cfg)
        if 0 == (get_flag(status_reg, WRITE_ENABLE_OFFS) | get_flag(status_reg, WRITE_IN_PROGRESS_OFFS)):
            log.debug(f'Status reg cleared after {i} tries')
            break
    else:
        log.error('Poll status timeout')
        sys.exit()


def erase_flash_64kb_sector(addr=0x_00_00_00_00, cfg={}):
    assert 0 == (addr % FLASH_SECTOR_SIZE), f'Unaligned sector address: {addr}'
    send_txn(get_tx_packet('WRITE_ENABLE', cfg=cfg))
    cmd = EraseCmd[cfg['flash_mode']]
    send_txn(get_tx_packet(cmd, addr=addr, cfg=cfg))
    poll_status(cfg=cfg)


def erase_flash_mem_range(addr=0x_00_00_00_00, size=0, cfg={}):
    assert 0 == (addr % FLASH_SECTOR_SIZE), f'Unaligned starting address: 0x{addr:08X} for erasing! Only {int(FLASH_SECTOR_SIZE / SIZEOF_KB)}KB-aligned addresses are accepted!'
    num_sectors_to_erase = int(size / FLASH_SECTOR_SIZE)
    num_sectors_to_erase = num_sectors_to_erase + 1 if 0 != (size % FLASH_SECTOR_SIZE) else num_sectors_to_erase
    log.info(f'{num_sectors_to_erase} x 64KB sector(s) starting from address: 0x{addr:08X} will be erased')

    if 32 == cfg['flash_mode']:
        send_txn(get_tx_packet('ENTER_4B_ADDRESS_MODE', cfg=cfg))     # enable '4 Byte addressing' mode

    for i in range(num_sectors_to_erase):
        addr_i = addr + i * FLASH_SECTOR_SIZE
        log.info(f'Erase {int(FLASH_SECTOR_SIZE / SIZEOF_KB)}KB sector #{i} of {num_sectors_to_erase}, starting address: 0x{addr_i:08X}')
        erase_flash_64kb_sector(addr=addr_i, cfg=cfg)


def program_mem_page(data=[0x00] * FLASH_PAGE_SIZE, addr=0x_00_00_00_00, cfg={}):
    """Program 256-Byte page."""
    assert 0 == (addr % FLASH_PAGE_SIZE), f'Non-aligned address: 0x{addr:08X} for page program. Should be multiple of 0x{FLASH_PAGE_SIZE:03X}!!!'

    log.debug(f'Program page addr: 0x{addr:08X}')
    log.debug(f"{fprintf(data)}")
    send_txn(get_tx_packet('WRITE_ENABLE', cfg=cfg))
    # time.sleep(1)

    cmd = ProgramCmd[cfg['flash_mode']][cfg['spi_bus']]
    port_type = get_serial_ports()[cfg['port_idx']]['type']
    if _CDC_PORT_TYPE == port_type:  # hardware bridge is used
        foo = get_tx_packet(cmd, addr=addr, cfg=cfg)
        foo['content'].extend(data)
        foo['content'].append(BRIDGE_PACKET_CRC)
        send_txn(foo)
    elif _UART_PORT_TYPE == port_type:  # Microblaze soft driver is used
        foo = get_tx_packet(cmd, addr=addr, cfg=cfg)
        send_txn(foo)
        foo = {'content': data, 'response_len': foo['response_len']}
        foo['content'].append(am_serial_compute_crc_8bit(foo['content']))
        send_txn(foo)
    else:
        assert 0, f"Unsupported port type: {port_type} in {get_serial_ports()}"

    poll_status(cfg=cfg)


def program_flash_mem_range(data=[], addr=0x_00_00_00_00, cfg={}):
    assert 0 == (addr % FLASH_PAGE_SIZE), f'Unaligned starting address: 0x{addr:08X} for pafge program! Only {FLASH_PAGE_SIZE}B-aligned addresses are accepted!'

    tail = len(data) % FLASH_PAGE_SIZE
    if 0 < tail:
        data.extend([0xFF] * (FLASH_PAGE_SIZE - tail))
    assert 0 == (len(data) % FLASH_PAGE_SIZE)
    num_pages_to_program = int(len(data) / FLASH_PAGE_SIZE)

    if 32 == cfg['flash_mode']:
        send_txn(get_tx_packet('ENTER_4B_ADDRESS_MODE', cfg=cfg))     # enable '4 Byte addressing' mode

    for i in range(num_pages_to_program):
        addr_i = addr + i * FLASH_PAGE_SIZE
        log.info(f'Program page #{i} of {num_pages_to_program}, starting address: 0x{addr_i:08X}')
        program_mem_page(data=data[i * FLASH_PAGE_SIZE:(i + 1) * FLASH_PAGE_SIZE], addr=addr_i, cfg=cfg)


def read_flash_mem_range(addr=0x_00_00_00_00, data_size=0, cfg={}):
    num_pages_to_read = int(data_size / FLASH_PAGE_SIZE)
    num_pages_to_read = num_pages_to_read + 1 if 0 != (data_size % FLASH_PAGE_SIZE) else num_pages_to_read

    response_range = []
    for i in range(num_pages_to_read):
        addr_i = addr + i * FLASH_PAGE_SIZE
        log.info(f'Read page #{i} of {num_pages_to_read}, starting address: 0x{addr_i:08X}')
        cmd = ReadCmd[cfg['flash_mode']][cfg['spi_bus']]
        status, response = send_txn(get_tx_packet(cmd, addr=addr_i, cfg=cfg))  # read mem page
        response_range.extend(response[RESPONSE_IDX: RESPONSE_IDX + FLASH_PAGE_SIZE])
        # log.debug(f"{fprintf(response[RESPONSE_IDX: RESPONSE_IDX + FLASH_PAGE_SIZE])}")
    return response_range


def check_data_integrity(data, data_read):
    assert len(data) <= len(data_read), f'Data integrity failed: Size of data read is less than expected: {len(data_read)} < {len(data)}'
    for i in range(len(data)):
        assert data[i] == data_read[i], f'Data integrity failed:  data idx={i}, 0x{data[i]:02X} != 0x{data_read[i]:02X}'
    else:
        log.info(f'Data size = {len(data)} B, integrity check passed!')


def upload_file_to_flash(flash_content_fn='', addr=0x_00_00_00_00, size=0, cfg={}):
    assert cfg['flash_mode'] in [32, 24], f"Wrong mode: {cfg['flash_mode']}"
    assert isinstance(flash_content_fn, str), f'Unacceptable file name(<{flash_content_fn}>) type({type(flash_content_fn)}): Should be \'string\'!'
    assert os.path.exists(flash_content_fn), f'File: \'{flash_content_fn}\' doesn\'t exist'
    with open(flash_content_fn, mode='rb') as file:
        data = file.read()
    data = [item for item in data]
    data = [data[i] for i in range(size)] if size > 0 and size <= len(data) else data
    data_size = len(data)

    if 0 == cfg['flash_idx']:
        assert data_size + addr <= SETTINGS_FLASH_SIZE, f"Too much data: {data_size} B to upload to flash of size: {SETTINGS_FLASH_SIZE} B starting from address: {addr}"
    elif 1 == cfg['flash_idx']:
        assert data_size + addr <= CONFIG_FLASH_SIZE, f"Too much data: {data_size} B to upload to flash of size: {CONFIG_FLASH_SIZE} B starting from address: {addr}"

    log.info(f'Uploading binary file: \'{flash_content_fn}\' starting from address: 0x{addr:08X} using serial port: {args.port}')
    log.info(f'{data_size} bytes will be uploaded')

    t_start = time.time()
    data_size = len(data)
    erase_flash_mem_range(addr=addr, size=data_size, cfg=cfg)
    program_flash_mem_range(data=data, addr=addr, cfg=cfg)

    data_size = len(data)
    data_read = read_flash_mem_range(addr=addr, data_size=data_size, cfg=cfg)

    with open(flash_content_fn + '_readout', mode='wb') as file:
        file.write(bytes(data))

    check_data_integrity(data, data_read)

    duration = round(time.time() - t_start)
    log.info(f'Duration: {int(duration / 3600):02d}h {int((duration % 3600) / 60):02d}m {duration % 60:02d}s')


def read_file_from_flash(flash_content_fn='', addr=0x_00_00_00_00, size=0, cfg={}):
    assert size > 0, f"Wrong size: {size}"

    if 0 == cfg['flash_idx']:
        assert size + addr <= SETTINGS_FLASH_SIZE, f"Too much data: {size} B to read out from flash of size: {SETTINGS_FLASH_SIZE} B starting from address: {addr}"

    elif 1 == cfg['flash_idx']:
        assert size + addr <= CONFIG_FLASH_SIZE, f"Too much data: {size} B to read out from flash of size: {CONFIG_FLASH_SIZE} B starting from address: {addr}"

    log.info(f'Reading flash data starting from address: 0x{args.addr:08X} and storing to: \'{args.file}\' using serial port: {args.port}')

    t_start = time.time()
    data = read_flash_mem_range(addr=addr, data_size=size, cfg=cfg)
    log.info(f'{len(data)} bytes of data were read')
    log.debug(f'{fprintf(data, lf=30)}')
    
    with open(flash_content_fn, mode='wb') as file:
        file.write(bytes(data))
    duration = round(time.time() - t_start)
    log.info(f'Duration: {int(duration / 3600):02d}h {int((duration % 3600) / 60):02d}m {duration % 60:02d}s')


def set_uart_rate_1M():
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE, timeout=_UART_TIMEOUT)
    am_establish_connection()  # This command is mandatory for correct work and should be called before any other commands !!!
    set_uart_baudrate(_UART_BAUDRATE_1M)
    close_port()

def run_debug():
    log.info("Run debug")
    run_debug_download_file(args)
    # run_debug_upload_file_config_flash(args)
    # run_debug_upload_file_config_flash(args)
    # run_debug_upload_file_cdc()
    # run_debug_upload_file()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="""Write/read binary file to/from AM Settings or Config flash.""", formatter_class=argparse.ArgumentDefaultsHelpFormatter)

    parser.add_argument('-m', '--mode', type=str, choices=['w', 'r', 'test'], help="""
Work mode: 'w' - write file to flash; 'r' - read data from flash; 'test' - quick read test.""", default='test')

    parser.add_argument('-fi', '--flash_idx', type=int, choices=[0, 1], help="Index of flash to communicate: 0: Settings flash, 1: Config flash", default=0)
    parser.add_argument('-f', '--file', type=str, help="Path to binary file to read/write data")
    parser.add_argument('-a', '--addr', type=int, help="Starting flash address for data to write/read.", default=0)
    parser.add_argument('-s', '--size', type=int, help="Size of data to be read in bytes.", default=0)
    parser.add_argument('-p', '--port', type=str, help=f"Serial port to communicate with hardware: smth like {_UART_PORT_ID} (type: {_UART_PORT_TYPE}) or {_CDC_PORT_ID} (type: {_CDC_PORT_TYPE}) or any other serial port", default=_UART_PORT_ID)
    parser.add_argument('-pt', '--port_type', type=str, choices=[_UART_PORT_TYPE, _CDC_PORT_TYPE], help="Serial port type to communicate with hardware", default=_UART_PORT_TYPE)
    args = parser.parse_args()

    # Used for Sublime debug
    if os.environ.get('AVV_DEBUG', None) is not None:
        run_debug()

    if 'test' == args.mode:
        args.file = '/tmp/am_serial_flash_communicate.bin'
        args.size = 256
        args.mode = 'r'

    cfg = {'port_idx': 0, 'flash_idx': args.flash_idx, 'flash_mode': 32 if 0 == args.flash_idx else 24}

    if _CDC_PORT_TYPE == args.port_type:
        cfg['spi_bus'] = 1
        open_port(port_id=args.port, port_type=args.port_type)
    elif _UART_PORT_TYPE == args.port_type:
        cfg['spi_bus'] = 4
        set_uart_rate_1M()
        open_port(port_id=_UART_PORT_ID, port_type=args.port_type, baudrate=_UART_BAUDRATE, timeout=_UART_TIMEOUT)

    assert isinstance(args.file, str), f'Unacceptable file name(<{args.file}>) type({type(args.file)}): Should be \'string\'!'

    if 'w' == args.mode:
        am_establish_connection()  # This command is mandatory for correct work and should be called before any other commands !!!
        system_setup_disable_calib_update_mode()
        upload_file_to_flash(args.file, args.addr, args.size, cfg)
        system_setup_enable_calib_update_mode()
        system_setup_enable_print_log_mode()
    elif 'r' == args.mode:
        am_establish_connection()  # This command is mandatory for correct work and should be called before any other commands !!!
        system_setup_disable_calib_update_mode()
        read_file_from_flash(args.file, args.addr, args.size, cfg)
        system_setup_enable_calib_update_mode()
        system_setup_enable_print_log_mode()

    close_port()
    log.info('Done')
