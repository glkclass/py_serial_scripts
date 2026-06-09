#!/bin/bash

# Run upload_config.sh exanmple:
# ./upload_config.sh bin/oct640_cu_top_0_10_0.bin /dev/ttyUSB0

python3 am_serial_fc.py --flash_type Config --file $1 --port $2

