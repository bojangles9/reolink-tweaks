"""
Reolink native-OSD coordinate helpers.

Reolink's Baichuan OSD fields `topLeftX` / `topLeftY` are NOT opaque preset codes.
Each 32-bit value packs two 16-bit numbers:

    hi = value >> 16
    lo = value & 0xFFFF

and the overlay is placed at a fraction `hi / (hi + lo)` of the usable span along that
axis, where 0.0 = top/left edge and 1.0 = bottom/right edge. The six UI "presets" are
just the special cases (one number is 0, or they're equal).

    X: 65536 = (1,0) right edge | 1 = (0,1) left edge | 65537 = (1,1) center
    Y: 1     = (0,1) top edge   | 65536 = (1,0) bottom edge | 65537 = (1,1) middle
"""

MAX16 = 0xFFFF


def pack(hi: int, lo: int) -> int:
    """Pack two 16-bit numbers into a Reolink topLeftX/topLeftY value."""
    if not (0 <= hi <= MAX16 and 0 <= lo <= MAX16):
        raise ValueError("hi and lo must each be 0..65535")
    return (hi << 16) | lo


def unpack(value: int) -> tuple[int, int]:
    """Return (hi, lo) for a packed topLeftX/topLeftY value."""
    return (value >> 16) & MAX16, value & MAX16


def fraction_of(value: int) -> float:
    """Return the placement fraction (0=top/left edge .. 1=bottom/right edge)."""
    hi, lo = unpack(value)
    if hi == 0 and lo == 0:
        return 0.0
    return hi / (hi + lo)


def coord_for_fraction(f: float, scale: int = 1000) -> int:
    """
    Build a packed coordinate that places the overlay at fraction `f`
    (0.0 = top/left edge, 1.0 = bottom/right edge).

    `scale` controls precision; larger = finer, but hi/lo must stay <= 65535.
    """
    if not 0.0 <= f <= 1.0:
        raise ValueError("f must be between 0.0 and 1.0")
    if f == 0.0:
        return pack(0, 1)          # top / left edge
    if f == 1.0:
        return pack(1, 0)          # bottom / right edge
    lo = scale
    hi = round(f * lo / (1.0 - f))
    hi = max(1, min(hi, MAX16))
    return pack(hi, lo)


if __name__ == "__main__":
    # Clock top-right, name just below it (both right-aligned)
    clock_x, clock_y = pack(1, 0), pack(0, 1)        # 65536, 1  (Upper Right)
    name_x = pack(1, 0)                              # 65536     (right edge, same as clock)
    name_y = coord_for_fraction(0.064)              # ~6.4% down -> right under the clock

    print(f"clock : topLeftX={clock_x} topLeftY={clock_y}")
    print(f"name  : topLeftX={name_x} topLeftY={name_y}  (fraction={fraction_of(name_y):.3f})")
    print(f"known-good 4K value 655507 -> hi,lo={unpack(655507)} fraction={fraction_of(655507):.3f}")
    # Push the name lower by increasing the fraction, e.g. coord_for_fraction(0.12)
