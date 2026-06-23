import time
import subprocess
import logging
import random

from lib.scrpt.format import sprintf_arr
from lib.am_crc import am_serial_compute_crc
from lib.am_serial_ports import open_port, close_port, cleanup_port_buffer, send_packet, recieve_packet
from lib.am_crc import CRC_32_SIZE

from lib.am_serial_ports import _UART_TIMEOUT, _UART_PORT_TYPE, _UART_PORT_ID, _UART_BAUDRATE_115K

from lib.am_const import TXN_LENGTH_STATUS_ERRROR_MASK, TXN_AM_STATUS_ERRROR_MASK, TXN_CMD_STATUS_ERRROR_MASK, TXN_CRC_STATUS_ERRROR_MASK
from lib.am_const import RTX_DATA_PACKET_MAX_LENGTH, FLASH_PAGE_SIZE, SETTINGS_FLASH_SIZE, CONFIG_FLASH_SIZE, FLASH_SECTOR_SIZE
from lib.am_const import RX_DATA_PACKET_HANDSHAKE_LENGTH, N_TX_BYTES, N_RX_BYTES, NOT_USED
from lib.am_const import AM_SERIAL_SYSTEM_STATUS_ERROR_MASK
from lib.am_const import Cmd as CMD


# logging.basicConfig(level=logging.DEBUG, format='%(asctime)s %(levelname)s : %(message)s : %(filename)s, %(lineno)d', datefmt='%Y/%m/%d %H:%M:%S')
log = logging.getLogger(__name__)


def sprintf_status_error(status, rx_packet):
    return f"""Handshake error: b{status:04b}. \
    Failed `feedback packet length`({TXN_LENGTH_STATUS_ERRROR_MASK:04b}) \
    / `returned first CMD byte`({TXN_CMD_STATUS_ERRROR_MASK:04b}) \
    / `returned AM status`({TXN_AM_STATUS_ERRROR_MASK:04b}) \
    / `crc`({TXN_CRC_STATUS_ERRROR_MASK:04b}). \
    : {sprintf_arr(rx_packet)}"""


def execute_txn(
        port_id,
        tx_packet=[],
        tx_packet_size=N_TX_BYTES - 1,
        rx_packet_size=N_RX_BYTES,
        tx_crc_size=8,
        rx_crc_size=8,
        no_rx_packet_size_check=False,
        no_rx_cmd_check=False,
        check_am_status=False,
        no_report_error=False,
        timeout=_UART_TIMEOUT):
    """
        Desc:
            execute complex AM transaction: write 'tx_packet_size' bytes then read 'rx_packet_size' bytes
            AM device returns just written 'command' in byte #0 of read data to check consistency
        Args:
            port_id: uart port, smth like /dev/ttyUSB0
            tx_packet: up to 'tx_packet_size' bytes of write data

        Ret:
            Read data:
                status - execution status
                rx_packet - 'rx_packet_size' read bytes
    """
    status = 0
    if tx_packet_size > 0:
        # checkin tx packet
        assert (len(tx_packet)) <= tx_packet_size
        for item in tx_packet:
            assert (0x00 <= item <= 0xFF)

        if (len(tx_packet) < tx_packet_size):
            tx_packet.extend((tx_packet_size - len(tx_packet)) * [NOT_USED])

        crc = am_serial_compute_crc(tx_packet, crc_size=tx_crc_size)
        crc = [crc & 0xFF, (crc >> 8) & 0xFF, (crc >> 16) & 0xFF, (crc >> 24) & 0xFF] if 32 == tx_crc_size else [crc]
        # log.debug('Start txn sending..')
        send_packet(port_id=port_id, packet=tx_packet)
        send_packet(port_id=port_id, packet=crc)
        # log.debug('Done')

    if rx_packet_size > 0:
        # log.debug('Start txn receiving')
        status, rx_packet = recieve_packet(
            port_id=port_id,
            timeout=timeout,
            n_byte=rx_packet_size,
            no_rx_packet_size_check=no_rx_packet_size_check,
            no_report_error=no_report_error)

        if no_rx_packet_size_check:
            log.debug(f'No rx packet size check')
            return 0, rx_packet
        elif 0 != status:
            return status, rx_packet

        # Check rx packet integrity
        if not no_rx_cmd_check:
            status = status if tx_packet[0] == rx_packet[0] else status | TXN_CMD_STATUS_ERRROR_MASK
            if 0 != status and not no_report_error:
                log.error(f'Rx packet cmd check status failed')

        if check_am_status and rx_packet_size > 1:
            status = status if 0 == (rx_packet[1] & AM_SERIAL_SYSTEM_STATUS_ERROR_MASK) else status | TXN_AM_STATUS_ERRROR_MASK
            if 0 != status and not no_report_error:
                log.error(f'AM status check failed !')

        # Check crc
        if 8 == rx_crc_size:
            if rx_packet_size > 1:
                status = status if am_serial_compute_crc(rx_packet, packet_size=len(rx_packet) - 1, crc_size=8) == rx_packet[-1] else status | TXN_CRC_STATUS_ERRROR_MASK
            else:
                status = status | TXN_CRC_STATUS_ERRROR_MASK
                if not no_report_error:
                    log.error(f"Not enough data in packet to compute crc-8: {rx_packet_size}")
        elif 32 == rx_crc_size:
            if rx_packet_size > 4:
                calc_crc = am_serial_compute_crc(rx_packet, packet_size=len(rx_packet) - 4, crc_size=32)
                rx_crc = (rx_packet[-1] << 24) + (rx_packet[-2] << 16) + (rx_packet[-3] << 8) + rx_packet[-4]
                if calc_crc != rx_crc:
                    status = status | TXN_CRC_STATUS_ERRROR_MASK
                    if not no_report_error:
                        log.error(f'rx crc: 0x{rx_crc:8x} != calculated crc: 0x{calc_crc:8x}')
            else:
                status = status | TXN_CRC_STATUS_ERRROR_MASK
                if not no_report_error:
                    log.error(f"Not enough data in packet to compute crc-32: {rx_packet_size}")
        elif 0 == rx_crc_size:
            log.debug('No crc check')

        log.debug(f'{status=:04b}')
        if not no_report_error:
            assert 0 == status, sprintf_status_error(status, rx_packet)

        return status, rx_packet
    else:
        log.debug(f'No rx packet receive')
        return 0, None


