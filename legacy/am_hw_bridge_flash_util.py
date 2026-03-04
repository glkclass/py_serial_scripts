#!/usr/bin python3

import logging
from enum import Enum
from am_serial_ports import send_packet, recieve_packet, am_serial_compute_crc_8bit, fprintf


# usb cdc port
_CDC_PORT_ID = '/dev/ttyACM0'
_CDC_PORT_TYPE = 'usb_cdc'

# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'
_UART_BAUDRATE = 1152000
_UART_TIMEOUT = 5


# Flash / bridge consts
BRIDGE_RETURN_PACKET_HEADER_SIZE = 3  # Number of packet heading bytes: ['header', 'bcmd', 'fcmd', ...]
BRIDGE_RETURN_PACKET_FOOTER_SIZE = 2  # Number of packet footer bytes: [..., 'crc', 'header']

BRIDGE_PACKET_SIZE = 8  # Size of tx packet
BridgePacketHeader = {0: 0x5A, 1: 0x5B}
BRIDGE_PACKET_CRC = 0x53  # no crc for now

SETTINGS_FLASH_SIZE = pow(2, 26)  # 2^26 Bytes = 64 MBytes = 512 Mbits. Our 'settings flash' size
CONFIG_FLASH_SIZE = pow(2, 22)  # 2^22 Bytes = 4 MBytes = 32 Mbits. Our 'config flash' size
FLASH24_SIZE = pow(2, 24)  # 2^24 Bytes = 16 MBytes = 128 Mbits. Max flash size using 24-bit addressing
FLASH32_SIZE = pow(2, 32)  # 2^32 Bytes = 4 GBytes = 32 Gbits. Max flash size using 32-bit addressing
FLASH_PAGE_SIZE = pow(2, 8)
FLASH_SECTOR_SIZE = pow(2, 16)
SIZEOF_KB = pow(2, 10)

RESPONSE_IDX = 3  # Index of start of response(byte[0]) in response packet

# Status reg flag offsets
WRITE_IN_PROGRESS_OFFS = 0
WRITE_ENABLE_OFFS = 1

DUMMY_CONST = 0


# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


class FPLen(Enum):
    """Class "FPLen" - 'Flash packet length in bytes' field. Width - 5 bits. Used only by hardware usb_cdc_bridge. And isn'nt used by Microblaze soft driver"""
    XXX = 0x0  # doesn't matter. Used in commands sent only to soft Microblaze driver just to mark them.
    L_1B = 0x1
    L_2B = 0x2
    L_3B = 0x3
    L_4B = 0x4
    L_5B = 0x5
    L_21B = 0x6
    L_256B = 0x1F


class Bcmd(Enum):
    """Class "Bcmd" - 'Bridge packet cmd' field. Width - 3 bits"""
    READ_BRIDGE_STATUS_REG_BCMD = 0x01
    EXECUTE_FLASH_WR_REG_BCMD = 0x2
    EXECUTE_FLASH_WR_MEM_BCMD = 0x3
    EXECUTE_FLASH_RD_REG_BCMD = 0x4
    EXECUTE_FLASH_RD_MEM_BCMD = 0x5


def get_bcmd(bcmd, fp_len):
    """Combine 'Bridge Cmd' (8 bits) from two fields:
    'bcmd' - (3 bits).
    'fp_len' -  5 bits. Define flash packet length including cmd, data-in/addr-in, data-out. See 'FPLen' enum"""
    assert isinstance(bcmd, int) and bcmd >= 0 and bcmd < 0x8, f'bcmd: {bcmd} should be int in range [0, 8)'
    assert isinstance(fp_len, int) and fp_len >= 0 and fp_len < 0x20, f'fp_len: {fp_len} should be int in range [0, 32)'
    return bcmd + (fp_len << 3)


