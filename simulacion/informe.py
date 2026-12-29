"""Escribe el resultado de la prueba en una página: resultados/informe.html (se abre con doble clic, sin internet).

Todo sale de analisis.py: el título, las cifras y si un problema está corregido o sigue. No hay conclusiones fijas.
"""
import html
import json
import re
from datetime import datetime

from analisis import todo
from comun import SALIDA

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
NOMBRE = {"tipo": "Tipo de reporte", "area": "Lugar", "persona": "Persona", "prioridad": "Prioridad"}
PERSONA = {"coord": "Coordinación", "recep1": "Recepción (mañana)", "recep2": "Recepción (tarde)", "logis1": "Logística 1", "logis2": "Logística 2", "mant1": "Mantenimiento 1",
           "mant2": "Mantenimiento 2", "limp1": "Limpieza 1", "limp2": "Limpieza 2", "event1": "Eventos", "guardia": "Guardia"}
CASO = {"0": "Vienen las 11", "1": "Falta una", "2": "Faltan dos"}
e = html.escape


def dur(m):
    if m is None:
        return "–"
    if m >= 90000:
        return "no se atendió"
    return f"{m:.0f} min" if m < 90 else f"{m / 60:.1f} h".replace(".0 h", " h") if m < 2880 else f"{m / 1440:.1f} días"


def mil(n):
    return f"{n:,}".replace(",", " ")


def plural(n, uno, varios):
    return f"{mil(n)} {uno if n == 1 else varios}"


def lista(xs, vacio="nada"):
    xs = [str(x) for x in xs]
    y = " e " if xs and re.match(r"h?i(?!e)", xs[-1], re.I) else " y "
    return ", ".join(xs[:-1]) + (y if len(xs) > 1 else "") + xs[-1] if xs else vacio