def send_data_packet(port_id, addr=0, data_packet=[]):
    """
        Desc: Send data packet up to 64MB to AM.
        Args:
            addr: DDR memory tmp buffer offset to store data packet to
            data_packet: data packet
        Ret: status
    """
    assert isinstance(data_packet, (list, tuple)), f'Wrong data packet type: {type(data_packet)}!'
    packet_size = len(data_packet)
    assert packet_size <= RTX_DATA_PACKET_MAX_LENGTH, f"Too large size of data packet: {packet_size}!"
    assert addr <= SETTINGS_FLASH_SIZE, f"Too large addr of data packet: {addr}!"
    log.debug(f'Send data packet of size: {packet_size}')

    status, _ = execute_txn(port_id=port_id,
                            tx_packet=[CMD.AM_SERIAL_CMD_WR_DATA_PACKET.value,
                                       packet_size & 0xFF, (packet_size >> 8) & 0xFF, (packet_size >> 16) & 0xFF, (packet_size >> 24) & 0xFF,
                                       addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF, (addr >> 24) & 0xFF])
    if 0 != status:
        return

    status, _ = execute_txn(port_id=port_id, tx_packet=data_packet, tx_packet_size=packet_size, tx_crc_size=32)
    # log.info('..Done')
    return status


def receive_data_packet(port_id, addr=0, size=RTX_DATA_PACKET_MAX_LENGTH):
    """
        Desc: Receive data packet up to 64MB to am.
        Args:
            addr: DDR memory tmp buffer offset to read data packet from
            size: size of data packet to receive
        Ret: status, read data packet_size
    """
    assert size <= RTX_DATA_PACKET_MAX_LENGTH, f"Too large size of data packet for receving: {size}!"
    assert addr <= SETTINGS_FLASH_SIZE, f"Too large addr of data packet: {addr}!"
    log.debug(f'Receive data packet of size: {size}')
    status, rx_packet = execute_txn(port_id=port_id,
                                    tx_packet=[CMD.AM_SERIAL_CMD_RD_DATA_PACKET.value,
                                               size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF, (size >> 24) & 0xFF,
                                               addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF, (addr >> 24) & 0xFF],
                                    rx_packet_size=RX_DATA_PACKET_HANDSHAKE_LENGTH + size + CRC_32_SIZE,
                                    rx_crc_size=32)

    log.debug(f'{sprintf_arr(rx_packet)}')
    log.debug('..Done')
    return status, rx_packet


def system_setup_disable_print_log_mode(port_id):
    log.info(f'Disable Print log to console')
    execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_DISABLE_PRINT_LOG_MODE.value], rx_packet_size=0)


def read_am_status(port_id, no_report_error=False):
    log.debug(f"'Read AM system status' flag")
    status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_RD_AM_STATUS.value], no_report_error=no_report_error)
    am_status = rx_packet[2] if 0 == status else None
    return status, am_status


