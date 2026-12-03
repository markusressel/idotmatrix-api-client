from datetime import datetime

from idotmatrix import protocol
from idotmatrix.protocol import Command, build_command
from idotmatrix.util.device_info import build_set_time_command
from tests import TestBase


class TestBuildCommand(TestBase):

    def test_length_is_the_length_of_the_message(self):
        self.assertEqual(bytearray([5, 0, 4, 128, 50]), build_command(protocol.BRIGHTNESS, 50))
        self.assertEqual(bytearray([4, 0, 3, 128]), build_command(protocol.RESET))

    def test_length_has_two_bytes(self):
        message = build_command(Command(5, 1), *[7] * 300)

        self.assertEqual(304, len(message))
        self.assertEqual((304 % 256, 304 // 256), (message[0], message[1]))

    def test_length_can_be_overridden(self):
        self.assertEqual(bytearray([9, 0, 3, 2, 1]), build_command(protocol.EFFECT, 1, length=9))

    def test_bytes_have_to_be_in_range(self):
        with self.assertRaises(ValueError):
            build_command(protocol.BRIGHTNESS, 256)

    def test_returns_a_bytearray(self):
        self.assertIsInstance(build_command(protocol.RESET), bytearray)


class TestCommands(TestBase):

    def test_build_set_time_command(self):
        when = datetime(2025, 1, 6, 13, 14, 15)
        command = build_set_time_command(when)
        self.assertEqual(bytearray([11, 0, 1, 128, 25, 1, 6, 1, 13, 14, 15]), command)
        self.assertEqual((command[2], command[3]), (protocol.SET_TIME.opcode, protocol.SET_TIME.subcommand))

    def test_commands_are_unique(self):
        commands = [value for name, value in vars(protocol).items() if isinstance(value, Command)]

        # the same pair would mean two names for one command, f.e. when copying a line
        self.assertEqual(len(commands), len(set(commands)))