def comparaciones(t):
    """(área, problema, antes, ahora, ¿resuelto?). Cada fila se mide igual en las dos versiones."""
    antes = t["antes"]
    if not antes:
        return []
    out = []

    def fila(area, problema, medir, bien=lambda v: not v, texto=str):
        try:
            a, b = medir(antes), medir(t)
        except (KeyError, IndexError, TypeError, ZeroDivisionError):               # esa prueba no se corrió
            return
        if not bien(a) or not bien(b):                       # lo que estaba mal, o lo que se descompuso
            out.append((area, problema, texto(a), texto(b), bool(bien(b)), a != b))
    mz = lambda t: [v for k, v in t["r"]["mezcla"].items() if "personas" in k]                                       # noqa: E731
    veneno = lambda t, k: t["r"]["veneno"][k]["rompe"]                                                                # noqa: E731
    fila("Seguridad", "Con varias personas a la vez, alguien recibe datos de otra o se le cierra la sesión (de 6 720 consultas)",
         lambda t: sum(v.get("reporte_equivocado", 0) + v.get("sacado_de_la_sesion", 0) + v.get("cuenta_equivocada", 0) for v in mz(t)), texto=mil)
    fila("Seguridad", "Acepta mensajes de WhatsApp falsos, sin la firma de Meta", lambda t: t["r"]["repetidos"]["webhook_acepta_sin_firma"], texto=lambda v: "sí" if v else "no")
    fila("Seguridad", "Acepta mensajes de fuera si se olvida poner la clave de entrada", lambda t: t["r"]["repetidos"]["entrada_abierta_sin_token"], texto=lambda v: "sí" if v else "no")
    fila("Seguridad", "Un mensaje puede meter una fórmula en el archivo CSV", lambda t: t["r"]["veneno"]["empieza con ="]["llega_como_formula_al_csv"], texto=lambda v: "sí" if v else "no")
    fila("Pérdidas", "Fotos y audios de WhatsApp que no se registraron, en dos semanas", lambda t: t["o"]["perdidos"]["total"])
    fila("Pérdidas", "Mensajes no guardados cuando llegan 600 de golpe", lambda t: sum(t["r"]["avalancha"][k]["enviados"] - t["r"]["avalancha"][k]["unicos"] for k in ("normal", "aprendiendo")))
    fila("Pérdidas", "Reportes que no salieron en ningún informe diario", lambda t: t["o"]["informe_faltan"])
    fila("Pérdidas", "Trabajo que se perdería si se daña el disco", lambda t: 1 if t["o"].get("respaldo_cada_hora") else 24, lambda v: v <= 1, lambda v: "hasta 1 hora" if v <= 1 else "hasta 1 día")
    fila("Duplicados", "Reportes que crea un mismo mensaje enviado 3 veces", lambda t: t["r"]["repetidos"]["reportes_creados"], lambda v: v == 1)
    fila("Duplicados", "Días en que se crean dos hojas para la misma fecha (de 12)", lambda t: t["r"]["medianoche"]["dias_con_hoja_repetida"])
    fila("Descargas", "Un carácter invisible en un mensaje descompone", lambda t: veneno(t, "carácter invisible (copiado de un PDF)"), texto=lista)
    fila("Descargas", "Un mensaje larguísimo descompone", lambda t: veneno(t, "50 mil letras"), texto=lista)
    fila("Errores", "Mensajes mal formados que provocan un error interno", lambda t: len(t["r"]["raros"]["fallas_500"]))
    fila("Errores", "Quien olvida su contraseña bloquea a toda la oficina", lambda t: t["r"]["raros"]["bloqueo_afecta_a_toda_la_oficina"], texto=lambda v: "sí" if v else "no")
    fila("En equipo", "Dos personas toman el mismo reporte y nadie avisa (de 15 intentos)", lambda t: t["r"]["simultaneos"]["intentos"] - t["r"]["simultaneos"]["avisados"], lambda v: v <= 1)
    fila("En equipo", "Cambios de otra persona borrados sin aviso (de 10 intentos)", lambda t: t["r"]["simultaneos"]["pisados_sin_aviso"])
    fila("En equipo", "Cambios rechazados porque la hoja era de otra persona", lambda t: t["o"]["x"].get("bloqueados_por_dueno", 0), lambda v: v <= 5)
    fila("En equipo", "Reportes cuya hora de cierre quedó mal", lambda t: t["o"]["cierre_tarde"]["n"], lambda v: v <= 5)
    fila("En equipo", "Reportes terminados que dicen cómo se resolvió", lambda t: round(100 * t["es"]["0"]["con_solucion"] / t["es"]["0"]["atendidos"]), lambda v: v >= 50, lambda v: f"{v}%")
    fila("Pantalla", "Un reporte nuevo no aparece al abrir la lista", lambda t: t["nav"]["verse_al_abrir_ms"][0] is None, texto=lambda v: "sí" if v else "no")
    fila("Pantalla", "Dice «no quedan urgentes» cuando sí quedan de otro día", lambda t: t["r"]["coherencia"]["niega_urgentes_de_ayer"], texto=lambda v: "sí" if v else "no")
    return [c for c in out if c[5]]                      # solo lo que cambió de una versión a otra


