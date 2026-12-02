"""Registered adapters and exact cartridge identification."""

from .. import rom
from ..project import ForgeError
from . import chase

ADAPTERS = {'chase': chase}


def get(name):
    if not isinstance(name, str) or name not in ADAPTERS:
        raise ForgeError('Unknown game adapter. List the available adapters with the adapters command.')
    return ADAPTERS[name]


def catalog():
    return [{'id': name, **adapter.describe()} for name, adapter in ADAPTERS.items()]


def identify(binary):
    sha256 = rom.inspect(binary).sha256
    for name, adapter in ADAPTERS.items():
        receipt = adapter.proof_receipt()
        for variant in adapter.VARIANTS:
            if sha256 == receipt[f'{variant}_sha256']:
                return {'sha256': sha256, 'adapter': name, 'game': adapter.NAME, 'variant': variant}
    return {'sha256': sha256, 'adapter': None}
