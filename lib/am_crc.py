#!/usr/bin python3

import logging


CRC_32_SIZE = 4
CRC_8_SIZE = 1
CRC_COMPUTE_CHUNK = int(32)
CRC_8_POLY = 0x07           # Polynomial = x^8 + x^2 + x + 1. ITU-T I.432.1 (02/99).
CRC_32_POLY = 0x04C11DB7    # ISO/IEC/IEEE 802-3 (Ethernet)


# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def am_serial_compute_crc(packet, packet_size=0, crc_size=8, verbose=False):
    packet_length = len(packet) if 0 == packet_size else packet_size
    step = packet_length / 64
    step_i = 0
    left = 0
    right = left + CRC_COMPUTE_CHUNK if CRC_COMPUTE_CHUNK < packet_length else packet_length
    if (8 == crc_size):
        crc = 0xFF
        while left < packet_length:
            crc = am_serial_compute_crc_8(packet[left:right], crc_init=crc)
            left = right
            right = left + CRC_COMPUTE_CHUNK if left + CRC_COMPUTE_CHUNK < packet_length else packet_length
            step_i += CRC_COMPUTE_CHUNK
            if step_i >= step:
                step_i = 0
                if verbose:
                    log.info(f'{int(100 * left / packet_length)}%..')
    elif (32 == crc_size):
        crc = 0xFFFF_FFFF
        while left < packet_length:
            crc = am_serial_compute_crc_32(packet[left:right], crc_init=crc)
            left = right
            right = left + CRC_COMPUTE_CHUNK if left + CRC_COMPUTE_CHUNK < packet_length else packet_length
            step_i += CRC_COMPUTE_CHUNK
            if step_i >= step:
                step_i = 0
                if verbose:
                    log.info(f'{int(100 * left / packet_length)}%..')
    else:
        assert(f'Wrong crc size: {crc_size} !')

    if verbose:
        log.info(f'..Done')
    # log.debug(f'CRC: 0x{crc:X}')
    return crc


def am_serial_compute_crc_8(packet, crc_init=0xFF):
    crc = crc_init
    for item in packet:
        crc ^= item
        for i in range(8):
            if 0x80 == (crc & 0x80):
                crc = (crc << 1) ^ CRC_8_POLY
            else:
                crc <<= 1
    return crc & 0xFF


def am_serial_compute_crc_32(packet, crc_init=0xFFFF_FFFF):
    crc = crc_init
    for item in packet:
        crc ^= (item << 24)
        for i in range(8):
            if 0x8000_0000 == (crc & 0x8000_0000):
                crc = (crc << 1) ^ CRC_32_POLY
            else:
                crc <<= 1
    return crc & 0xFFFF_FFFF


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
    packet = [1, 2, 3, 4]
    crc = am_serial_compute_crc(packet, 0, 32)
    log.info(f'0x{crc:08X}')
    log.info('Buy')