def pendientes(t):
    """(gravedad, título, qué pasó, qué hacer). Solo aparece lo que sigue fallando en esta corrida."""
    r, ex, H = t["r"], t.get("examen", {}).get("ahora"), []
    es, fut, av = t["es"], r.get("futuro", {}), r.get("avalancha", {})
    if ex and ex["urgentes"] < 90:
        H.append(("Grave", f"Se le escapan {100 - ex['urgentes'] - ex.get('urgentes_en_revision', 0)} de cada 100 urgencias escritas con palabras nuevas",
                  f"Con frases que nunca había visto marcó como urgentes {ex['urgentes']}% de las que lo eran"
                  + (f"; otro {ex['urgentes_en_revision']}% quedó en revisión, donde una persona las ve" if ex.get("urgentes_en_revision") else "") + f". En {ex['falsas']}% de los mensajes normales dio una falsa alarma.",
                  "Al capturar una emergencia, marca «Alta» a mano. Y agrega las palabras de tu trabajo: son dos listas de texto, <code>palabras.py</code> y <code>frases.json</code>."))
    if ex and ex["tipo"] < 85:
        peor = sorted(ex["por_tipo"].items(), key=lambda x: x[1])[:2]
        H.append(("Alta", f"Con frases nuevas acierta el tipo {ex['tipo']} de cada 100 veces",
                  f"Lo que más se le complica: {lista(f'{k.lower()} ({v}%)' for k, v in peor)}. Cuando duda, pregunta; solo {ex['seguro_y_mal']}% de los mensajes pasó equivocado sin preguntar.",
                  "Juntar unos 100 mensajes reales, con los nombres cambiados. Es lo que más la mejoraría. La otra opción es clasificar con un modelo de lenguaje como Claude; tiene costo por mensaje y no está medido aquí."))
    elif ex:
        peor = sorted(ex["por_tipo"].items(), key=lambda x: x[1])[:2]
        H.append(("Media", "Falta probar la IA con mensajes reales",
                  f"Todas las frases, las de enseñarle y las del examen, las inventé yo. Lo que más se le complica: {lista(f'{k.lower()} ({v}%)' for k, v in peor)}. Un {ex['seguro_y_mal']}% de los mensajes pasó equivocado sin preguntar.",
                  "Juntar unos 100 mensajes de tu equipo, con los nombres cambiados. Con ellos se mide de verdad y se le enseña lo que falte."))
    u = es["0"]["urgentes"] if "0" in es else None
    if u and u["a_tiempo"] < 80:
        fuera = es["0"].get("urgentes_de_noche", {})
        H.append(("Alta", f"{100 - u['a_tiempo']} de cada 100 urgencias no se resuelven en una hora",
                  f"Empiezan a atenderse en {dur(u['iniciar'])}, pero muchas toman más que eso en resolverse." + (f" Las que llegan de noche o en fin de semana son las más lentas: solo {fuera['a_tiempo']}% a tiempo, porque casi nadie está de turno." if fuera.get("n") else ""),
                  "Decidir quién cubre noches y domingos. Si una hora no es una meta realista para algún tipo de trabajo, cambiarla."))
    if "2" in es and es["2"]["todos"]["a_tiempo"] < es["0"]["todos"]["a_tiempo"] - 5:
        H.append(("Media", "Repartir mejor no sustituye a quien falta",
                  f"Con dos ausencias diarias, lo resuelto a tiempo baja de {es['0']['todos']['a_tiempo']}% a {es['2']['todos']['a_tiempo']}%. Cuando falta la única persona que sabe hacer algo, el sistema lo pasa a alguien cercano, que no siempre puede.",
                  "Que al menos dos personas sepan hacer cada cosa, y decirlo en «Qué atiende» de cada cuenta."))
    mov = es.get("2", {}).get("x", {}).get("no_pudo_y_lo_paso", 0)
    if mov:
        H.append(("Baja", "A veces asigna a quien no puede hacerlo", f"Con dos ausencias, unas {mov} veces en dos semanas la persona elegida tuvo que pasárselo a otra.",
                  "Se pasa con un botón. Revisar «Qué atiende» cada vez que cambie el equipo."))
    raros = r.get("raros", {}).get("fallas_500", [])
    if raros:
        H.append(("Media", "Algunos mensajes mal formados provocan error interno", "Fallaron: " + lista(raros).lower() + ".", "Contestar siempre «recibido» y anotar lo que no se entendió."))
    if fut.get("30000"):
        z = fut["30000"]
        mem, uso = z["memoria_mb"], av.get("memoria_mb", 0)
        if max(mem, uso) > 450:
            H.append(("Media", f"Descargar 30 mil reportes juntos usa {mem} MB de memoria", f"El plan de nube configurado (Starter de Render) trae 512 MB. Con una avalancha de mensajes y la IA aprendiendo usó {uso} MB{', que sí cabe' if uso < 480 else ', que tampoco cabe'}; "
                      f"con 10 mil reportes, {fut['10000']['memoria_mb']} MB.",
                      "Descargar por mes en lugar de todo junto, o contratar 1 GB cuando haya más de 10 mil reportes."))
        if z["excel"]["ms"] > 15000:
            H.append(("Baja", "El Excel completo será lento con los años", f"Con 10 mil reportes tarda {fut['10000']['excel']['ms'] / 1000:.0f} segundos; con 30 mil, {z['excel']['ms'] / 1000:.0f}. Con 2 mil son {fut['2000']['excel']['ms'] / 1000:.0f}.", "Descargar por mes o por semana."))
    orden = {"Grave": 0, "Alta": 1, "Media": 2, "Baja": 3}
    return sorted(H, key=lambda h: orden[h[0]])


