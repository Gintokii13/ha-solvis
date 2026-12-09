"""Minimal Modbus TCP client for the SolvisControl 3.

Only function codes 3, 4 and 6 are needed. A few lines of asyncio avoid a
dependency whose API changes between minor releases.
"""

from __future__ import annotations

import asyncio
import struct


class ModbusError(Exception):
    """Transport problem (code None) or exception response from the device."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


class ModbusClient:
    """One persistent connection, requests serialised by a lock."""

    def __init__(self, host: str, port: int = 502, unit: int = 1, timeout: float = 5.0) -> None:
        self.host = host
        self.port = port
        self._unit = unit
        self._timeout = timeout
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._tid = 0

    def close(self) -> None:
        if self._writer is not None:
            self._writer.close()
        self._reader = self._writer = None

    async def _exchange(self, pdu: bytes) -> bytes:
        if self._writer is None:
            self._reader, self._writer = await asyncio.open_connection(self.host, self.port)
        self._tid = (self._tid + 1) & 0xFFFF
        self._writer.write(struct.pack(">HHHB", self._tid, 0, len(pdu) + 1, self._unit) + pdu)
        await self._writer.drain()
        assert self._reader is not None
        tid, _proto, length, _unit = struct.unpack(">HHHB", await self._reader.readexactly(7))
        body = await self._reader.readexactly(length - 1)
        if tid != self._tid:
            raise ConnectionError(f"Unexpected transaction id {tid}")
        return body

    async def _request(self, pdu: bytes) -> bytes:
        async with self._lock:
            for attempt in (1, 2):
                try:
                    body = await asyncio.wait_for(self._exchange(pdu), self._timeout)
                    break
                except (OSError, asyncio.IncompleteReadError, TimeoutError) as err:
                    self.close()
                    if attempt == 2:
                        raise ModbusError(f"{self.host}:{self.port}: {err!r}") from err
        if body[0] & 0x80:
            raise ModbusError(f"Exception {body[1]} for function {pdu[0]}", body[1])
        return body

    async def read(self, input_registers: bool, address: int, count: int = 1) -> list[int]:
        """Read registers as signed 16-bit values, the format the portal uses too."""
        body = await self._request(struct.pack(">BHH", 4 if input_registers else 3, address, count))
        if body[1] != 2 * count:
            raise ModbusError(f"Short answer for {address}")
        return list(struct.unpack(f">{count}h", body[2:]))

    async def write(self, address: int, value: int) -> None:
        """Write one holding register."""
        await self._request(struct.pack(">BHH", 6, address, value & 0xFFFF))
