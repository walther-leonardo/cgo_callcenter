from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from database import (
    inicializar_base,
    guardar_detalle_efectividad,
)

from efectividad_reportes import (
    construir_detalle_efectividad,
    validar_detalle_efectividad,
)

from matching_efectividad import (
    calcular_matching_efectividad,
)

from scripts.diagnostico_efectividad_databricks import (
    obtener_citas,
    consolidar_citas,
    construir_universo_operativo_citas,
    obtener_cotizaciones,
    consolidar_cotizaciones,
    obtener_ordenes,
    consolidar_ordenes,
    construir_presencias,
    resolver_revisiones_matching_terminal,
    auditar_unicidad_presencias,
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

ZONA_LIMA = ZoneInfo(
    "America/Lima"
)

DIAS_MATCHING = 7


# ============================================================
# PERÍODO
# ============================================================

def obtener_periodo_actualizacion():
    """
    Recalcula:

    - todo el mes actual;
    - más 7 días del mes anterior.

    Esto permite que citas cercanas al cambio de mes
    continúen madurando como N2 / N3.

    `hasta` es exclusivo.
    """

    hoy = datetime.now(
        ZONA_LIMA
    ).date()

    inicio_mes = hoy.replace(
        day=1
    )

    desde = (
        inicio_mes
        -
        timedelta(
            days=DIAS_MATCHING
        )
    )

    hasta = (
        hoy
        +
        timedelta(
            days=1
        )
    )

    return (
        desde,
        hasta,
    )


# ============================================================
# ACTUALIZACIÓN
# ============================================================

def actualizar_efectividad() -> int:
    """
    Reconstruye la efectividad desde Databricks.

    El proceso es NO interactivo.

    Si aparece un conflicto real:
    - se registra en SQLite;
    - queda disponible para revisión en Streamlit;
    - el scheduler no queda bloqueado esperando input().
    """

    inicializar_base()

    desde, hasta = (
        obtener_periodo_actualizacion()
    )

    desde_presencias = (
        desde
        -
        timedelta(
            days=DIAS_MATCHING
        )
    )

    hasta_presencias = (
        hasta
        +
        timedelta(
            days=DIAS_MATCHING
        )
    )

    print()
    print("=" * 72)
    print(
        "CGO — ACTUALIZACIÓN AUTOMÁTICA "
        "DE EFECTIVIDAD"
    )
    print("=" * 72)

    print(
        f"Citas       : "
        f"{desde:%d/%m/%Y} "
        f"→ {hasta:%d/%m/%Y} "
        "(fin exclusivo)"
    )

    print(
        f"Presencias  : "
        f"{desde_presencias:%d/%m/%Y} "
        f"→ {hasta_presencias:%d/%m/%Y} "
        "(fin exclusivo)"
    )

    # ========================================================
    # A — CITAS
    # ========================================================

    print()
    print(
        "🐔 Consultando Tabla A — citas..."
    )

    citas_raw = obtener_citas(
        desde=desde,
        hasta=hasta,
    )

    citas_logicas, _ = consolidar_citas(
        citas_raw
    )

    (
        citas,
        _,
        _,
    ) = construir_universo_operativo_citas(
        citas_logicas
    )

    # ========================================================
    # B — COTIZACIONES
    # ========================================================

    print(
        "🐔 Consultando Tabla B — cotizaciones..."
    )

    cotizaciones_raw = obtener_cotizaciones(
        desde=desde_presencias,
        hasta=hasta_presencias,
    )

    cotizaciones, _ = consolidar_cotizaciones(
        cotizaciones_raw
    )

    # ========================================================
    # C — ÓRDENES
    # ========================================================

    print(
        "🐔 Consultando Tabla C — órdenes..."
    )

    ordenes_raw = obtener_ordenes(
        desde=desde_presencias,
        hasta=hasta_presencias,
    )

    ordenes, _ = consolidar_ordenes(
        ordenes_raw
    )

    # ========================================================
    # PRESENCIAS
    # ========================================================

    presencias = construir_presencias(
        cotizaciones=cotizaciones,
        ordenes=ordenes,
    )

    # ========================================================
    # MATCHING
    # ========================================================

    print()
    print(
        "🐿️ Calculando matching N1 / N2 / N3..."
    )

    matches = calcular_matching_efectividad(
        citas=citas,
        presencias=presencias,
    )

    # ========================================================
    # RESOLUCIONES
    #
    # Nunca solicitar input() durante una ejecución automática.
    # ========================================================

    matches = resolver_revisiones_matching_terminal(
        matches=matches,
        citas=citas,
        presencias=presencias,
        usuario_decision=
            "ACTUALIZADOR_AUTOMATICO",
        resolver_en_terminal=False,
    )

    # ========================================================
    # AUDITORÍA DE PRESENCIAS
    # ========================================================

    auditar_unicidad_presencias(
        presencias=presencias,
        matches=matches,
    )

    # ========================================================
    # DETALLE
    # ========================================================

    detalle = construir_detalle_efectividad(
        citas=citas,
        matches=matches,
        presencias=presencias,
    )

    resumen = validar_detalle_efectividad(
        detalle=detalle,
        citas=citas,
        matches=matches,
    )

    # ========================================================
    # PERSISTENCIA
    # ========================================================

    registros = guardar_detalle_efectividad(
        detalle=detalle,
        desde=desde,
        hasta=hasta,
    )

    print()
    print("=" * 72)

    print(
        f"✅ Efectividad actualizada: "
        f"{registros:,} registros."
    )

    print(
        f"   Efectivas : "
        f"{resumen['efectivas']:,}"
    )

    print(
        f"   N1        : "
        f"{resumen['nivel_1']:,}"
    )

    print(
        f"   N2        : "
        f"{resumen['nivel_2']:,}"
    )

    print(
        f"   N3        : "
        f"{resumen['nivel_3']:,}"
    )

    print("=" * 72)

    return registros


# ============================================================
# MAIN
# ============================================================

def main() -> None:

    actualizar_efectividad()


if __name__ == "__main__":
    main()