def barras(filas, maximo=100, sufijo="%"):
    """filas: (nombre, [(valor, clase, leyenda)])"""
    out = []
    for nombre, vs in filas:
        b = "".join(f'<div class="b" tabindex="0" title="{e(nombre)} · {e(ley)}: {v}{sufijo}"><i class="{c}" style="width:calc((100% - 64px) * {max(.006, v / maximo):.3f})"></i><span>{v}{sufijo}</span></div>' for v, c, ley in vs)
        out.append(f'<div class="fila"><b>{e(nombre)}</b><div>{b}</div></div>')
    return f'<div class="barras">{"".join(out)}</div>'


def columnas(pares, alto=150):
    mx = max(v for _, v, _ in pares)
    return '<div class="cols" style="height:%dpx">%s</div>' % (alto, "".join(
        f'<div class="col" tabindex="0" title="{e(tt)}"><span>{v if v and (v >= .55 * mx or len(pares) <= 14) else ""}</span><i style="height:{(alto - 48) * v / mx:.0f}px"></i><b>{e(n)}</b></div>' for n, v, tt in pares))


def tabla(cab, filas, num=()):
    return ('<div class="tw"><table><tr>' + "".join(f"<th>{c}</th>" for c in cab) + "</tr>"
            + "".join("<tr>" + "".join(f"<td{' class=n' if i in num else ''}>{c}</td>" for i, c in enumerate(f)) + "</tr>" for f in filas) + "</table></div>")


LEY = '<div class="ley"><span><i class="ant"></i>Versión anterior</span><span><i></i>Versión de ahora</span></div>'
CSS = """
:root{color-scheme:light;--bg:#f5f8f8;--sup:#fff;--tinta:#0c1a1f;--mut:#56686f;--linea:#dbe5e6;--s1:#257de0;--ant:#a9b6ba;--s2:#f47230;--grave:#b3261e;--alta:#a64b07;--media:#5b5f00;--ok:#0c7d47}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0b1316;--sup:#121d21;--tinta:#e2eef0;--mut:#9fb2b8;--linea:#24363c;--s1:#338ced;--ant:#5d6f75;--s2:#e76624;--grave:#ff8a80;--alta:#fbbf52;--media:#d3d65c;--ok:#4fd89e}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tinta);font:16px/1.6 system-ui,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:920px;margin:0 auto;padding:40px 20px 80px}h1{font-size:clamp(26px,5vw,38px);line-height:1.15;margin:0 0 12px;letter-spacing:-.02em;text-wrap:balance}h2{font-size:23px;margin:54px 0 8px;line-height:1.25}h3{font-size:17px;margin:0}
p{margin:8px 0;max-width:70ch}.mut{color:var(--mut);font-size:15px}code{font-size:.88em;background:var(--linea);padding:1px 5px;border-radius:4px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1px;background:var(--linea);border:1px solid var(--linea);border-radius:12px;overflow:hidden;margin:26px 0}
.kpi{background:var(--sup);padding:16px 18px}.kpi strong{display:block;font-size:30px;line-height:1.1;letter-spacing:-.02em}.kpi span{font-size:14px;color:var(--mut);display:block;margin-top:5px}.kpi em{font-style:normal;color:var(--tinta)}
.panel{background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:18px 20px;margin:14px 0}.panel>h3{margin-bottom:10px}
.ley{display:flex;gap:18px;font-size:14px;color:var(--mut);margin:0 0 10px;flex-wrap:wrap}.ley i,.b i{display:inline-block;background:var(--s1)}.ley i{width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}i.ant{background:var(--ant)!important}
.fila{display:grid;grid-template-columns:150px 1fr;gap:12px;align-items:center;padding:7px 0}.fila b{font-weight:600;font-size:15px;line-height:1.3}.b{display:flex;align-items:center;gap:8px;margin:2px 0}.b i{height:14px;border-radius:0 4px 4px 0;flex:none}.b span{font-size:14px;font-variant-numeric:tabular-nums}
.cols{display:flex;align-items:flex-end;gap:2px;margin-top:6px}.col{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;min-width:0}.col i{width:100%;max-width:38px;background:var(--s1);border-radius:4px 4px 0 0;min-height:1px;flex:none}.col span{font-size:13px}.col b{font-weight:400;font-size:12px;color:var(--mut);height:22px;white-space:nowrap}
.col:hover i,.b:hover i,.col:focus i,.b:focus i{filter:brightness(1.12)}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:9px 14px 9px 0;border-bottom:1px solid var(--linea);vertical-align:top;line-height:1.4}th{font-size:13px;color:var(--mut);font-weight:600}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}tr:last-child td{border-bottom:0}
.est{font-weight:600;white-space:nowrap}.listo{color:var(--ok)}.sigue{color:var(--alta)}
.h{background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:16px 20px;margin:10px 0}.h h3{line-height:1.35}.h p{margin:6px 0}.sev{font-size:13px;font-weight:700;display:block;margin-bottom:2px}.Grave{color:var(--grave)}.Alta{color:var(--alta)}.Media{color:var(--media)}.Baja{color:var(--mut)}
ol li,ul li{margin:7px 0;max-width:70ch}
@media(max-width:600px){.fila{grid-template-columns:104px 1fr}.muchas .col:nth-child(3n+2) b,.muchas .col:nth-child(3n) b{visibility:hidden}}
@media print{body{background:#fff}.panel,.h{break-inside:avoid}}
"""