def am_establish_connection(port_id, print_log_disable=True):
    """
        Desc:
            Establish a connection with 'am serial' device.
             - Disable logging to uart
             - Generate pause to let 'am serial' device perform a cleaning up of input uart buffers from trash bytes
             - Check the connection is established correctly.
             - If not - repeat the procedure.
            Have to be executed before any communication using uart to let 'am serial handshake' working.
            May take some time.
        Args:
        Ret: None
    """

    n_tries = 3
    try_idx = 0
    random.seed(int(time.time()) % 256)
    while n_tries > try_idx:
        log.info('Trying to establish connection..')
        if print_log_disable:
            system_setup_disable_print_log_mode(port_id)
            time.sleep(5)

        cleanup_port_buffer(port_id)
        status, _ = read_am_status(port_id=port_id, no_report_error=True)
        if 0 == status:
            log.info('Connection established.')
            break
        else:
            try_idx += 1
            if try_idx < n_tries:
                pause = random.randint(1, 7)
                log.warning(f'One more try #{try_idx} of {n_tries}. Wait for {pause} sec..')
                time.sleep(pause)
            else:
                log.error("Can't establish 'am serial' connection.")
                assert False


def flash_op(port_id, flash_type='Settings', flash_addr=0, size=RTX_DATA_PACKET_MAX_LENGTH, op='compute_crc'):
    """
        Desc: Write given number of bytes from DDR RAM to flash memory given address
        Args:
            flash_type: 0 - Settings flash, 1 - Config flash
            flash_addr: staring flash address to write
            size: number of bytes to write. Should be uploaded in advance.
            op: 'compute_crc', 'erase', 'program', 'copy'
        Ret: status
    """
    assert op in ['compute_crc', 'erase', 'program', 'copy'], f'Wrong op: {op} !'
    assert flash_type in ['Settings', 'Config'], f"Wrong flash type: {flash_type} !"
    assert 0 == (flash_addr % FLASH_PAGE_SIZE), f"Flash address: 0x{flash_addr:0X} should be multiple of flash page size: {FLASH_PAGE_SIZE} !"
    assert 0 == (size % FLASH_PAGE_SIZE), f"Size: 0x{size:0X} should be multiple of flash page size: {FLASH_PAGE_SIZE} !"
    if 'erase' == op:
        assert 0 == (flash_addr % FLASH_SECTOR_SIZE), f"Flash address: 0x{flash_addr:0X} for erase should be multiple of 64K !"
        assert 0 == (size % FLASH_SECTOR_SIZE), f"Erase size: 0x{size:0X} should be multiple of sector size: {FLASH_SECTOR_SIZE} !"
    assert size > 0, f'Too small size for work: {size}'

    max_size = SETTINGS_FLASH_SIZE if 'Settings' == flash_type else CONFIG_FLASH_SIZE
    assert flash_addr + size <= max_size, f"Too much data:{size} for flash type: {flash_type} addr: {flash_addr:08X}!"

    op_desc = {'compute_crc': 'Compute flash data CRC',
               'erase': 'Erase flash',
               'program': 'Program flash',
               'copy': 'Copy flash data to DDR. May be not supported!!!'}

    cmd = {'compute_crc': CMD.AM_SERIAL_CMD_RD_FLASH_CRC.value,
           'erase': CMD.AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE.value,
           'program': CMD.AM_SERIAL_CMD_WR_FLASH_PROGRAM.value,
           'copy': CMD.AM_SERIAL_CMD_WR_FLASH_COPY.value}

    log.info(f'{op_desc[op]}. Flash type: {flash_type}, addr: 0x{flash_addr:08X}, data size: {size}')

    flash_idx = 0 if 'Settings' == flash_type else 1
    status, rx_packet = execute_txn(port_id=port_id,
                                    tx_packet=[cmd[op], flash_idx,
                                               flash_addr & 0xFF, (flash_addr >> 8) & 0xFF, (flash_addr >> 16) & 0xFF, (flash_addr >> 24) & 0xFF,
                                               size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF, (size >> 24) & 0xFF],
                                    rx_packet_size=0, timeout=5)
    addr_i = flash_addr
    while addr_i < flash_addr + size:
        _, rx_packet = execute_txn(port_id=port_id, tx_packet=[cmd[op]], tx_packet_size=0, timeout=120)
        addr_i = rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
        progress = int(100 * (addr_i - flash_addr) / size)
        log.info(f'{progress}%..')
    log.info(f'..Done')

    _, rx_packet = execute_txn(port_id=port_id, tx_packet=[cmd[op]], tx_packet_size=0, timeout=10)

    if 'compute_crc' == op:
        if len(rx_packet) >= 7:
            return rx_packet[2] + (rx_packet[3] << 8) + (rx_packet[4] << 16) + (rx_packet[5] << 24)
        else:
            return None


def run_shell_cmd(cmd):
    log.debug(subprocess.run(
        cmd, shell=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, universal_newlines=True, close_fds=True).stdout)


