"""
transport.py
Base class with methods, also real and fake version for testing
"""
from .container import CasFile

class Transport:
    """
    Base methods for cassio w/ PCjr
    """
    capture_pin: int = 3
    send_pin: int = 4

    def keystrokes(self, payload):
        from ..pycjr import PCjrEmulator
        raise NotImplementedError

    
    def recieve(self, filename: str, mode: chr = 'A'):
        import pigpio
        """
        Sends keystrokes to the PCjr, then captures the output
        Input: filename
        Output:
            types 'SAVE "<filename>", <mode>\n'
            Listens to B02 until EOF, then returns edge timestamps
        """
        raise NotImplementedError


    def send(self, data: CasFile):
        """
        Sends keystrokes to the PCjr, then sends data
        Input: data - CasFile with data to load to PCjr
        Output:
            types 'LOAD "CAS1:"\n'
            sends data on A02
        """
        raise NotImplementedError


    def build_base_waves(self, idle_len) -> dict:
        """
        Builds the base waves for 0 and 1 bits
        Returns:
            A dict mapping {'0':wid_0, '1':wid_1}
        """
        raise NotImplementedError


    def generate_pulses(self, block, idle_len=500_000) -> int:
        """
        Builds a pigpio.wave:
            Pilot tone + sync bit
            <block>
            Footer
            Idle delay (optional)
        Returns:
            An int representing the wave id
        """
        raise NotImplementedError

class PigpioTransport(Transport):
        pass

class FakeTransport:
    def capture(self, filename: str, mode: chr = 'A', retval=None):
        return retval
    def send(self, data: CasFile, retval=None):
        return retval
