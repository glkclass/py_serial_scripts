# Copyright    LLC Oko Camera, 2023
# Description: 
#     This package is designed to collect specific device related fuctions.
# Designed by : Viktoriia Moskalets


def gen_SPIcomm(addr, value):
    return hex(addr) + hex(value)[2:].zfill(3)

def convert_fpgaTemp_EUtoC(fpgaTempEU):
    # average 16 samples from XADC
    #avergeFpgaTempEU = fpgaTempEU / 16.0
    # fpgaTemp = ((fpgaTempEU * 503.975)/4096.0) - 273.15
    fpgaTemp = ((fpgaTempEU * 503.975)/65536) - 273.15
    return fpgaTemp

def convert_sensorVtemp_EUtoV(sensorVtempEU):
    # voltage conversion factor due to resistors resistance 
    coef = (2.2 + 3.6) / 2.2
    sensorVtempVolts = (sensorVtempEU / 65536.0) * coef
    # sensorVtempVolts = (sensorVtempEU / 4096.0) * coef
    return sensorVtempVolts
        
def convert_sensorVtemp_VtoC(sensorVtempV, proxyBoard=""):
    """
    Converts temperature value VTemp from Phisical Units (V) in degrees Celsius °C
    in accordance with Proxy Board Datasheet
    """
    if proxyBoard=="K613-D":
        temp = (-188.65 * sensorVtempV) + 413.1
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        temp = (-207.9 * sensorVtempV) + 478.17
    else:
        raise ValueError("[Error] Incorrect proxy board name to get VTemp")
    return temp

def limiter(value, lowLimit, highLimit, proxyBoard="", mark=""):
    """
    Limits an input value in the range [lowLimit,highLimit]
    """
    if lowLimit > highLimit:
        raise BaseException('\n[Error] Limiter function failed: lowLimit > highLimit\n')
    if value < lowLimit : 
        limitedValue = lowLimit
        print("Parameter LOW limit {0} {1} detected for proxy {2}".format(limitedValue,mark,proxyBoard))
    elif value > highLimit : 
        limitedValue = highLimit
        print("Parameter HIGH limit {0} {1} detected for proxy {2}".format(limitedValue,mark,proxyBoard))
    else: limitedValue = value
    return limitedValue

def convert_GSK_volts_to_eu(gskV, proxyBoard=""):
    """
    Converts value of GSK parameter from Phisical Units (V) to Engineering Units (EU)
    in accordance with Proxy Board Datasheet
    """
    mark = "V GSK"
    if proxyBoard=="K613-D":
        gskV = limiter(gskV, 1.78, 3.0, proxyBoard, mark)
        eu = round(((gskV - 1.6321) * 4 ) / 0.0014)
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        gskV = limiter(gskV, 1.7, 3.5, proxyBoard, mark)
        eu = round((gskV - 1.6) / 0.000464 )
    else:
        raise ValueError("[Error] Incorrect proxy board name to get GSK Engineering Units")
    return eu

def convert_GSK_eu_to_volts(gskEU, proxyBoard=""):
    """
    Converts value of GSK parameter from Engineering Units (EU) to Phisical Units (V)
    in accordance with Proxy Board Datasheet
    """
    mark = "EU GSK"
    if proxyBoard=="K613-D":
        gskEUlimited = limiter(gskEU, 423, 3908, proxyBoard, mark) 
        volts = round((gskEUlimited * 0.00035) + 1.6321, 4)                    
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        gskEUlimited = limiter(gskEU, 216, 4095, proxyBoard, mark)
        volts = round((gskEUlimited * 0.000464) + 1.6, 4)
    else:
        raise ValueError("[Error] Incorrect proxy board name to get GSK Volts")
    return volts

def convert_GFID_volts_to_eu(gfidV, proxyBoard=""):
    """
    Converts value of GFID parameter from Phisical Units (V) to Engineering Units (EU)
    in accordance with Proxy Board Datasheet
    """
    mark = "V GFID"
    if proxyBoard=="K613-D":
        gfidV = limiter(gfidV, 1.0, 3.25, proxyBoard, mark)
        eu = round(((gfidV - 0.7806) * 16 ) / 0.011)
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        gfidV = limiter(gfidV, 1.0, 2.9, proxyBoard, mark)
        eu = round((gfidV - 1.0) / 0.000513)
    else:
        raise ValueError("[Error] Incorrect proxy board name to get GFID Engineering Units")
    return eu

