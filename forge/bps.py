"""BPS export and import, with optional source copying for expanded images."""

import struct
import zlib

from .project import ForgeError
from .rom import MAX_ROM


def number(value):
    output = bytearray()
    while value >= 128:
        output.append(value & 127)
        value = (value >> 7) - 1
    output.append(128 | value)
    return output


def crc(data):
    return zlib.crc32(data)


def create(source, target, *, append_from=None):
    if append_from is not None and (
            type(append_from) is not int or append_from < 0 or
            append_from + max(0, len(target) - len(source)) > len(source)):
        raise ForgeError('The copied extension must fit within the source image.')
    patch = bytearray(b'BPS1') + number(len(source)) + number(len(target)) + number(0)
    end = len(target) if append_from is None else min(len(target), len(source))
    position = 0
    while position < end:
        start = position
        same = position < len(source) and source[position] == target[position]
        position += 1
        while position < end and (position < len(source) and source[position] == target[position]) == same:
            position += 1
        patch.extend(number(((position - start - 1) << 2) | int(not same)))
        if not same:
            patch.extend(target[start:position])
    if append_from is not None and position < len(target):
        patch.extend(copy_extension(source, target, append_from, position))
    patch.extend(struct.pack('<II', crc(source), crc(target)))
    patch.extend(struct.pack('<I', crc(patch)))
    return bytes(patch)


def copy_extension(source, target, source_start, target_start):
    """Encode a suffix derived from a known contiguous part of the source."""
    output = bytearray()
    source_cursor = 0
    reference = source[source_start:source_start + len(target) - target_start]
    suffix = target[target_start:]
    start = 0
    while start < len(suffix):
        same = suffix[start] == reference[start]
        end = start + 1
        while end < len(suffix) and (suffix[end] == reference[end]) == same:
            end += 1
        length = end - start
        if same and length >= 4:
            offset = source_start + start
            distance = offset - source_cursor
            output.extend(number(((length - 1) << 2) | 2))
            output.extend(number((abs(distance) << 1) | int(distance < 0)))
            source_cursor = offset + length
        else:
            output.extend(number(((length - 1) << 2) | 1))
            output.extend(suffix[start:end])
        start = end
    return output


class Reader:
    def __init__(self, payload):
        self.payload = payload
        self.position = 4

    def take(self, length):
        end = self.position + length
        if end > len(self.payload):
            raise ForgeError('BPS action stream is truncated.')
        chunk = self.payload[self.position:end]
        self.position = end
        return chunk

    def number(self):
        value, shift = 0, 1
        for _ in range(8):
            byte = self.take(1)[0]
            value += (byte & 127) * shift
            if byte & 128:
                return value
            shift <<= 7
            value += shift
        raise ForgeError('BPS integer is too large.')


def apply(source, patch):
    if len(patch) < 19 or not patch.startswith(b'BPS1'):
        raise ForgeError('Expected a BPS1 patch.')
    source_crc, target_crc, patch_crc = struct.unpack('<III', patch[-12:])
    if crc(patch[:-4]) != patch_crc:
        raise ForgeError('BPS patch checksum mismatch.')
    if crc(source) != source_crc:
        raise ForgeError('BPS source checksum mismatch. Use the expected base ROM.')
    reader = Reader(patch[:-12])
    if reader.number() != len(source):
        raise ForgeError('BPS source size mismatch.')
    target_size = reader.number()
    if target_size > MAX_ROM:
        raise ForgeError('BPS target exceeds the 8 MiB ROM limit.')
    reader.take(reader.number())
    result = bytearray()
    source_copy, target_copy = 0, 0
    while len(result) < target_size:
        instruction = reader.number()
        kind, length = instruction & 3, (instruction >> 2) + 1
        if len(result) + length > target_size:
            raise ForgeError('BPS action exceeds the target size.')
        if kind == 0:
            end = len(result) + length
            if end > len(source):
                raise ForgeError('BPS action reads outside the source.')
            result.extend(source[len(result):end])
        elif kind == 1:
            result.extend(reader.take(length))
        else:
            encoded = reader.number()
            distance = (encoded >> 1) * (-1 if encoded & 1 else 1)
            if kind == 2:
                source_copy += distance
                if source_copy < 0 or source_copy + length > len(source):
                    raise ForgeError('BPS copy reads outside the source.')
                result.extend(source[source_copy:source_copy + length])
                source_copy += length
            else:
                target_copy += distance
                if not 0 <= target_copy < len(result):
                    raise ForgeError('BPS copy references an unwritten target address.')
                for _ in range(length):
                    result.append(result[target_copy])
                    target_copy += 1
    if reader.position != len(reader.payload) or crc(result) != target_crc:
        raise ForgeError('BPS target length or checksum mismatch.')
    return bytes(result)
