#!/usr/bin python3

from serial import Serial
# from smbus2 import SMBus, i2c_msg
import logging

from lib.am_format import to_hex


_ports = {}

# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'
_UART_BAUDRATE = 115200
_UART_TIMEOUT = 15

# usb cdc port
_CDC_PORT_ID = '/dev/ttyACM0'
_CDC_PORT_TYPE = 'cdc'


# Not used for now
# iic slave port
# _IIC_PORT_ID = '/dev/i2c-8'
# _IIC_PORT_TYPE = 'iic'
# _IIC_DEVICE_ADDR = 0x48

# Supported port types
_PORTS_SUPPORTED = (_UART_PORT_TYPE, _CDC_PORT_TYPE)

CRC_32_SIZE = 4
CRC_8_SIZE = 1


# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def get_serial_ports():
    return _ports


def open_port(port_id, port_type, port_idx=0, **args):
    log.info(f'Open port idx:{port_idx}')
    assert open(port_id=port_id, port_type=port_type, port_idx=port_idx, **args) is not None, f'Can`t open {port_type} port {port_id}'
    log.info(f'Port idx {port_idx}: {_ports[port_idx]}')


def close_port(port_idx=0):
    log.info(f'Close port idx:{port_idx}')
    close(port_idx=port_idx)


def open(port_id, port_type, port_idx=0, **args):
    global _ports
    assert port_type in _PORTS_SUPPORTED, 'Not supported port type!!!'

    if port_type in (_UART_PORT_TYPE, _CDC_PORT_TYPE):
        try:
            port = Serial(port=port_id, **args)
        except Exception as ex:
            log.error(ex)
            log.error(f'Smth wrong with this port: {port_id}. Do not forget to grant access permissions: sudo chmod 666 {port_id}')
            return None
        if port.is_open:
            log.info(f'Port "{port.name}" is already opened')
        else:
            port.open()
            assert port.is_open, f'Can`t open port {port.name}!'
            baudrate = args.get('baudrate', 'default')
            log.info(f'Port "{port.name}, baudrate: {baudrate}" is opened')
        port.reset_input_buffer()
        port.reset_output_buffer()
        _ports[port_idx] = {'type': port_type, 'handle': port, 'id': port_id}
        return port
    # Not used for now
    # elif _IIC_PORT_TYPE == port_type:
    #     try:
    #         port = SMBus(port_id)
    #     except Exception as ex:
    #         log.error(ex)
    #         log.error(f'Cant open iic port: {port_id}.')
    #         return None
    #     log.debug(f'IIC port "{port_id}" is opened')
    #     iic_device_addr = args.get('iic_device_addr', _IIC_DEVICE_ADDR)
    #     _ports[port_idx] = {'type': port_type, 'handle': port, 'id': port_id, 'iic_device_addr': iic_device_addr}
    #     return port


def close(port_idx=0):
    global _ports
    port = _ports.get(port_idx, {'handle': None})
    assert isinstance(port['handle'], (Serial)), f'Seems no opened serial port with index {port_idx} in {_ports}'
    if port['type'] in (_UART_PORT_TYPE, _CDC_PORT_TYPE):
        name = port['handle'].name
        if port['handle'].isOpen():
            port['handle'].close()
            log.debug(f'Port idx: "{port_idx}" name : "{name}" is closed')
        else:
            log.debug(f'Port idx: "{port_idx}" name : "{name}" is already closed')
    # Not used for now
    # elif _IIC_PORT_TYPE == port['type']:
    #     port['handle'].close()
    #     log.debug(f"IIC port '{port['id']}' is closed")
    del _ports[port_idx]


def cleanup_port_buffer(port_idx=0):
    global _ports
    port = _ports.get(port_idx, {'handle': None})
    assert isinstance(port['handle'], (Serial)), f'Seems no opened serial port with index {port_idx} in {_ports}'
    log.debug(f'Cleanup port idx:{port_idx} input buffer')
    if port['handle'].in_waiting > 0:
        log.info(f"Cleanup buffer: {port['handle'].in_waiting} bytes")
        port['handle'].read(port['handle'].in_waiting)



