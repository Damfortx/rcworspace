"""Notas musicales y longitud de lengueta (tine) para peines de caja de musica."""
import math

NOTES = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def note_freq(name: str) -> float:
    """'A4' -> 440 Hz, 'C5' -> 523.25 Hz."""
    n, octave = name[:-1], int(name[-1])
    semis = NOTES[n] - 9 + 12 * (octave - 4)
    return 440.0 * 2 ** (semis / 12)


def tine_length(freq: float, thickness: float, E: float = 3.5e9, rho: float = 1240.0) -> float:
    """Longitud libre (mm) de una lengueta en voladizo para una frecuencia dada.
    f = (1.875^2 / 2pi) * t/L^2 * sqrt(E / 12 rho). Defaults: PLA. Es una
    aproximacion: ajusta con una prueba impresa (el relleno y la impresion cambian E)."""
    t = thickness / 1000
    k = (1.875 ** 2) / (2 * math.pi) * math.sqrt(E / (12 * rho))
    return math.sqrt(k * t / freq) * 1000
