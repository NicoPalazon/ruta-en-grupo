from __future__ import annotations

from dataclasses import dataclass

from ....shared.domain.errores import invalido
from ....shared.domain.ids import uuid7


def normalizar_email(email: str) -> str:
    return email.strip().lower()


@dataclass
class Usuario:
    id: str
    nombre: str
    email: str
    password_hash: str
    email_verificado: bool = False  # dato histórico de las cuentas creadas antes de retirar la confirmación

    def cambiar_nombre(self, nombre: str) -> None:
        nombre = nombre.strip()
        if not nombre or len(nombre) > 100:
            raise invalido("IDENTIDAD_NOMBRE_INVALIDO", "El nombre debe tener entre 1 y 100 caracteres")
        self.nombre = nombre

    @staticmethod
    def registrar(nombre: str, email: str, password_hash: str) -> Usuario:
        if not nombre.strip():
            raise invalido("IDENTIDAD_NOMBRE_REQUERIDO", "El nombre es obligatorio")
        return Usuario(uuid7(), nombre.strip(), normalizar_email(email), password_hash)
