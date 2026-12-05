"""BPS export and import, with source copying and run-length encoding."""

import re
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


RUN = re.compile(rb'(.)\1{7,}', re.DOTALL)


class Writer:
    def __init__(self, target, actions):
        self.target = target
        self.actions = actions
        self.source_cursor = 0
        self.target_cursor = 0

    def action(self, length, kind):
        self.actions.extend(number(((length - 1) << 2) | kind))

    def copy(self, length, kind, offset):
        self.action(length, kind)
        cursor = self.source_cursor if kind == 2 else self.target_cursor
        distance = offset - cursor
        self.actions.extend(number((abs(distance) << 1) | int(distance < 0)))
        if kind == 2:
            self.source_cursor = offset + length
        else:
            self.target_cursor = offset + length

    def literal(self, start, end):
        if start < end:
            self.action(end - start, 1)
            self.actions.extend(self.target[start:end])

    def changed(self, start, end):
        for match in RUN.finditer(self.target, start, end):
            # Emit one seed byte. BPS TargetCopy can read the output of its
            # own action, so copying from the seed repeats it across the run.
            seed, finish = match.span()
            if seed > 0 and self.target[seed - 1] == self.target[seed]:
                seed -= 1
            after_seed = seed + 1
            self.literal(start, after_seed)
            self.copy(finish - after_seed, 3, seed)
            start = finish
        self.literal(start, end)


def create(source, target, *, append_from=None):
    if append_from is not None and (
            type(append_from) is not int or append_from < 0 or
            append_from + max(0, len(target) - len(source)) > len(source)):
        raise ForgeError('The copied extension must fit within the source image.')
    patch = bytearray(b'BPS1') + number(len(source)) + number(len(target)) + number(0)
    writer = Writer(target, patch)
    shared = min(len(source), len(target))
    position = 0
    while position < shared:
        start = position
        same = source[position] == target[position]
        position += 1
        while position < shared and (source[position] == target[position]) == same:
            position += 1
        if same:
            writer.action(position - start, 0)
        else:
            writer.changed(start, position)

    if append_from is None:
        writer.changed(position, len(target))
    else:
        literal_start = position
        for start, end in extension_matches(source, target, append_from, position):
            writer.changed(literal_start, start)
            writer.copy(end - start, 2, append_from + start - shared)
            literal_start = end
        writer.changed(literal_start, len(target))
    patch.extend(struct.pack('<II', crc(source), crc(target)))
    patch.extend(struct.pack('<I', crc(patch)))
    return bytes(patch)


def extension_matches(source, target, source_start, target_start):
    """Yield runs worth copying from the caller's aligned source region."""
    position = target_start
    while position < len(target):
        start = position
        same = target[position] == source[source_start + position - target_start]
        position += 1
        while (position < len(target)
               and (target[position] == source[source_start + position - target_start]) == same):
            position += 1
        if same and position - start >= 4:
            yield start, position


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
