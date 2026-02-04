from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


def words_from_bytes_be(data: bytes) -> List[int]:
    if len(data) % 4:
        return []
    return [int.from_bytes(data[i : i + 4], "big") for i in range(0, len(data), 4)]


def words_to_bytes_be(words: List[int]) -> bytes:
    return b"".join(int(w & 0xFFFF_FFFF).to_bytes(4, "big") for w in words)


def _sign12(value: int) -> int:
    return value - 0x1000 if value & 0x800 else value


def decode_word_to_samples(word: int) -> Tuple[int, int]:
    sample_t0 = _sign12(word & 0x0FFF)
    sample_t1 = _sign12((word >> 16) & 0x0FFF)
    return sample_t0, sample_t1


def _enc12(sample: int) -> int:
    if not -2048 <= sample <= 2047:
        raise ValueError("sample out of int12 range")
    return (sample + 0x1000) & 0x0FFF if sample < 0 else sample & 0x0FFF


def encode_samples_to_word(sample_t0: int, sample_t1: int) -> int:
    return _enc12(sample_t0) | (_enc12(sample_t1) << 16)


@dataclass(frozen=True, slots=True)
class AuxInfo:
    lat_e7: int
    lon_e7: int
    alt_mm: int
    fix_type: int
    sat_cnt: int
    ticks_total: int
    ticks_delta: int


def parse_aux_words(words: List[int]) -> AuxInfo:
    # Protocol: word0=0xFFFFFF00, word1=capture_seq (currently 0), then:
    # word2..8 are fields (see docs/fpga_udp_protocol.md)
    lat_e7 = _to_i32(words[2]) if len(words) > 2 else 0
    lon_e7 = _to_i32(words[3]) if len(words) > 3 else 0
    alt_mm = _to_i32(words[4]) if len(words) > 4 else 0
    fix_type = words[5] & 0xFFFF_FFFF if len(words) > 5 else 0
    sat_cnt = words[6] & 0xFFFF_FFFF if len(words) > 6 else 0
    ticks_total = words[7] & 0xFFFF_FFFF if len(words) > 7 else 0
    ticks_delta = _to_i32(words[8]) if len(words) > 8 else 0
    return AuxInfo(
        lat_e7=lat_e7,
        lon_e7=lon_e7,
        alt_mm=alt_mm,
        fix_type=fix_type,
        sat_cnt=sat_cnt,
        ticks_total=ticks_total,
        ticks_delta=ticks_delta,
    )


def build_aux_words(*, aux_marker: int, capture_seq: int, aux: AuxInfo, total_words: int) -> List[int]:
    words = [0] * total_words
    words[0] = aux_marker & 0xFFFF_FFFF
    words[1] = capture_seq & 0xFFFF_FFFF
    words[2] = _from_i32(aux.lat_e7)
    words[3] = _from_i32(aux.lon_e7)
    words[4] = _from_i32(aux.alt_mm)
    words[5] = aux.fix_type & 0xFFFF_FFFF
    words[6] = aux.sat_cnt & 0xFFFF_FFFF
    words[7] = aux.ticks_total & 0xFFFF_FFFF
    words[8] = _from_i32(aux.ticks_delta)
    return words


def _to_i32(word: int) -> int:
    word &= 0xFFFF_FFFF
    return word - 0x1_0000_0000 if word & 0x8000_0000 else word


def _from_i32(value: int) -> int:
    return value & 0xFFFF_FFFF