if __name__ == "__main__":
    pass
    # run_shell_cmd('lsusb')
    # run_shell_cmd('i2cdetect -l')
    # run_shell_cmd('ls -la')
    open_port(port_id=_UART_PORT_ID, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_115K)
    close_port()
    log.debug("Bye")


# Not used for now

    # import matplotlib.pyplot as plt

    # def flash_bulk_erase(port_id, flash_type='Settings'):
    #     """
    #         Desc: Erase whole flash memory
    #         Args:
    #             flash_type: 0 - Settings flash, 1 - Config flash
    #         Ret: status
    #     """
    #     assert flash_type in ['Settings', 'Config'], f"Wrong flash type: {flash_type}!"
    #     log.debug(f'Bulk erase flash type: {flash_type}')

    #     flash_idx = 0 if 'Settings' == flash_type else 1
    #     status, rx_packet = execute_txn(port_id=port_id, tx_packet=[CMD.AM_SERIAL_CMD_WR_FLASH_SECTOR_ERASE.value, flash_idx])

    #     log.info('..Done')
    #     return status


    # def compare_fpga_vs_bba_temperature():

    #     fpga_temp, bba_temp = read_temp()

    #     N_RUNS = 15
    #     tm0 = util_get_time()['now']
    #     temp = {'fpga': [], 'bba': []}

    #     plt.ion()
    #     plt.grid()
    #     plt.ylabel('C')

    #     for i in range(N_RUNS):
    #         log.info(i)
    #         fpga_temp, bba_temp = read_temp()
    #         temp['fpga'].append(fpga_temp)
    #         temp['bba'].append(bba_temp)
    #         plt.plot(temp['fpga'])
    #         plt.plot(temp['bba'])
    #         plt.draw()
    #         plt.pause(1)

    #         if 0 == i % 10:
    #             tm1 = util_get_time()['now']
    #             path_mkdir('/tmp/compare_fpga_vs_bba_temperature')
    #             file_save(temp, f"/tmp/compare_fpga_vs_bba_temperature/temp_{tm0} {tm1 - tm0}.json", 'json')

    #     # send_sensor_stop_sequence()


    # def compare_two_ones(args):
    #     """Access AM device using 'am serial' protocol """

    #     args.port = '/dev/ttyUSB0'
    #     open_port(port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_115K, **args)
    #     am_establish_connection(print_log_disable=True)
    #     # system_setup_disable_calib_update_mode(no_am_status_check=True)
    #     log.info(f'Firmware version: {read_firmware_version(no_am_status_check=True)[1]}')
    #     read_temp()

    #     args.port = '/dev/ttyUSB1'
    #     open_port(port_id=args.port, port_type=_UART_PORT_TYPE, baudrate=_UART_BAUDRATE_115K, **args)
    #     am_establish_connection(print_log_disable=True)
    #     # system_setup_disable_calib_update_mode(no_am_status_check=True)
    #     log.info(f'Firmware version: {read_firmware_version(no_am_status_check=True)[1]}')
    #     read_temp()

    #     N_RUNS = 15
    #     tm0 = util_get_time()['now']
    #     temp = {'fpga_0': [], 'fpga_1': [], 'sensor_0': [], 'sensor_1': [], 'bba': []}

    #     plt.ion()
    #     plt.grid()
    #     plt.ylabel('C')

    #     for i in range(N_RUNS):
    #         log.info(i)
    #         read_temp()
    #         temp['fpga_0'].append(read_fpga_temperature(args.port))
    #         temp['sensor_0'].append(read_sensor_temperature(args.port))
    #         read_temp()
    #         temp['fpga_1'].append(read_fpga_temperature(no_am_status_check=True))
    #         temp['sensor_1'].append(read_sensor_temperature(no_am_status_check=True))
    #         plt.plot(temp['fpga_0'])
    #         plt.plot(temp['fpga_1'])
    #         plt.plot(temp['sensor_0'])
    #         plt.plot(temp['sensor_1'])
    #         plt.draw()
    #         plt.pause(1)

    #         if 0 == i % 10:
    #             tm1 = util_get_time()['now']
    #             path_mkdir('/tmp/compare_two_ones')
    #             file_save(temp, f"/tmp/compare_two_ones/temp_{tm0} {tm1 - tm0}.json", 'json')

    #     send_sensor_stop_sequence()
    #     # system_setup_enable_calib_update_mode()
    #     # system_setup_enable_print_log_mode()
    #     close_port()

    #     send_sensor_stop_sequence()
    #     # system_setup_enable_calib_update_mode(no_am_status_check=True)
    #     # system_setup_enable_print_log_mode(port_idx=1)
    #     close_port()