def convert_GFID_eu_to_volts(gfidEU, proxyBoard=""):
    """
    Converts value of GFID parameter from Engineering Units (EU) to Phisical Units (V)
    in accordance with Proxy Board Datasheet
    """
    mark = "EU GFID"
    if proxyBoard=="K613-D":
        gfidEUlimited = limiter(gfidEU, 319, 3592, proxyBoard, mark)
        volts = round((gfidEUlimited * 0.0006875) + 0.7806, 4)
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        gfidEUlimited = limiter(gfidEU, 0, 3704, proxyBoard, mark)
        volts = round((gfidEUlimited * 0.000513) + 1.0, 4)
    else:
        raise ValueError("[Error] Incorrect proxy board name to get GFID Engineering Units")
    return volts

def convert_TINT_us_to_eu(tint_us, proxyBoard=""):
    """
    Converts value of TINT parameter from Phisical Units (us) to Engineering Units (EU)
    in accordance with Proxy Board Datasheet
    """
    mark = "EU TINT"
    if proxyBoard=="K613-D":
        pixelClockFreqMHz = 19.2
        eu = round(tint_us * pixelClockFreqMHz)
        eu = limiter(eu, 1, 2000, proxyBoard, mark)
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        #TODO # for format verstion 4.1 = 9.545 (in acc to proxy Datasheet)
        pixelClockFreqMHz = 9.6
        eu = round(tint_us * pixelClockFreqMHz)
        eu = limiter(eu, 1, 2000, proxyBoard, mark)
    else:
        raise ValueError("[Error] Incorrect proxy board name to get TINT Engineering Units")
    return eu

def convert_TINT_eu_to_us(tintEU, proxyBoard=""):
    """
    Converts value of TINT parameter from Engineering Units (EU) to Phisical Units (us) 
    in accordance with Proxy Board Datasheet
    """
    mark = "us TINT"
    if proxyBoard=="K613-D":
        pixelClockFreqMHz = 19.2
        us = round(tintEU / pixelClockFreqMHz, 3)
        us = limiter(us, pixelClockFreqMHz, 220.29, proxyBoard, mark)
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        #TODO # for format verstion 4.1 = 9.545 (in acc to proxy Datasheet)
        pixelClockFreqMHz = 9.6
        us = round(tintEU / pixelClockFreqMHz, 3)
        us = limiter(us, pixelClockFreqMHz, 220.29, proxyBoard, mark)
    else:
        raise ValueError("[Error] Incorrect proxy board name to get TINT Engineering Units")
    return us

def convert_VtempBlind_EUtoC(vtempBlEU,proxyBoard="",V=True,C=True):
    """
    Converts temperature value VtempBlind from Engineering Units (EU) 
    to Volts and degrees Celsius °C in accordance with Proxy Board Datasheet
    """
    if proxyBoard=="K613-D":
        raise ValueError("[Error] Sory, you need to add formula in code to convert VtempBlind!!! on K613-D")
    elif proxyBoard=="K618-I+" or proxyBoard=="K618-I(+)" or proxyBoard=="K618":
        #vtempBlindCvolts = 0.00014391 * round(vtempBlEU) + 0.5
        vtempBlindCvolts = 0.0001465 * round(vtempBlEU) + 0.5
        vtempBlindC = -207.9 * vtempBlindCvolts + 478.17
    else:
        raise ValueError("[Error] Incorrect proxy board name to get VTemp")
    
    if V and C:
        return vtempBlindCvolts, vtempBlindC
    elif V:
        return vtempBlindCvolts
    elif C:
        return vtempBlindC
    else:
        return None
        
def read_BBtemp_from_file(filePath):
    bbTempBuffer = open(filePath, 'r')
    BBcurrentTemp = float(bbTempBuffer.readline().strip())
    bbTempBuffer.close()
    return BBcurrentTemp