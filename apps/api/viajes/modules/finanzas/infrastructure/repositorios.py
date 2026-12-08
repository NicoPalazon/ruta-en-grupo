from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import delete, func, insert, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ....shared.domain.ids import uuid7
from ....shared.infrastructure.sql import a_fecha, a_iso, upsert
from ..application.puertos import GastoRepositorio, LiquidacionRepositorio
from ..domain.dinero import crear_criterio
from ..domain.gasto import AporteGasto, Gasto, Liquidacion, ParteGasto
from .tablas import aporte_gasto, division_gasto, gasto, liquidacion, parte_gasto, porcentaje_de_division


class SqlGastoRepositorio(GastoRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, g: Gasto) -> None:
        """El agregado completo (gasto + aportes + partes) va en la misma transacción."""
        assert g.criterio
        await self.s.execute(upsert(gasto, {
            "id": g.id, "viaje_id": g.viaje_id, "concepto": g.concepto, "fecha": a_fecha(g.fecha), "monto_total": g.monto_total,
            "moneda": g.moneda, "categoria": g.categoria,
            "actividad_id": g.actividad_id, "registrado_por_miembro_id": g.registrado_por_miembro_id, "creado_en": g.creado_en,
            "eliminado": g.eliminado,
        }))
        division = pg_insert(division_gasto).values(id=uuid7(), gasto_id=g.id, tipo=g.criterio.tipo)
        division_id = (await self.s.execute(division.on_conflict_do_update(
            index_elements=[division_gasto.c.gasto_id], set_={"tipo": division.excluded.tipo},
        ).returning(division_gasto.c.id))).scalar_one()
        await self.s.execute(delete(aporte_gasto).where(aporte_gasto.c.gasto_id == g.id))
        await self.s.execute(delete(parte_gasto).where(parte_gasto.c.division_id == division_id))
        await self.s.execute(insert(aporte_gasto).values([{"gasto_id": g.id, "miembro_id": a.miembro_id, "monto_pagado": a.monto_pagado} for a in g.aportes]))
        await self.s.execute(insert(parte_gasto).values([{"id": p.id, "division_id": division_id, "miembro_id": p.miembro_id, "monto_asignado": p.monto_asignado} for p in g.partes]))
        if g.criterio.tipo == "POR_PORCENTAJE":
            await self.s.execute(insert(porcentaje_de_division).values([
                {"division_id": division_id, "miembro_id": mid, "porcentaje": Decimal(str(valor))}
                for mid, valor in g.criterio.params().items()]))

    async def _hidratar(self, rs) -> list[Gasto]:
        if not rs:
            return []
        ids = [r.id for r in rs]
        aps = (await self.s.execute(select(aporte_gasto).where(aporte_gasto.c.gasto_id.in_(ids)))).all()
        detalles = (division_gasto.join(parte_gasto).outerjoin(porcentaje_de_division))
        pts = (await self.s.execute(
            select(division_gasto.c.gasto_id, division_gasto.c.tipo, parte_gasto,
                   porcentaje_de_division.c.porcentaje).select_from(detalles)
            .where(division_gasto.c.gasto_id.in_(ids))
        )).all()
        tipos = {p.gasto_id: p.tipo for p in pts}
        aportes_por_gasto, partes_por_gasto = defaultdict(list), defaultdict(list)
        parametros_por_gasto = defaultdict(dict)
        for a in aps:
            aportes_por_gasto[a.gasto_id].append(AporteGasto(a.miembro_id, a.monto_pagado))
        for p in pts:
            partes_por_gasto[p.gasto_id].append(ParteGasto(p.id, p.miembro_id, p.monto_asignado))
            if p.porcentaje is not None:
                parametros_por_gasto[p.gasto_id][p.miembro_id] = float(p.porcentaje)
        return [Gasto(
            r.id, r.viaje_id, r.registrado_por_miembro_id, r.creado_en, r.concepto, a_iso(r.fecha), r.monto_total, r.moneda, r.categoria,
            crear_criterio(tipos[r.id], {p.miembro_id: p.monto_asignado for p in partes_por_gasto[r.id]}
                          if tipos[r.id] == "POR_MONTO" else parametros_por_gasto[r.id]), r.actividad_id,
            aportes_por_gasto[r.id], partes_por_gasto[r.id],
            r.eliminado,
        ) for r in rs]

    async def por_id(self, viaje_id: str, id: str) -> Gasto | None:
        r = (await self.s.execute(select(gasto).where(gasto.c.viaje_id == viaje_id, gasto.c.id == id))).first()
        return (await self._hidratar([r]))[0] if r else None

    async def de_viaje(self, viaje_id: str) -> list[Gasto]:
        rs = (await self.s.execute(select(gasto).where(gasto.c.viaje_id == viaje_id, gasto.c.eliminado.is_(False))
                                   .order_by(gasto.c.fecha.desc(), gasto.c.creado_en.desc()))).all()
        return await self._hidratar(rs)

    async def pagina(self, viaje_id: str, miembro_id: str | None, texto: str, categoria: str | None,
                     desde: str | None, hasta: str | None, limite: int, desplazamiento: int) -> tuple[list[Gasto], int]:
        condiciones = [gasto.c.viaje_id == viaje_id, gasto.c.eliminado.is_(False)]
        if miembro_id:
            condiciones.append(or_(
                select(aporte_gasto.c.gasto_id).where(aporte_gasto.c.gasto_id == gasto.c.id,
                                                aporte_gasto.c.miembro_id == miembro_id).exists(),
                select(parte_gasto.c.id).select_from(division_gasto.join(parte_gasto)).where(division_gasto.c.gasto_id == gasto.c.id,
                                              parte_gasto.c.miembro_id == miembro_id).exists(),
            ))
        if texto:
            condiciones.append(gasto.c.concepto.icontains(texto, autoescape=True))
        if categoria:
            condiciones.append(gasto.c.categoria == categoria)
        if desde:
            condiciones.append(gasto.c.fecha >= a_fecha(desde))
        if hasta:
            condiciones.append(gasto.c.fecha <= a_fecha(hasta))
        total = (await self.s.execute(select(func.count()).select_from(gasto).where(*condiciones))).scalar_one()
        rs = (await self.s.execute(select(gasto).where(*condiciones)
                                  .order_by(gasto.c.fecha.desc(), gasto.c.creado_en.desc(), gasto.c.id.desc())
                                  .limit(limite).offset(desplazamiento))).all()
        return await self._hidratar(rs), total


class SqlLiquidacionRepositorio(LiquidacionRepositorio):
    def __init__(self, s: AsyncSession):
        self.s = s

    async def guardar(self, l: Liquidacion) -> None:
        await self.s.execute(upsert(liquidacion, {**l.__dict__, "fecha": a_fecha(l.fecha)}))

    @staticmethod
    def _dominio(r) -> Liquidacion:
        return Liquidacion(r.id, r.viaje_id, r.deudor_id, r.acreedor_id, r.monto, r.moneda, a_iso(r.fecha), r.estado, r.registrada_por_miembro_id)

    async def por_id(self, viaje_id: str, id: str) -> Liquidacion | None:
        r = (await self.s.execute(select(liquidacion).where(liquidacion.c.viaje_id == viaje_id, liquidacion.c.id == id))).first()
        return self._dominio(r) if r else None

    async def de_viaje(self, viaje_id: str) -> list[Liquidacion]:
        rs = await self.s.execute(select(liquidacion).where(liquidacion.c.viaje_id == viaje_id).order_by(liquidacion.c.fecha.desc()))
        return [self._dominio(r) for r in rs.all()]
