config_file=bin/oct640_cu_$1.bin
port=/dev/$2
python3 am_serial_fc.py -ft Config -p $port -f $config_file

