"""Autómata de estados finitos del ciclo de vida de un reporte.

                       ┌──────────── corregir / confirmar ───────────┐
                       │                                             ▼
   mensaje ─► [Por revisar] ──(IA dudosa)                       [Pendiente] ◄── reabrir ── [Atendido]
       │                                                         │   ▲  │                       ▲
       └──────────(IA segura)───────────────────────────────────►┘   │  └── iniciar ─► [En proceso] ─ terminar ┘
                                                                      └──────── pausar ─────────┘
   Desde Por revisar, Pendiente o En proceso también se puede ─ cancelar ─► [Cancelado] ─ reabrir ─► [Pendiente]

Solo se permiten las transiciones definidas aquí: así nadie marca "Atendido" algo que
nunca se revisó, y cada cambio queda en el historial.
"""
from dataclasses import dataclass

ESTADOS = ["Por revisar", "Pendiente", "En proceso", "Atendido", "Cancelado"]

# (estado_actual, evento) -> estado_siguiente
TRANSICIONES = {
    ("Por revisar", "confirmar"): "Pendiente",
    ("Por revisar", "corregir"): "Pendiente",
    ("Por revisar", "cancelar"): "Cancelado",
    ("Pendiente", "iniciar"): "En proceso",
    ("Pendiente", "cancelar"): "Cancelado",
    ("En proceso", "terminar"): "Atendido",
    ("En proceso", "pausar"): "Pendiente",
    ("En proceso", "cancelar"): "Cancelado",
    ("Atendido", "reabrir"): "Pendiente",
    ("Cancelado", "reabrir"): "Pendiente",
}
EVENTO_NOMBRE = {"confirmar": "Confirmar clasificación", "corregir": "Corregir clasificación",
                 "iniciar": "Iniciar atención", "terminar": "Marcar atendido", "pausar": "Regresar a pendiente",
                 "cancelar": "Cancelar", "reabrir": "Reabrir", "asignar": "Asignar", "compartir": "Compartir"}
SIN_CAMBIO = ("asignar", "compartir")            # quedan en el historial, pero no mueven el estado


class TransicionInvalida(ValueError):
    pass


def estado_inicial(revisar: bool) -> str:
    return "Por revisar" if revisar else "Pendiente"


def siguientes(estado: str) -> dict[str, str]:
    """Estados a los que se puede ir desde `estado`, con el evento que lo provoca."""
    return {dst: ev for (src, ev), dst in TRANSICIONES.items() if src == estado}


def evento_para(origen: str, destino: str) -> str:
    """Qué evento lleva de `origen` a `destino`; error si el autómata no lo permite."""
    if origen == destino:
        return ""
    ev = siguientes(origen).get(destino)
    if not ev:
        permitidos = ", ".join(siguientes(origen)) or "ninguno"
        raise TransicionInvalida(
            f"No se puede pasar de «{origen}» a «{destino}». Desde «{origen}» se puede ir a: {permitidos}.")
    return ev


def aplicar(estado: str, evento: str) -> str:
    try:
        return TRANSICIONES[(estado, evento)]
    except KeyError:
        raise TransicionInvalida(f"El evento «{evento}» no aplica en el estado «{estado}».") from None


@dataclass
class Cambio:
    reporte_id: int
    origen: str
    destino: str
    evento: str
    usuario: str = "sistema"


def camino(origen: str, destino: str) -> list[tuple[str, str]]:
    """Pasos (evento, estado) para llegar de `origen` a `destino` respetando el autómata.
    Así, en la tabla se puede elegir cualquier estado y cada paso intermedio queda registrado."""
    if origen == destino:
        return []
    cola, visto = [(origen, [])], {origen}
    while cola:
        actual, pasos = cola.pop(0)
        for (src, ev), dst in TRANSICIONES.items():
            if src == actual and dst not in visto:
                if dst == destino:
                    return pasos + [(ev, dst)]
                visto.add(dst)
                cola.append((dst, pasos + [(ev, dst)]))
    raise TransicionInvalida(f"No hay forma de pasar de «{origen}» a «{destino}». "
                             "«Por revisar» solo se asigna cuando llega un reporte nuevo.")
