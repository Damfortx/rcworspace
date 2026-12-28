"""BALSA: ala elíptica (docs/avion/specs/balsa_todos.md §1.2). Encargo A.

El ala de siempre (dos mitades unidas en el centro con varillas, larguero recto en peine) con la planta curva: una costilla en cada quiebro de la curva del diseño, el borde de
ataque hecho con tramos rectos de listón que se lijan hasta que la curva queda seguida, y la punta, donde ya no cabe estructura, con una placa de balsa que sigue la curva.
"""
import numpy as np

from mech3d import balsa_ala as al, balsa_ala_tubo as tubo

TIP = 0.94                                                      # hasta aquí llegan las costillas (parte de la semiala): más allá quedan menos de 8 mm de alto


class Eliptica(al.Ala):
    curved = True

    def tip_curve(self, xl, c):
        P, S = self.P, self.S
        N = np.array([(n[0], n[1], n[2]) for n in S.nodes])
        u = np.sin(np.linspace(0, np.pi / 2, 24))
        y = P.Le * P.cos + (S.L - P.Le * P.cos) * u
        ch, dx = np.interp(y, N[:, 0], N[:, 1]), np.interp(y, N[:, 0], N[:, 2])
        k = np.sqrt(np.maximum(1 - np.clip((u - 0.6) / 0.4, 0, 1) ** 2, 0.0)) * 0.7 + 0.3      # el último trozo, redondo
        return S.x0 + dx + ch * (1 - k) * 0.4, ch * k, y / P.cos


def size(d, S, F, b, acro=False):
    return al.centro_size(d, S, F, b, acro, lambda e: al.Panel(S, e, le=TIP * S.L))


def build(d, b, SS, F, ctx):
    return al.finish(Eliptica(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")


# ------------------------------------------------------------------------------------------------------------ la misma, de una pieza por la ventana de un cuerpo plano
class Entera(al.Pasante):
    curved, tip_curve = True, Eliptica.tip_curve


def pasante_size(d, S, F, b, acro=False):
    return dict(size(d, S, F, b, acro), dz=0.0)


def pasante_build(d, b, SS, F, ctx):
    return al.finish(Entera(d, b, SS, F, ctx), ctx, "Tira de fibra de vidrio de 40 mm para la unión del ala")


# ------------------------------------------------------------------------------------------------------------ la misma, en dos mitades con tubo (si atraviesa el cuerpo por el medio)
class Suelta(tubo.Tubo):
    curved, tip_curve = True, Eliptica.tip_curve


def media_size(d, S, F, b, acro=False):
    return tubo.size(d, S, F, b, acro, mk=lambda e, sa=0.0: al.Panel(S, e, le=TIP * S.L, sa=sa))


def media_build(d, b, SS, F, ctx):
    return al.finish(Suelta(d, b, SS, F, ctx), ctx)


media_resumen = tubo.media_resumen
