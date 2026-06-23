#!/usr/bin python3

from serial import Serial
# from smbus2 import SMBus, i2c_msg
import logging

from lib.scrpt.format import to_hex


_opened_ports = {}

# uart port
_UART_PORT_ID = '/dev/ttyUSB0'
_UART_PORT_TYPE = 'uart'
_UART_BAUDRATE_115K = 115200
_UART_BAUDRATE_230K = 115200 * 2
_UART_BAUDRATE_460K = 115200 * 4
_UART_BAUDRATE_576K = 115200 * 5
_UART_BAUDRATE_806K = 115200 * 7
_UART_BAUDRATE_921K = 115200 * 8
_UART_TIMEOUT = 15

# usb cdc port
_CDC_PORT_ID = '/dev/ttyACM0'
_CDC_PORT_TYPE = 'cdc'


# Not used for now
# iic slave port
# _IIC_PORT_ID = '/dev/i2c-8'
# _IIC_PORT_TYPE = 'iic'
# _IIC_DEVICE_ADDR = 0x48

SUPPORTED_PORTS = (_UART_PORT_TYPE, _CDC_PORT_TYPE)
SUPPORTED_SERIAL_PORTS = (_UART_PORT_TYPE, _CDC_PORT_TYPE)

# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def get_serial_ports():
    return _opened_ports


def get_port(port_id):
    global _opened_ports
    assert port_id in _opened_ports, f'Seems no such opened port <{port_id}> in {_opened_ports}'
    return _opened_ports[port_id]


def open_port(port_id, port_type, baudrate=_UART_BAUDRATE_115K, timeout=_UART_TIMEOUT):
    global _opened_ports
    assert port_type in SUPPORTED_PORTS, 'Not supported port type!!!'

    if port_type in SUPPORTED_SERIAL_PORTS:
        try:
            port = Serial(port=port_id, baudrate=baudrate, timeout=timeout)
        except Exception as ex:
            log.error(ex)
            log.error(f'Smth wrong with this port: {port_id}. Do not forget to grant access permissions: <sudo chmod 666 {port_id}>')
            return None
        if port.is_open:
            log.info(f'Port "{port.name}" is already opened')
        else:
            port.open()
            assert port.is_open, f'Can`t open port {port.name}!'
            log.info(f'Port "{port.name}, baudrate: {port.baudrate}" is opened')
        port.reset_input_buffer()
        port.reset_output_buffer()
        _opened_ports[port_id] = {'type': port_type, 'handle': port, 'id': port_id}
        return port
    else:
        assert False, f"Unsupported {port['type']} !!!"


def close_port(port_id):
    port = get_port(port_id)
    if port['handle'].is_open:
        port['handle'].close()
        log.info(f"Port: <{port_id}>  is closed")
    else:
        log.info(f"Port: <{port_id}>is already closed")
    del _opened_ports[port_id]


def cleanup_port_buffer(port_id):
    port = get_port(port_id)
    if port['handle'].in_waiting > 0:
        log.info(f"Cleanup buffer: {port['handle'].in_waiting} bytes")
        port['handle'].read(port['handle'].in_waiting)


def set_port_baudrate(port_id, baudrate):
    port = get_port(port_id)
    assert isinstance(baudrate, (int)), f"Wrong baudrate {baudrate}. Should have an <int> type !!!"
    # assert baudrate in port['handle'].BAUDRATES, f"Not supported baudrate {baudrate}. Options: {port['handle'].BAUDRATES}."
    log.info(f"Set baudrate: {baudrate} for port: {port['handle'].name}")
    port['handle'].baudrate = baudrate


def send_packet(port_id, packet):
    port = get_port(port_id)
    log.debug(f"Send packet: {to_hex(packet)} of length {len(packet)}")
    packet = bytes(packet)
    port['handle'].write(packet)


def recieve_packet(port_id, n_byte, timeout=_UART_TIMEOUT, no_rx_packet_size_check=False, no_report_error=False):
    port = get_port(port_id)
    assert isinstance(n_byte, int)
    port['handle'].timeout = timeout
    rd_packet = port['handle'].read(n_byte)
    assert isinstance(rd_packet, bytes), f"Wrong response type: {type(rd_packet)}"
    rd_packet = [item for item in rd_packet]

    if not no_rx_packet_size_check and len(rd_packet) != n_byte:
        status = 1
        if not no_report_error:
            log.error(f'Rx packet size mismatch: {n_byte} vs {len(rd_packet)} for {to_hex(rd_packet)} !')
    else:
        status = 0

    log.debug(f"Recieved packet: {to_hex(rd_packet)} of length: {len(rd_packet)}")
    return status, rd_packet


if __name__ == "__main__":
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE)
    close_port(_UART_PORT_ID)
    log.debug('Bye')
