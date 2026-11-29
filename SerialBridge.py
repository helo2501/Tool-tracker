try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None
    list_ports = None


class SerialBridge:
    """
    Two-way framed text packet bridge over USB Serial between Python and Arduino.
    Packet wire format (9600 baud, ASCII):
        Arduino -> Python:  <STATUS:READY>  |  <CARD:A1B2C3D4>
        Python -> Arduino:  <RESULT:Granted:Alice>  |  <INFO:Card Captured:ID A1B2C3D4>
    """

    ARDUINO_KEYWORDS = ("arduino", "ch340", "usb serial", "usb-serial", "ttyacm", "ttyusb")
    ARDUINO_VIDS = (0x2341, 0x2A03, 0x1A86, 0x0403, 0x10C4)

    def __init__(self, port=None, baudRate=9600):
        self.__requestedPort = port
        self.__port = None
        self.__baudRate = baudRate
        self.__serial = None
        self.__buffer = ""
        self.__lastError = ""
        self.connect(port)

    def getPort(self):
        return self.__port

    def getLastError(self):
        return self.__lastError

    def isConnected(self):
        return self.__serial is not None and self.__serial.is_open

    def detectPort(self):
        if list_ports is None:
            self.__lastError = "pyserial not installed (run: pip install pyserial)"
            return None

        ports = list(list_ports.comports())
        if not ports:
            self.__lastError = "No USB serial ports detected"
            return None

        for p in ports:
            desc = f"{p.description or ''} {p.manufacturer or ''} {p.device or ''}".lower()
            if p.vid in self.ARDUINO_VIDS or any(k in desc for k in self.ARDUINO_KEYWORDS):
                return p.device

        if len(ports) == 1:
            return ports[0].device

        self.__lastError = "Multiple serial ports found; set ARDUINO_PORT manually"
        return None

    def connect(self, port=None):
        self.close()

        if serial is None:
            self.__lastError = "pyserial not installed (run: pip install pyserial)"
            return False

        targetPort = port or self.__requestedPort or self.detectPort()
        if not targetPort:
            return False

        try:
            self.__serial = serial.Serial(targetPort, self.__baudRate, timeout=0, write_timeout=0.5)
            self.__port = targetPort
            self.__buffer = ""
            self.__lastError = ""
            return True
        except Exception as exc:
            self.__serial = None
            self.__port = None
            self.__lastError = str(exc)
            return False

    def close(self):
        if self.__serial is not None:
            try:
                self.__serial.close()
            except Exception:
                pass
        self.__serial = None
        self.__port = None
        self.__buffer = ""

    def __cleanField(self, value):
        text = "" if value is None else str(value)
        for ch in ("<", ">", ":", "\r", "\n"):
            text = text.replace(ch, " ")
        return text.strip()

    def encodePacket(self, packetType, *fields):
        parts = [self.__cleanField(packetType)]
        for field in fields:
            parts.append(self.__cleanField(field))
        return "<" + ":".join(parts) + ">\n"

    def parsePacket(self, frameContent):
        content = frameContent.strip()
        if not content:
            return None
        parts = content.split(":")
        return {
            "Type": parts[0].strip(),
            "Fields": [p.strip() for p in parts[1:]],
        }

    def pollPackets(self):
        if not self.isConnected():
            return []

        packets = []
        try:
            waiting = self.__serial.in_waiting
            if waiting > 0:
                rawBytes = self.__serial.read(waiting)
                self.__buffer += rawBytes.decode("utf-8", errors="ignore")
        except Exception as exc:
            self.__lastError = str(exc)
            self.close()
            return []

        if len(self.__buffer) > 1024 and "<" not in self.__buffer:
            self.__buffer = ""

        while True:
            start = self.__buffer.find("<")
            if start == -1:
                self.__buffer = ""
                break

            if start > 0:
                self.__buffer = self.__buffer[start:]

            end = self.__buffer.find(">")
            if end == -1:
                if len(self.__buffer) > 256:
                    self.__buffer = ""
                break

            frame = self.__buffer[1:end]
            self.__buffer = self.__buffer[end + 1:]

            parsed = self.parsePacket(frame)
            if parsed is not None:
                packets.append(parsed)

        return packets

    def sendPacket(self, packetType, *fields):
        if not self.isConnected():
            return False
        raw = self.encodePacket(packetType, *fields)
        try:
            self.__serial.write(raw.encode("ascii", errors="replace"))
            return True
        except Exception as exc:
            self.__lastError = str(exc)
            self.close()
            return False

    def sendResult(self, result, detail=""):
        return self.sendPacket("RESULT", result, str(detail)[:16])

    def sendInfo(self, line1, line2=""):
        return self.sendPacket("INFO", str(line1)[:16], str(line2)[:16])
