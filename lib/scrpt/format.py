#!/usr/bin python3

from functools import reduce
import logging


# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def to_string(packet):
    assert isinstance(packet, (list, tuple))
    packet = [f"{chr(item)}" for item in packet]
    return reduce(lambda x, y: x + y, packet, '')


def to_hex(packet):
    assert isinstance(packet, (list, tuple))
    return[f"0x{item:02X}" for item in packet]


def to_bin(packet):
    assert isinstance(packet, (list, tuple))
    return[f"b{item:08b}" for item in packet]


def sprintf_arr(arr, spec='02X', lf=0):
    assert isinstance(arr, (list, tuple))
    foo = '\n' if lf > 0 else ''
    for i in range(len(arr)):
        foo += f"{arr[i]:{spec}} "
        if lf > 0:
            foo += "\n" if lf - 1 == i % lf else ''
    return foo


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
    packet = [1, 2, 3, 10, 20, 30, 400]
    log.info(to_string(packet))
    log.info(to_hex(packet))
    log.info(to_bin(packet))

    log.info('Buy')