Pcmd = {
    # 'READ_BRIDGE_STATUS_REG_BCMD':              {'fcmd': 0x00, 'bcmd': get_bcmd(Bcmd.READ_BRIDGE_STATUS_REG_BCMD.value, 0), 'response_len': 500},

    # 1-Byte flash commands
    'WRITE_ENABLE':                             {'fcmd': 0x06, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    'ENTER_4B_ADDRESS_MODE':                    {'fcmd': 0xB7, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    # 'RESET_ENABLE':                             {'fcmd': 0x66, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    # 'RELEASE_FROM_DEEP_POWER_DOWN':             {'fcmd': 0xAB, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    # 'WRITE_DISABLE':                            {'fcmd': 0x04, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    # 'EXIT_4B_ADDRESS_MODE':                     {'fcmd': 0xE9, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},

    # Erase flash commands
    'BULK_ERASE':                               {'fcmd': 0xC7, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_1B.value), 'response_len': 5},
    'SECTOR_64KB_ERASE_4B':                     {'fcmd': 0xDC, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_5B.value), 'response_len': 5},
    'SECTOR_64KB_ERASE':                        {'fcmd': 0xD8, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.XXX.value), 'response_len': 5},

    # Write flash reg commands
    # 'WRITE_STATUS_REGISTER':                    {'fcmd': 0x01, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_2B.value), 'response_len': 500},
    # 'WRITE_VOLATILE_CONFIGURATION_REGISTER':    {'fcmd': 0x81, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_REG_BCMD.value, FPLen.L_2B.value), 'response_len': 500},

    # Read flash reg commands
    'READ_STATUS_REGISTER':                     {'fcmd': 0x05, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_REG_BCMD.value, FPLen.L_2B.value), 'response_len': 6},
    'READ_FLAG_STATUS_REGISTER':                {'fcmd': 0x70, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_REG_BCMD.value, FPLen.L_2B.value), 'response_len': 6},
    # 'READ_NONVOLATILE_CONFIGURATION_REGISTER':  {'fcmd': 0xB5, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_REG_BCMD.value, FPLen.L_3B.value), 'response_len': 500},
    # 'READ_VOLATILE_CONFIGURATION_REGISTER':     {'fcmd': 0x85, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_REG_BCMD.value, FPLen.L_2B.value), 'response_len': 500},
    # 'READ_ID':                                  {'fcmd': 0x9E, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_REG_BCMD.value, FPLen.L_21B.value), 'response_len': 500},

    #Program flash mem
    'PAGE_PROGRAM_4B':                          {'fcmd': 0x12, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_MEM_BCMD.value, FPLen.L_256B.value), 'response_len': 5},
    'PAGE_QUAD_INPUT_FAST_PROGRAM_4B':          {'fcmd': 0x34, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_MEM_BCMD.value, FPLen.XXX.value), 'response_len': 5},
    'PAGE_PROGRAM':                             {'fcmd': 0x02, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_WR_MEM_BCMD.value, FPLen.XXX.value), 'response_len': 5},


    #Read flash mem
    'READ_4B':                                  {'fcmd': 0x13, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_MEM_BCMD.value, FPLen.L_256B.value), 'response_len': 261},
    'QUAD_OUTPUT_FAST_READ_4B':                 {'fcmd': 0x6C, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_MEM_BCMD.value, FPLen.XXX.value), 'response_len': 261},
    'QUAD_READ':                                {'fcmd': 0x6B, 'bcmd': get_bcmd(Bcmd.EXECUTE_FLASH_RD_MEM_BCMD.value, FPLen.XXX.value), 'response_len': 261}
}

ReadCmd = {32: {1: 'READ_4B', 4: 'QUAD_OUTPUT_FAST_READ_4B'}, 24: {1: None, 4: 'QUAD_READ'}}
EraseCmd = {32: 'SECTOR_64KB_ERASE_4B', 24: 'SECTOR_64KB_ERASE'}
ProgramCmd = {32: {1: 'PAGE_PROGRAM_4B', 4: 'PAGE_QUAD_INPUT_FAST_PROGRAM_4B'}, 24: {1: None, 4: 'PAGE_PROGRAM'}}


def get_flag(reg=0x00, offset=0):
    return (reg >> offset) & 1


def get_tx_packet(cmd, addr=None, cfg={}):
    """Assemble 8-byte packet to be sent to bridge"""
    assert cmd in Pcmd.keys(), f'Unsupported command: 0x{cmd:02X}'

    packet = [BridgePacketHeader[cfg['flash_idx']], Pcmd[cmd]['bcmd'], Pcmd[cmd]['fcmd']]
    # add 3- or 4-byte address
    if addr is not None:
        for i in range(int(cfg['flash_mode'] / 8)):
            packet.append((addr >> (cfg['flash_mode'] - 8)) & 0xFF)
            addr <<= 8
    packet.extend([DUMMY_CONST] * (BRIDGE_PACKET_SIZE - 1 - len(packet)))
    packet.append(am_serial_compute_crc_8bit(packet))

    assert BRIDGE_PACKET_SIZE == len(packet), f'Wrong packet size: {len(packet)}'
    for item in packet:
        assert (isinstance(item, int) and item >= 0 and item <= 0xFF), f'Wrong packet {packet} item {item}'
    return {'cmd': cmd, 'content': packet, 'response_len': Pcmd[cmd]['response_len']}


def send_txn(tx_packet, port_idx=0, no_response=False, no_check_error=False):
    """ Send packet to flash bridge and recieve response packet """
    # time.sleep(1)
    log.debug(f"Send cmd: ****{tx_packet['content'][2]:02X}***")
    send_packet(packet=tx_packet['content'], port_idx=port_idx)

    if not no_response:
        status, rx_packet = recieve_packet(tx_packet['response_len'], port_idx=port_idx, no_check_error=no_check_error)
        if len(rx_packet) > 0:
            status = status if rx_packet[0] == tx_packet['content'][0] and rx_packet[2] == tx_packet['content'][2] else status | 2
            status = status if am_serial_compute_crc_8bit(rx_packet, len(rx_packet) - 1) == rx_packet[-1] else status | 4
            if not no_check_error and 0 != status:
                log.error(f'Handshake error: 0x{status:01X}. Failed `feedback packet length`(0x1) / `returned first and third byte`(0x2) / `crc`(0x4). : {fprintf(rx_packet)}')
        return status, rx_packet


if __name__ == "__main__":
    log.info('Buy')