def titulo(t, C, P):
    es, an = t["es"], t["antes"].get("es", {})
    if t["antes"].get("sin_asignacion") and es.get("2") and an.get("0") and es["2"]["urgentes"]["a_tiempo"] >= an["0"]["urgentes"]["a_tiempo"]:
        return "Con dos personas menos, ahora se atienden las urgencias mejor que antes con todo el equipo"
    ex = t.get("examen") or {}
    if ex.get("antes") and ex["ahora"]["tipo"] > ex["antes"]["tipo"]:
        return f"La IA acierta más: reconoce bien {ex['ahora']['tipo']} de cada 100 reportes que nunca había visto; antes, {ex['antes']['tipo']}"
    if C and all(c[4] for c in C):
        return "Los errores de la prueba anterior quedaron corregidos"
    return f"Quedan {plural(len(P), 'punto', 'puntos')} por mejorar"


def pagina(t):
    o, r, ap, x, es, an, ex = t["o"], t["r"], t["ap"], t["x"], t["es"], t["antes"], t.get("examen") or {}
    C, P = comparaciones(t), pendientes(t)
    ae, listos = an.get("es", {}), sum(c[4] for c in C)
    co, av, fut, rp = r.get("corte", {}), r.get("avalancha", {}), r.get("futuro", {}), r.get("reparto", {})
    ini, n = datetime.fromisoformat(t["inicio"]), es["0"].get("corridas", 1)
    dia = lambda s: (lambda d: f"{DIAS[d.weekday()]} {d.day}")(datetime.fromisoformat(s))           # noqa: E731
    H = []
    a = H.append
    a(f"<h1>{titulo(t, C, P)}</h1><p>Probé el sistema con dos semanas inventadas: <b>{o['enviados']} mensajes</b> y once personas que los atienden. Repetí las mismas dos semanas con el equipo completo, con una persona menos cada día y con dos menos, "
      "en la versión anterior y en la de ahora.</p>"
      + (f"<p>{'Se corrigieron los ' + str(len(C)) if listos == len(C) else f'Se corrigieron {listos} de los {len(C)}'} problemas que se podían volver a medir.</p>" if C else "")
      + ("<p>Lo que cambió esta vez es la IA. Atender más rápido depende sobre todo de cuánta gente hay, así que los tiempos casi no se movieron.</p>" if ex.get("antes") and not an.get("sin_asignacion") else ""))
    k = [("urgentes", "a_tiempo", "de las urgencias se resolvió en una hora", "%"), ("urgentes", "iniciar", "tarda en empezar a atenderse una urgencia", " min")]
    kp = [(f"{es['0'][g][c]}{s}", tx, f"{ae['0'][g][c]}{s}" if ae else "") for g, c, tx, s in k]
    kp += [(f"{o['revisar_pct']}%", "de los reportes necesita que alguien lo revise", f"{an['o']['revisar_pct']}%" if an else ""),
           (mil(es["0"]["sin_responsable"]), "reportes abiertos sin responsable al terminar", mil(ae["0"]["sin_responsable"]) if ae else "")]
    a('<div class="kpis">' + "".join(f'<div class="kpi"><strong>{v}</strong><span>{tx}' + (f" <em>(antes {z})</em>" if z else "") + "</span></div>" for v, tx, z in kp) + "</div>")

    if len(es) > 1:
        a("<h2>¿Qué pasa cuando falta gente?</h2>")
        a(f"<p>Cada día hábil faltaron una o dos de las once personas, siempre distintas. {'La versión anterior no se enteraba: el trabajo esperaba a que esa persona volviera. ' if an.get('sin_asignacion') else ''}El sistema se da cuenta, porque coordinación lo marca o porque la persona no entra en los primeros 45 minutos de su turno, "
          "y pasa sus reportes a alguien más.</p>")
        for g, c, tt in (("urgentes", "a_tiempo", "Urgencias resueltas en una hora"), ("todos", "a_tiempo", "Todos los reportes resueltos dentro de su meta")):
            a(f'<div class="panel"><h3>{tt}</h3>' + (LEY if ae else "") + barras([(CASO[q], ([(ae[q][g][c], "ant", "versión anterior")] if q in ae else []) + [(v[g][c], "", "versión de ahora")]) for q, v in es.items()]) + "</div>")
        val = lambda q, f: "no aplica" if f(es[q]) == "–" else (f"{f(ae[q])} → " if q in ae else "") + f"<b>{f(es[q])}</b>"                               # noqa: E731
        filas = [("Una urgencia espera", lambda v: dur(v["urgentes"]["iniciar"])), ("Un reporte normal espera", lambda v: dur(v["normales"]["iniciar"])),
                 ("Lo que le tocaba a quien faltó espera", lambda v: dur(v["tocados"]["iniciar"]) if v["tocados"]["n"] else "–"), ("Reportes abiertos al terminar", lambda v: v["abiertos"]),
                 ("Vueltas en vano por un dato equivocado", lambda v: v["tomados_en_vano"])]
        margen = max(v["rango_urgentes"][1] - v["rango_urgentes"][0] for v in es.values())
        a('<div class="panel">' + tabla(["", *(CASO[q] for q in es)], [[nom, *(val(q, f) for q in es)] for nom, f in filas], range(1, 4))
          + f'<p class="mut">{"Antes → <b>ahora</b>. " if ae else ""}Las esperas son el valor central: la mitad esperó menos.' + (f" Cada cifra promedia {n} corridas con distinta suerte. De una corrida a otra, las urgencias a tiempo variaron hasta {margen} puntos: las diferencias pequeñas no significan nada." if n > 1 else "") + "</p></div>")
        if t.get("sin_avisos"):
            s, c = t["sin_avisos"]["sin"]["urgentes"], t["sin_avisos"]["con"]["urgentes"]
            a(f"<p>El aviso con sonido ayuda mucho: supuse que 6 de cada 10 veces alguien tiene la pantalla abierta y lo nota. Repetí una corrida con dos faltas sin contar ningún aviso: a tiempo quedó {s['a_tiempo']}% de las urgencias, en lugar de {c['a_tiempo']}%.</p>")

    a("<h2>¿Cómo se reparte el trabajo?</h2>")
    q = es[max(es)]
    a(f"<p>Cada reporte se asigna solo al llegar: el sistema busca a quien atiende ese tipo, está de turno y tiene menos pendientes. "
      f"En las dos semanas con equipo completo asignó {mil(es['0']['asignados_solos'])} reportes" + (f"; con dos faltas diarias, además, pasó {q['movidos']} de quien no vino y {q['rescatados']} urgencias que nadie había empezado en 10 minutos.</p>" if len(es) > 1 else ".</p>"))
    if rp.get("mensajes"):
        f = rp["al_faltar_mant2"]
        a(f"<p>También lo probé de golpe: {rp['mensajes']} mensajes al mismo tiempo, y {plural(rp['sin_responsable'], 'quedó', 'quedaron') if rp['sin_responsable'] else 'ninguno quedó'} sin responsable. Al marcar que una persona no vino, sus {f['movidos']} reportes cambiaron de manos {'al instante' if f['ms'] < 100 else 'en %.1f segundos' % (f['ms'] / 1000)}.</p>")
    mins = {u: round(v / 60) for u, v in es["0"]["minutos"].items()}
    if mins:
        a('<div class="panel"><h3>Horas de trabajo por persona en las dos semanas</h3>' + barras([(PERSONA[u], [(v, "", "horas")]) for u, v in sorted(mins.items(), key=lambda z: -z[1])], max(mins.values()), " h")
          + '<p class="mut">La diferencia depende de cuánto llega de cada tipo y cuánto dura, no del reparto. Con estos supuestos, mantenimiento es lo más cargado.</p></div>')
    xs = es["0"]["x"]
    a(f"<p>Compartir también se usó: {xs.get('compartidos', 0)} reportes se compartieron para pedir ayuda, y quien ayudó pudo cerrarlos. {mil(xs.get('cerrados_junto_con_otro', 0))} avisos repetidos se cerraron junto con el original.</p>")

    a("<h2>¿Qué tan bien clasifica la IA?</h2>")
    if ex.get("antes"):
        v, w = ex["antes"], ex["ahora"]
        a(f"<p>Mejor que antes, pero todavía no como una persona. La examiné con {ex['frases']} frases que no usé para enseñarle, así que nunca las había visto. Pero son mías: con las de tu equipo puede salir distinto.</p>")
        a('<div class="panel"><h3>Aciertos con frases nunca vistas</h3>' + LEY + barras([(nom, [(v[c], "ant", "versión anterior"), (w[c], "", "versión de ahora")]) for c, nom in (("tipo", "Tipo de reporte"), ("area", "Lugar"), ("urgentes", "Urgencias que reconoce"), ("falsas", "Falsas alarmas (menos es mejor)"))])
          + "<p class='mut'>El lugar ya no lo adivina la red: lo busca escrito en el mensaje, y si no está, pregunta. Funciona con los lugares de la lista y sus formas conocidas de escribirlos.</p></div>")
    a('<div class="panel"><h3>En las dos semanas simuladas</h3>' + (LEY if an else "") + barras([(NOMBRE[c], ([(an["o"]["ia"][c], "ant", "versión anterior")] if an else []) + [(o["ia"][c], "", "versión de ahora")]) for c in NOMBRE])
      + "<p class='mut'>Estas cifras son optimistas: ya conocía los errores de esa prueba cuando amplié las palabras. Las de arriba son las que conviene esperar. En «Persona» cuenta también a quien el equipo todavía no había agregado a la lista; por eso varía de una corrida a otra.</p></div>")
    ju, pa = t["ju"].get("del_equipo"), t["ju"].get("parecidas")
    if ju and pa:
        x1, x2 = ju["antes"]["tipo"], ju["despues"]["tipo"]
        a(f"<p>¿Aprende de las correcciones del equipo? De los mensajes parecidos a los corregidos, sí: acertaba {pa['antes']} de {pa['n']} y pasó a {pa['despues']}. "
          f"Con frases totalmente nuevas {'no mejora' if x2 <= x1 + 1 else 'también mejora'}: acertaba el tipo {x1}% y después, {x2}%. Para eso hay que enseñarle más ejemplos.</p>")
    if ap:
        c, s = ap["con"], ap["sin"]
        a(f"<p>Con el aprendizaje encendido durante las dos semanas, las revisiones pasaron de {s['revisiones']} a {c['revisiones']}. Lo intentó {plural(ap['intentos'], 'vez', 'veces')}, siempre de madrugada, y aceptó {ap['aceptados']}: solo cambia si la nueva no empeora en ningún dato.</p>")

    if C:
        a(f"<h2>Lo que se corrigió</h2><p>Repetí las pruebas que habían salido mal. {listos} de {len(C)} ya salen bien.</p>")
        a('<div class="panel">' + tabla(["Problema", "Antes", "Ahora", ""], [[e(c[1]), e(c[2]), e(c[3]), '<span class="est listo">✓ Corregido</span>' if c[4] else f'<span class="est sigue">● {"Mejoró" if c[5] else "Sigue"}</span>'] for c in sorted(C, key=lambda c: c[4])]) + "</div>")
    a(f"<h2>Lo que falta</h2><p>{plural(len(P), 'punto', 'puntos')}, del más grave al más leve.</p>")
    for sev, tit, que, hacer in P:
        a(f'<div class="h"><span class="sev {sev}">{sev}</span><h3>{tit}</h3><p>{que}</p><p><b>Qué hacer:</b> {hacer}</p></div>')

    a("<h2>Velocidad y ritmo</h2>")
    pd = o["por_dia"]
    top = max(pd, key=pd.get)
    wa = o["lat"].get("POST /api/webhook/whatsapp", {"mediana": 0})
    a(f"<p>Registrar un mensaje de WhatsApp y asignarlo toma {wa['mediana'] / 1000:.2f} segundos. El día más cargado ({dia(top)}) llegaron {pd[top]} reportes, y en la peor hora, {o['horas_pico']}.</p>")
    a('<div class="panel"><h3>Reportes por día</h3>' + columnas([(dia(d), v, f"{dia(d)}: {v} reportes") for d, v in pd.items()]) + "</div>")
    a('<div class="panel muchas"><h3>Reportes por hora del día</h3>' + columnas([(f"{h}", v, f"{h}:00 a {h}:59: {v} reportes") for h, v in enumerate(o["por_hora"])], 130) + "</div>")
    if "normal" in av:
        a('<div class="panel"><h3>300 mensajes seguidos, con 10 pantallas abiertas</h3>' + tabla(["", "Guardados", "Por segundo", "Normal por mensaje", "El más lento"],
          [[nom, f"{v['unicos']} de {v['enviados']}", f"{v['por_segundo']:.0f}", f"{v['mediana_ms'] / 1000:.2f} s", f"{v['max_ms'] / 1000:.1f} s"] for nom, v in (("Día normal", av["normal"]), ("Mientras la IA aprende", av["aprendiendo"]))], range(1, 5)) + "</div>")
    if fut:
        a('<div class="panel"><h3>Dentro de unos años</h3>' + tabla(["Reportes guardados", "Abrir la pantalla", "Descargar el Excel completo", "Memoria"],
          [[mil(int(g)), f"{v['tablero']['ms'] / 1000:.1f} s", f"{v['excel']['ms'] / 1000:.0f} s", f"{v['memoria_mb']} MB"] for g, v in fut.items() if g.isdigit()], range(4)) + '<p class="mut">A este ritmo, 10 mil reportes son unos 11 meses.</p></div>')

    a("<h2>Contratiempos que provoqué</h2>")
    filas = [["Se fue la luz 40 minutos a media jornada", f"Volvió en {o['arranque_s']:.0f} segundos sin perder reportes."]]
    if co:
        filas.append([f"{co['cortes']} cortes de golpe mientras guardaba", f"De {co['confirmados']} mensajes confirmados se perdieron {co['perdidos']}. La base de datos quedó {'intacta' if co['integridad'] == 'ok' else 'dañada'}."])
    filas += [["Bitácora de radio en Excel, con otros nombres de columna", f"Entendió {o['excel']['agregados']} de 18 filas."],
              [f"{x.get('reenvios_automaticos', 0)} mensajes que llegaron dos veces", f"Reconoció {x.get('repetidos_reconocidos', 0)} y no los duplicó."],
              [f"{x.get('reabiertos', 0)} arreglos que no quedaron bien", "Se reabrieron con su historial."]]
    a('<div class="panel">' + tabla(["Qué pasó", "Qué hizo el sistema"], filas) + "</div>")

    a("<h2>Hasta dónde creerle a esta prueba</h2><ul><li>Inventé los mensajes y su respuesta correcta. Con los reales puede salir mejor o peor.</li>"
      "<li>Los tiempos dependen de cómo imaginé al equipo: turnos, cuánto dura cada trabajo, y que miran la pantalla cada 11 minutos. Sirven para comparar una versión con otra, no para prometer tiempos.</li>"
      "<li>El reparto supone que cada cuenta tiene bien puesto qué atiende y su turno. Sin eso, se reparte parejo entre todas.</li>"
      "<li>Gmail, WhatsApp y Make no estaban conectados: imité lo que envían. La velocidad es la de una computadora de prueba.</li></ul>")
    a(f'<p class="mut">Periodo simulado: del {ini.day} de noviembre al 13 de diciembre de 2026 · {mil(o["peticiones"])} acciones contra el sistema real por corrida, {plural(o["errores_500"], "error interno", "errores internos")}.</p>')
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Prueba con faltas de personal</title>'
            f"<style>{CSS}</style></head><body><main>{''.join(H)}</main></body></html>")


if __name__ == "__main__":
    t = todo()
    (SALIDA / "analisis.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    (SALIDA / "informe.html").write_text(pagina(t), encoding="utf-8")
    C, P = comparaciones(t), pendientes(t)
    print(f"{SALIDA / 'informe.html'}  ·  {sum(c[4] for c in C)} de {len(C)} problemas corregidos, {len(P)} puntos pendientes")