def send_packet(packet, port_idx=0, **args):
    global _ports
    port = _ports.get(port_idx, {'handle': None})
    assert isinstance(port['handle'], (Serial)), f'Seems no opened serial port with such index: {port_idx} in {_ports}'
    foo = bytes(packet)
    log.debug(f"Send packet: {to_hex(packet)} of length {len(packet)}")
    if port['type'] in (_UART_PORT_TYPE, _CDC_PORT_TYPE):
        port['handle'].write(foo)
    # Not used for now
    # elif _IIC_PORT_TYPE == port['type']:
    #     assert False, f'{_IIC_PORT_TYPE} Not supported!!!'
    else:
        assert False, f"Unrecognized {port['type']} !!!"


def recieve_packet(n_byte, port_idx=0, timeout=_UART_TIMEOUT, no_rx_packet_size_check=False):
    global _ports
    port = _ports.get(port_idx, {'handle': None})
    assert isinstance(port['handle'], (Serial)), f'Seems no opened serial port with such index: {port_idx}'
    assert isinstance(n_byte, int)
    if port['type'] in (_UART_PORT_TYPE, _CDC_PORT_TYPE):
        port['handle'].timeout = timeout
        # log.debug(f'timeout: {timeout}')
        foo = port['handle'].read(n_byte)
    assert isinstance(foo, bytes), f"Wrong response type: {type(foo)}"
    packet = [item for item in foo]

    if not no_rx_packet_size_check and len(packet) != n_byte:
        log.error(f'Rx packet size mismatch: {n_byte} vs {len(packet)} for {to_hex(packet)} !')
        status = 1
    else:
        status = 0

    log.debug(f"Recieved packet: {to_hex(packet)} of length: {len(packet)}")
    # log.debug(f"Recieved char packet: '{to_string(packet)}' of length: {len(packet)}")
    return status, packet


if __name__ == "__main__":
    open(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE)
    close()
    log.debug('Bye')


# Not used for now

# def set_iic_device_addr(iic_device_addr, port_idx=0):
#     port = _ports.get(port_idx, {'handle': None})
#     assert isinstance(port['handle'], SMBus), f'Seems no opened iic port with index {port_idx} in {_ports}'
#     port['iic_device_addr'] = iic_device_addr


# def send_recieve_packet(tx_packet, n_rx_bytes, port_idx=0, **args):
#     """
#         Desc:
#             send complex IIC transaction: 'write n bytes' then 'read m bytes'
#         Args:
#             tx_packet: packet to send
#             n_rx_bytes: num of bytes to recieve
#             port_idx: Port index
#             args[iic_device_addr]: IIC device address. If omitted a default value is used.
#         Ret:
#             Read data: `n_rx_bytes` bytes
#     """
#     port = _ports.get(port_idx, {'type': None})
#     assert port['type'] == _IIC_PORT_TYPE, f"Wrong port type: {port['type']}. Only iic ports support such transaction type!"
#     assert isinstance(port['handle'], SMBus), f'Seems no opened iic port with such index: {port_idx}'
#     assert isinstance(tx_packet, (list, tuple))
#     assert len(tx_packet) > 0, f'Empty packet to send: {tx_packet} !'
#     assert n_rx_bytes > 0, f'Wrong rx_packet size: {n_rx_bytes} !'

#     iic_device_addr = args.get('iic_device_addr', port['iic_device_addr'])
#     write_msg = i2c_msg.write(iic_device_addr, tx_packet)
#     read_msg = i2c_msg.read(iic_device_addr, n_rx_bytes)

#     log.debug(f"Send packet: {to_hex([val for val in write_msg])}")
#     port['handle'].i2c_rdwr(write_msg, read_msg)
#     read_data = [val for val in read_msg]
#     log.debug(f"Recieved packet: {to_hex(read_data)} of length: {len(read_data)}")
#     return read_data
