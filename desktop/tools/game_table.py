"""Read the local Demo's native row schemas and cooked unversioned data tables.

Supports the primitive types used by the balance tables. Unknown layouts fail
closed, and every table must end exactly at its package footer.
"""
import re
import struct
from pathlib import Path


class NativeSchemas:
    def __init__(self, executable):
        self.data = Path(executable).read_bytes()
        pe = struct.unpack_from('<I', self.data, 60)[0]
        self.base = struct.unpack_from('<Q', self.data, pe + 48)[0]
        sections = pe + 24 + struct.unpack_from('<H', self.data, pe + 20)[0]
        self.sections = [struct.unpack_from('<8sIIII', self.data, sections + 40 * i)
                         for i in range(struct.unpack_from('<H', self.data, pe + 6)[0])]

    def offset(self, address):
        for _, _, rva, size, raw in self.sections:
            if self.base + rva <= address < self.base + rva + size:
                return raw + address - self.base - rva
        raise ValueError('Native schema pointer outside PE sections')

    def address(self, offset):
        for _, _, rva, size, raw in self.sections:
            if raw <= offset < raw + size:
                return self.base + rva + offset - raw
        raise ValueError('Native schema offset outside PE sections')

    def pointer(self, offset):
        return self.offset(struct.unpack_from('<Q', self.data, offset)[0])

    def string(self, offset):
        return self.data[offset:self.data.index(b'\0', offset)].decode('utf-8')

    def fields(self, name):
        offset = self.data.index(name.encode() + b'\0')
        refs = list(re.finditer(re.escape(struct.pack('<Q', self.address(offset))), self.data))
        candidates = []
        for ref in refs:
            pos = ref.start()
            try:
                array = self.pointer(pos + 8)
                count = struct.unpack_from('<H', self.data, pos + 16)[0]
                if not 1 <= count <= 200:
                    continue
                fields = []
                previous = None
                for i in range(count):
                    prop = self.pointer(array + i * 8)
                    field = dict(name=self.string(self.pointer(prop)),
                                 type=struct.unpack_from('<I', self.data, prop + 24)[0])
                    flags = struct.unpack_from('<Q', self.data, prop + 16)[0]
                    if flags:
                        if field['type'] == 22:
                            if previous is None or previous['name'] != field['name']:
                                raise ValueError('Missing array inner schema')
                            field['inner'] = previous['type']
                        fields.append(field)
                    previous = field
                candidates.append(fields)
            except (ValueError, IndexError, struct.error, UnicodeError):
                continue
        if len(candidates) != 1:
            raise ValueError('Expected exactly one native schema for ' + name)
        return candidates[0]


class Table:
    def __init__(self, payload, names, fields):
        self.payload = payload
        self.names = names
        self.pos = 0
        self.rows = {}
        if payload[:10] != b'\x00\x03\xfb\xff\xff\xff\0\0\0\0':
            raise ValueError('Unsupported DataTable export prefix')
        self.pos = 10
        count = self.read('i')
        for _ in range(count):
            key = self.name()
            if key in self.rows:
                raise ValueError('Duplicate DataTable key')
            active = self.header()
            row = {}
            for index, zero in active:
                if index >= len(fields):
                    raise ValueError('Property index exceeds native schema')
                field = fields[index]
                start = self.pos
                try:
                    value = 0 if zero else self.value(field['type'], field.get('inner'))
                except (ValueError, struct.error) as exc:
                    raise ValueError('%s.%s at %d: %s' % (key, field['name'], start, exc)) from exc
                row[field['name']] = dict(value=value, offset=start, size=self.pos - start,
                                          type=field['type'], zero=zero)
            self.rows[key] = row
        if self.pos != len(payload) - 4 or payload[-4:] != b'\xc1\x83\x2a\x9e':
            raise ValueError('DataTable parse did not reach package footer: %d / %d' % (self.pos, len(payload)))

    def read(self, fmt):
        value = struct.unpack_from('<' + fmt, self.payload, self.pos)[0]
        self.pos += struct.calcsize('<' + fmt)
        return value

    def name(self):
        index, suffix = self.read('i'), self.read('i')
        if not 0 <= index < len(self.names) or suffix < 0:
            raise ValueError('Invalid FName')
        name = self.names[index]
        return name if suffix == 0 else name + '_' + str(suffix - 1)

    def header(self):
        fragments = []
        first, bits = 0, 0
        while True:
            fragment = self.read('H')
            skip, count = fragment & 127, fragment >> 9
            masked = bool(fragment & 128)
            fragments.append((first + skip, count, masked))
            first += skip + count
            if masked:
                bits += count
            if fragment & 256:
                break
            if len(fragments) > 20:
                raise ValueError('Invalid unversioned header')
        size = 0 if not bits else 1 if bits <= 8 else 2 if bits <= 16 else ((bits + 31) // 32) * 4
        mask = int.from_bytes(self.payload[self.pos:self.pos + size], 'little')
        self.pos += size
        result, bit = [], 0
        for first, count, masked in fragments:
            for index in range(first, first + count):
                result.append((index, bool(mask & (1 << bit)) if masked else False))
                if masked:
                    bit += 1
        return result

    def value(self, kind, inner=None):
        if kind in (0, 30, 76):
            return self.read('B')
        if kind == 3:
            return self.read('i')
        if kind == 10:
            return self.read('f')
        if kind == 21:
            return self.fstring()
        if kind == 20:
            return self.name()
        if kind == 16:  # soft object path: asset, subpath, extra path string
            return [self.name(), self.name(), self.fstring()]
        if kind == 25:  # native localized string row (flags, table namespace, key)
            values = {}
            for index, zero in self.header():
                if index > 2:
                    raise ValueError('Unsupported localized string struct')
                values[index] = 0 if zero else self.value((0, 20, 21)[index])
            return values
        if kind == 22:
            count = self.read('i')
            if not 0 <= count <= 10000:
                raise ValueError('Invalid array count')
            # Cooked enum arrays use FName entries; scalar enum fields use bytes.
            return [self.name() if inner == 30 else self.value(inner) for _ in range(count)]
        if kind == 13:  # object path, FName with optional subobject and trailing string
            return [self.name(), self.name(), self.fstring()]
        raise ValueError('Unsupported native property type: ' + str(kind))

    def fstring(self):
        length = self.read('i')
        if not -10000 < length < 10000:
            raise ValueError('Invalid FString length')
        size = length if length >= 0 else -length * 2
        data = self.payload[self.pos:self.pos + size]
        self.pos += size
        return data.decode('utf-8' if length >= 0 else 'utf-16-le').rstrip('\0')
