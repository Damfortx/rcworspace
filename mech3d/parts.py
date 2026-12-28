"""Piezas basicas: ejes, placas, soportes con agujeros (mm)."""
from build123d import Part, Cylinder, Box, Pos, Align, Axis

# Holgura tipica FDM: agujero = eje + CLEARANCE
CLEARANCE = 0.3


def shaft(diameter: float, length: float, d_flat: bool = False) -> Part:
    """Eje a lo largo de Z (z=0..length). d_flat: plano en D para fijar engranajes."""
    s = Cylinder(diameter / 2, length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if d_flat:
        s -= Pos(diameter / 2 - diameter * 0.18, -diameter, -1) * Box(
            diameter, 2 * diameter, length + 2, align=(Align.MIN, Align.MIN, Align.MIN))
    return s


def bearing_hole(diameter: float, depth: float, clearance: float = CLEARANCE) -> Part:
    """Solido para restar y hacer un agujero de apoyo (z=0..depth)."""
    return Cylinder((diameter + clearance) / 2, depth, align=(Align.CENTER, Align.CENTER, Align.MIN))


def plate(x: float, y: float, thickness: float) -> Part:
    return Box(x, y, thickness, align=(Align.MIN, Align.MIN, Align.MIN))


def upright(width: float, height: float, thickness: float, holes: list, hole_dia: float) -> Part:
    """Soporte vertical en plano XZ (grosor en Y). holes = [(x, z), ...] para ejes."""
    p = Box(width, thickness, height, align=(Align.CENTER, Align.MIN, Align.MIN))
    for hx, hz in holes:
        p -= Pos(hx, -1, hz) * (Cylinder(hole_dia / 2, thickness + 2, align=(Align.CENTER, Align.CENTER, Align.MIN)).rotate(Axis.X, -90))
    return p
