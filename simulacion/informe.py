"""Escribe el resultado de la prueba en una página: resultados/informe.html (se abre con doble clic, sin internet)."""
import html
import json
from datetime import datetime

from analisis import todo
from comun import SALIDA

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
NOMBRE = {"tipo": "Tipo", "area": "Lugar", "persona": "Persona", "prioridad": "Prioridad"}
e = html.escape


def dur(m):
    if m is None:
        return "–"
    return f"{m:.0f} min" if m < 90 else f"{m / 60:.1f} h".replace(".0 h", " h") if m < 2880 else f"{m / 1440:.1f} días"


def mil(n):
    return f"{n:,}".replace(",", " ")


def hallazgos(t):
    """(gravedad, área, título, qué pasó, por qué importa, cómo se arregla, sigue fallando)"""
    o, r, m, ap, nav, ju = t["o"], t["r"], t["m"], t["ap"], t["nav"], t["ju"].get("limpias")
    eq = t["ju"].get("del_equipo")
    x, u = o["x"], o["urgentes"]
    g = lambda k: r.get(k, {})                                                    # noqa: E731
    mz = [v for k, v in g("mezcla").items() if "personas" in k]
    malos, cons = sum(v.get("reporte_equivocado", 0) for v in mz), sum(v.get("consultas", 0) for v in mz)
    fuera = sum(v.get("sacado_de_la_sesion", 0) for v in mz)
    cuentas_web = sum(v.get("cuenta_equivocada", 0) for v in mz)
    ve = {k: v["rompe"] for k, v in g("veneno").items() if isinstance(v, dict)}
    inv = ve.get("carácter invisible (copiado de un PDF)", [])
    av, fut = g("avalancha"), g("futuro")
    ff = [av[k] for k in ("normal", "aprendiendo") if k in av]
    av_err, av_falta = sum(v for z in ff for k, v in z["codigos"].items() if int(k) >= 500), sum(z["enviados"] - z["unicos"] for z in ff)
    H = [
        ("Grave", "Seguridad", "Con varias personas a la vez, mezcla respuestas",
         f"Con varias personas usando el sistema en el mismo instante, {malos} de {mil(cons)} consultas trajeron un reporte que no era el pedido y {fuera} veces se sacó a alguien de su sesión. "
         + (f"En la avalancha de 600 mensajes, {av_err} recibieron un error y {av_falta} no se guardaron. " if av else "") +
         f"Forzándolo al máximo por dentro, {mil(g('sesiones').get('otra_cuenta', 0))} de {mil(g('sesiones').get('lecturas', 0))} lecturas devolvieron la cuenta de <b>otra persona</b>. "
         + ("Por la página web no llegué a ver ese último caso, pero nada lo impide." if not cuentas_web else f"También pasó por la página web: {cuentas_web} veces."),
         "Con poca gente casi no se nota (en las dos semanas no ocurrió), pero podría darle a alguien permisos que no son suyos. Debe arreglarse antes de usarlo de verdad.",
         "Leer el resultado antes de soltar el candado de la base de datos (<code>app/sistema/db.py</code>, función <code>_q</code>). Es un cambio pequeño.",
         bool(malos or fuera or g("sesiones").get("otra_cuenta"))),
        ("Grave", "Eficacia", f"Con mensajes nuevos, la IA acierta el tipo {o['ia']['tipo']} de cada 100 veces",
         f"En su examen interno saca {round(100 * t['fabrica'].get('tipo', 0))}%. Con mensajes redactados de otra manera acertó el tipo {o['ia']['tipo']}%, el lugar {o['ia']['area']}% y la prioridad {o['ia']['prioridad']}%.",
         "La red aprendió de frases hechas con plantillas y su examen se les parece, así que el examen no avisa del problema.",
         "Usar un modelo de lenguaje ya entrenado (como Claude, la idea original del proyecto) para clasificar, y dejar la red propia como respaldo sin internet. No pude medirlo aquí porque necesita una clave de acceso; conviene probarlo con estos mismos mensajes antes de decidir. "
         + (f"<b>Corregir mensajes no basta:</b> tras aprender de {ju['aprendio_de']}, en frases nunca vistas pasó de {ju['antes']['tipo']}% a {ju['despues']['tipo']}%." if ju else ""), o["ia"]["tipo"] < 85),
        ("Grave", "Eficacia", f"No reconoce {u['total'] - u['vistos']} de {u['total']} urgencias",
         "Ejemplos que no marcó como urgentes: " + "; ".join(f"«{e(s.replace('{A}', 'un lugar').replace('{B}', 'otro'))}»" for s in m.get("urgentes", {}).get("ejemplos_perdidos", [])[3:4] + m.get("urgentes", {}).get("ejemplos_perdidos", [])[9:10]
                                                             + m.get("urgentes", {}).get("ejemplos_perdidos", [])[4:5])
         + f". Esas tardaron {dur(u['ini_no_vistos'])} en empezar a atenderse; las que sí reconoció, {dur(u['ini_vistos'])}.",
         "Una emergencia puede quedar formada detrás de un garrafón.",
         f"Agregar una lista de palabras de emergencia que siempre marque «Alta». En esta prueba habría detectado {m.get('urgentes', {}).get('ia_mas_regla', '–')} de {m.get('urgentes', {}).get('total', '–')} "
         f"en lugar de {m.get('urgentes', {}).get('ia', '–')}. Son palabras generales que elegí yo; hay que completarlas con las de tu trabajo.", u["vistos"] < .9 * u["total"]),
        ("Grave", "Errores", "Un solo carácter invisible descompone las descargas de todos",
         "Un mensaje con un carácter que no se ve (se cuela al copiar de un PDF o de otro programa) hizo fallar: " + (", ".join(inv) or "nada") + ". Sigue fallando hasta encontrar y borrar ese mensaje, "
         "y el piloto reintenta cada minuto, llenando la bitácora de errores.",
         "Un día cualquiera nadie podría descargar el Excel y el mensaje de error no diría por qué.",
         "Quitar esos caracteres al guardar el mensaje y otra vez al exportar.", bool(inv)),
        ("Grave", "Problemas", f"Las fotos y los audios de WhatsApp se pierden sin avisar ({o['perdidos']['total']} en dos semanas)",
         f"El sistema contesta «recibido», pero no registra nada. {o['perdidos']['para_siempre']} nunca se volvieron a escribir y {o['perdidos']['urgentes']} eran urgentes.",
         "Quien reportó cree que ya avisó. En las dos semanas simuladas fue la única forma en que se perdieron reportes.",
         "Registrar siempre el mensaje como «Por revisar» con la nota «mandó una foto» o «mandó un audio», y guardar el texto que acompaña a la foto.", o["perdidos"]["total"] > 0),
        ("Alta", "Eficiencia", f"{o['revisar_pct']} de cada 100 reportes necesitan que una persona los revise",
         f"Recepción hizo {x.get('revisiones', 0)} revisiones y corrigió {x.get('datos_corregidos', 0)} datos. La mitad esperó más de {dur(o['revisar_min']['mediana'])} en revisión (uno de cada diez, más de {dur(o['revisar_min']['p90'])}).",
         "Hoy la IA ahorra teclear, pero no ahorra revisar.",
         f"Mejorar la IA es lo principal. Además, recordar de quién es cada teléfono o correo: la persona saldría bien en {m.get('recordar_remitente', {}).get('persona_ok_pct', 0):.0f}% de los casos, no en {m.get('hoy', {}).get('persona_ok_pct', 0):.0f}%. "
         "<b>No</b> conviene solo bajar la exigencia: con 40% de confianza se revisaría "
         f"{m.get('umbrales', {}).get('0.4', {}).get('pct_revisar', 0):.0f}%, pero {m.get('umbrales', {}).get('0.4', {}).get('errores_que_pasan', 0)} reportes pasarían mal clasificados.", o["revisar_pct"] > 50),
        ("Alta", "Eficiencia", "El técnico no puede cerrar lo que capturó recepción",
         f"Lo que llega por radio, llamada o en persona se guarda en la hoja personal de quien lo captura. {x.get('bloqueados_por_dueno', 0)} cambios fueron rechazados y coordinación tuvo que hacer {x.get('encargos_a_coordinacion', 0)} a mano.",
         f"En {o['cierre_tarde']['n']} de {o['cierre_tarde']['de']} reportes la hora de cierre quedó mal (en promedio {dur(o['cierre_tarde']['media'])} tarde). El sistema dice que {o['sistema_dice']['pct_a_tiempo']}% salió a tiempo; en realidad fue {o['real_a_tiempo']}%.",
         "Guardar lo de radio, llamada y en persona en la hoja compartida del día, o dejar que cualquiera cambie el <b>estado</b> aunque la hoja sea de otra persona.", x.get("bloqueados_por_dueno", 0) > 20),
        ("Alta", "Errores", f"El informe diario deja fuera lo que llega después de las 20:00 ({o['informe_faltan']} reportes)",
         f"El informe se cierra a las 20:00 y nunca se completa. En {o['informe_dias']} de 14 días faltó al menos un reporte, y no aparecen en ningún otro informe.",
         "Quien solo lea los informes verá menos trabajo del que hubo.", "Generar el informe a las 20:00 y rehacerlo completo después de medianoche.", o["informe_faltan"] > 0),
        ("Alta", "Errores", "Un mismo mensaje repetido crea varios reportes",
         f"WhatsApp y Make reenvían cuando no reciben respuesta a tiempo. El mismo mensaje enviado {g('repetidos').get('enviado_veces', 0)} veces creó {g('repetidos').get('reportes_creados', 0)} reportes. "
         f"En las dos semanas se crearon {o['repetidos']['creados']} copias y {o['repetidos']['atendidos']} se atendieron como si fueran otro problema; además hubo {x.get('idas_a_algo_ya_resuelto', 0)} visitas a algo que ya estaba resuelto.",
         "Doble trabajo y cuentas infladas.", "Guardar el número de mensaje de WhatsApp e ignorar los que ya llegaron. Avisar «parecido al reporte 123» cuando coincidan lugar y tipo en la última hora.", g("repetidos").get("reportes_creados", 0) > 1),
        ("Alta", "Velocidad", "Nadie recibe un aviso cuando entra algo urgente",
         f"Hay que estar viendo la pantalla. Solo {o['prioridad']['Alta']['a_tiempo']}% de lo urgente se resolvió dentro de su hora; la mitad tardó más de {dur(o['prioridad']['Alta']['resolver'])}.",
         "De noche y en domingo lo urgente espera a que alguien mire.", "Avisar por WhatsApp o correo a quien esté de turno, con sonido en la pantalla, y repetir si nadie lo toma en 10 minutos.", o["prioridad"]["Alta"]["a_tiempo"] < 80),
        ("Alta", "Seguridad", "La entrada de WhatsApp acepta mensajes de cualquiera",
         "No comprueba la firma de Meta: quien conozca la dirección puede inventar reportes. Y si se olvida configurar la clave de entrada, la otra puerta (<code>/api/mensajes</code>) también queda abierta.",
         "Podrían llenar el sistema de reportes falsos.", "Comprobar la firma de Meta y no arrancar en la nube sin clave de entrada.", bool(g("repetidos").get("webhook_acepta_sin_firma"))),
        ("Media", "Errores", "Algunos mensajes mal formados provocan error interno",
         "Fallaron: " + (", ".join(g("raros").get("fallas_500", [])).lower() or "ninguno") + f". De {len(g('raros').get('casos', {}))} casos raros probados.",
         "WhatsApp reintenta cuando recibe un error, así que el mismo mensaje volvería una y otra vez.", "Responder siempre «recibido» y anotar lo que no se entendió.", bool(g("raros").get("fallas_500"))),
        ("Media", "Errores", "Puede crear dos hojas para el mismo día",
         f"Cuando los primeros mensajes del día llegaron juntos, en {g('medianoche').get('dias_con_hoja_repetida', 0)} de {g('medianoche').get('dias', 0)} días se crearon hojas repetidas. Es una prueba forzada (8 mensajes en el mismo instante); en las dos semanas normales no ocurrió.",
         "Los reportes de un día quedarían repartidos.", "Que la base de datos no permita dos hojas compartidas con la misma fecha.", g("medianoche").get("dias_con_hoja_repetida", 0) > 0),
        ("Media", "Contratiempos", "Dos personas pueden tomar el mismo reporte sin enterarse",
         f"En {g('simultaneos').get('intentos', 0)} intentos, solo {g('simultaneos').get('avisados', 0)} vez se avisó a la segunda persona. Y si dos editan el mismo texto, gana el último sin aviso ({g('simultaneos').get('pisados_sin_aviso', 0)} de 10).",
         "Dos personas van al mismo lugar.", "Guardar quién lo tomó y mostrar «ya lo atiende Beto».".replace("Beto", "otra persona"), g("simultaneos").get("avisados", 0) < 10),
        ("Media", "Debilidad", "No se guarda cómo se resolvió ni quién es responsable",
         "Los reportes de la prueba traían su solución («se cambió el empaque», «se movió con diablito»…), pero el sistema no tiene dónde escribirla. El historial dice quién cambió el estado, que no siempre es quien hizo el trabajo.",
         "No se puede aprender de lo que ya funcionó ni saber qué falla seguido.", "Al marcar «Atendido», pedir una línea: qué se hizo. Y guardar a la persona responsable.", not o["guarda_solucion"]),
        ("Media", "Debilidad", "Sale de revisión con solo corregir un dato",
         f"Al corregir el tipo, el reporte pasó a «Pendiente» aunque la persona seguía sin especificar. Al final quedaron mal {o['mal_al_final']['persona']} personas, {o['mal_al_final']['prioridad']} prioridades, {o['mal_al_final']['tipo']} tipos y {o['mal_al_final']['area']} lugares.",
         "Los errores se quedan y salen en los resúmenes.", "Mantenerlo en revisión hasta que alguien pulse «Está bien».", g("simultaneos").get("sale_de_revision_con_un_solo_dato", [0, 0])[1] == "Pendiente"),
        ("Media", "Contratiempos", "Una persona que olvida su contraseña bloquea a toda la oficina",
         "Tras 5 intentos fallidos se bloquea la dirección de internet, que en una oficina es la misma para todos.", "Nadie más puede entrar durante el bloqueo.", "Contar los intentos por usuario y dirección juntos.",
         bool(g("raros").get("bloqueo_afecta_a_toda_la_oficina"))),
        ("Media", "Problemas", "Un reporte nuevo puede no verse en la lista",
         "La lista completa abre en «Mi hoja» si tienes una; lo que llega a la hoja del día no aparece hasta tocar «Todos». "
         + (f"En «Todos» aparece solo en {sorted(z for z in nav.get('verse_en_todos_ms', []) if z)[len([z for z in nav.get('verse_en_todos_ms', []) if z]) // 2] / 1000:.1f} segundos." if any(nav.get("verse_en_todos_ms", [])) else ""),
         "Alguien puede estar mirando la pantalla y no enterarse.", "Abrir en «Todos», o mostrar «3 nuevos en la hoja de hoy».", nav.get("verse_al_abrir_ms", [1])[0] is None),
        ("Media", "Problemas", "La pantalla de inicio se contradice sobre lo urgente",
         "Arriba puede decir «3 urgentes» y a un lado «No quedan reportes urgentes sin terminar»: lo segundo solo cuenta los de hoy y no lo aclara.", "Da una tranquilidad falsa.",
         "Escribir «de hoy» o contar todos los abiertos.", True),
        ("Baja", "Errores", "Mensajes larguísimos o con fórmulas",
         "Un mensaje de miles de palabras impide generar el " + (", ".join(ve.get("50 mil letras", [])) or "(ya no impide nada)") + ". Un mensaje que empieza con «=» llega al CSV como fórmula de Excel, lo que un malintencionado podría aprovechar.",
         "Poco frecuente.", "Cortar el texto en el PDF y anteponer un apóstrofo en el CSV.", bool(ve.get("50 mil letras")) or bool(g("veneno").get("empieza con =", {}).get("llega_como_formula_al_csv"))),
        ("Baja", "Debilidad", "Una sola copia de seguridad al día",
         "Se guarda a medianoche. Si el disco se dañara a las 11 de la noche, se perdería casi un día completo.", "En un día pico son más de 70 reportes.", "Respaldar cada hora y guardar una copia fuera del servidor.", True),
    ]
    if ap:
        c, s = ap["con"], ap["sin"]
        H.append(("Alta", "Errores", "Al aprender, la IA empieza a inventar quién reportó",
                  f"Cuando el mensaje no dice quién reporta, recepción lo completa porque conoce el teléfono. La red aprende de eso y busca el nombre donde no está: puso un nombre en {c['inventa']} de {c['calla']} mensajes que no mencionan a nadie "
                  f"(sin aprender, en {s['inventa']} de {s['calla']}). Cuando sí lo dicen, bajó de {s['persona_dicha']}% a {c['persona_dicha']}%, y el lugar bajó de {s['area']}% a {c['area']}%.",
                  "Se registran reportes a nombre de quien no los hizo.", "Enseñarle solo lo que sí aparece en el mensaje; la persona, sacarla del teléfono o correo."
                  + (f" Lo probé: con frases nunca vistas, la persona sube a {ju['despues']['persona']}% y el lugar a {ju['despues']['area']}%; como aprende hoy, quedan en {eq['despues']['persona']}% y {eq['despues']['area']}%." if ju and eq else ""), c["inventa"] > 2 * s["inventa"] + 5))
        H.append(("Media", "Eficacia", "Su examen no detecta cuándo empeora",
                  f"Intentó aprender {ap['intentos']} veces y aceptó {ap['aceptados']}, incluidas las que empeoraron el lugar y la persona. Cada intento ocupa el servidor cerca de {ap['segundos']:.0f} segundos.",
                  "El examen tiene solo 20 mensajes y acepta una red hasta 2 puntos peor; esas pérdidas se suman.", "Examinarla con mensajes reales corregidos, comparar siempre contra la mejor y aprender una vez por noche.", c["area"] < s["area"] - 3))
    memoria = max([av.get("memoria_mb", 0)] + [z["memoria_mb"] for z in fut.values() if isinstance(z, dict)])
    if ff and fut:
        z = fut["30000"]
        H.append(("Alta", "Debilidad", "No cabe en el plan de nube configurado",
                  f"Llegó a {av['memoria_mb']} MB al recibir 300 mensajes mientras aprendía, y a {z['memoria_mb']} MB con 30 mil reportes. El plan que quedó configurado para subirlo a la nube (Starter de Render) trae 512 MB.",
                  "El servicio se reiniciaría solo en plena hora pico.", "Contratar al menos 1 GB, o entrenar aparte y escribir el Excel por partes.", memoria > 450))
        H.append(("Media", "Velocidad", "El Excel completo se hará lento con los años",
                  f"Descargarlo toma {fut['2000']['excel']['ms'] / 1000:.0f} segundos con 2 mil reportes, {fut['10000']['excel']['ms'] / 1000:.0f} con 10 mil y {z['excel']['ms'] / 1000:.0f} con 30 mil (unos dos años y medio a este ritmo). La lista completa tardaría {z['lista']['ms'] / 1000:.1f} segundos en abrir; la pantalla de inicio seguiría rápida ({z['tablero']['ms'] / 1000:.1f} s).",
                  "Mientras lo prepara, los demás también esperan.", "Descargar por defecto solo el mes, y ofrecer el completo aparte.", z["excel"]["ms"] > 15000))
    orden = {"Grave": 0, "Alta": 1, "Media": 2, "Baja": 3}
    return sorted(H, key=lambda h: (not h[6], orden[h[0]]))


def barras(filas, maximo=100, sufijo="%"):
    """filas: (nombre, [(valor, clase, leyenda)])"""
    out = []
    for nombre, vs in filas:
        b = "".join(f'<div class="b" tabindex="0" title="{e(nombre)} · {e(ley)}: {v}{sufijo}"><i class="{c}" style="width:calc((100% - 56px) * {max(.006, v / maximo):.3f})"></i><span>{v}{sufijo}</span></div>' for v, c, ley in vs)
        out.append(f'<div class="fila"><b>{e(nombre)}</b><div>{b}</div></div>')
    return f'<div class="barras">{"".join(out)}</div>'


def columnas(pares, alto=150):
    mx = max(v for _, v, _ in pares)
    return '<div class="cols" style="height:%dpx">%s</div>' % (alto, "".join(
        f'<div class="col" tabindex="0" title="{e(tt)}"><span>{v if v and (v >= .55 * mx or len(pares) <= 14) else ""}</span><i style="height:{(alto - 48) * v / mx:.0f}px"></i><b>{e(n)}</b></div>' for n, v, tt in pares))


CSS = """
:root{color-scheme:light;--bg:#f5f8f8;--sup:#fff;--tinta:#0c1a1f;--mut:#56686f;--linea:#dbe5e6;--s1:#257de0;--s2:#f47230;--grave:#b3261e;--alta:#a64b07;--media:#5b5f00;--ok:#0c7d47}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0b1316;--sup:#121d21;--tinta:#e2eef0;--mut:#9fb2b8;--linea:#24363c;--s1:#338ced;--s2:#e76624;--grave:#ff8a80;--alta:#fbbf52;--media:#d3d65c;--ok:#4fd89e}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tinta);font:16px/1.6 system-ui,"Segoe UI",Roboto,Arial,sans-serif}
main{max-width:920px;margin:0 auto;padding:40px 20px 80px}h1{font-size:clamp(26px,5vw,38px);line-height:1.15;margin:0 0 10px;letter-spacing:-.02em;text-wrap:balance}h2{font-size:23px;margin:52px 0 8px;line-height:1.25}h3{font-size:17px;margin:0}
p{margin:8px 0;max-width:70ch}.mut{color:var(--mut)}code{font-size:.88em;background:var(--linea);padding:1px 5px;border-radius:4px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1px;background:var(--linea);border:1px solid var(--linea);border-radius:12px;overflow:hidden;margin:26px 0}
.kpi{background:var(--sup);padding:16px 18px}.kpi strong{display:block;font-size:30px;line-height:1.1;letter-spacing:-.02em}.kpi span{font-size:14px;color:var(--mut);display:block;margin-top:5px}
.panel{background:var(--sup);border:1px solid var(--linea);border-radius:12px;padding:18px 20px;margin:14px 0}.panel>h3{margin-bottom:10px}
.ley{display:flex;gap:18px;font-size:14px;color:var(--mut);margin:0 0 10px;flex-wrap:wrap}.ley i,.b i{display:inline-block;background:var(--s1)}.ley i{width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px}i.s2{background:var(--s2)!important}
.fila{display:grid;grid-template-columns:128px 1fr;gap:12px;align-items:center;padding:6px 0}.fila b{font-weight:600;font-size:15px}.b{display:flex;align-items:center;gap:8px;margin:2px 0}.b i{height:14px;border-radius:0 4px 4px 0;flex:none}.b span{font-size:14px;font-variant-numeric:tabular-nums}
.cols{display:flex;align-items:flex-end;gap:2px;margin-top:6px}.col{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;min-width:0}.col i{width:100%;max-width:38px;background:var(--s1);border-radius:4px 4px 0 0;min-height:1px;flex:none}.col span{font-size:13px}.col b{font-weight:400;font-size:12px;color:var(--mut);height:22px;white-space:nowrap}
.col:hover i,.b:hover i,.col:focus i,.b:focus i{filter:brightness(1.15)}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;padding:8px 14px 8px 0;border-bottom:1px solid var(--linea);vertical-align:top}th{font-size:13px;color:var(--mut);font-weight:600}td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
details{background:var(--sup);border:1px solid var(--linea);border-radius:10px;margin:8px 0}summary{cursor:pointer;padding:13px 16px;display:flex;gap:12px;align-items:baseline;list-style:none}summary::-webkit-details-marker{display:none}summary:focus-visible{outline:2px solid var(--s1);outline-offset:2px;border-radius:10px}
summary b{font-weight:600;flex:1}.sev{font-size:13px;font-weight:700;width:56px;flex:none}.Grave{color:var(--grave)}.Alta{color:var(--alta)}.Media{color:var(--media)}.Baja{color:var(--mut)}.listo{color:var(--ok)}.area{font-size:13px;color:var(--mut)}
details>div{padding:0 16px 14px 84px}details dt{font-weight:600;font-size:14px;margin-top:8px}details dd{margin:0}ol li,ul li{margin:7px 0;max-width:70ch}
@media(max-width:600px){details>div{padding-left:16px}.area{display:none}.fila{grid-template-columns:96px 1fr}.col b.x{display:none}.muchas .col:nth-child(3n+2) b,.muchas .col:nth-child(3n) b{visibility:hidden}}
@media print{details>div{display:block!important}body{background:#fff}}
"""


def pagina(t):
    o, r, ap, x = t["o"], t["r"], t["ap"], t["x"]
    H = hallazgos(t)
    vivos = [h for h in H if h[6]]
    graves = sum(h[0] == "Grave" for h in vivos)
    co, av, fut = r.get("corte", {}), r.get("avalancha", {}), r.get("futuro", {})
    ini = datetime.fromisoformat(t["inicio"])
    dia = lambda s: (lambda d: f"{DIAS[d.weekday()]} {d.day}")(datetime.fromisoformat(s))           # noqa: E731
    P = []
    a = P.append
    a(f"<h1>El sistema aguanta el trabajo, pero su IA todavía no</h1><p>Se simularon dos semanas de operación con <b>{o['enviados']} mensajes inventados</b> y once personas atendiendo. El sistema registró rápido y no perdió nada de lo que confirmó como guardado. "
      f"Lo que falla es la clasificación y los avisos. Hay {graves} {'problema grave' if graves == 1 else 'problemas graves'} que corregir antes de usarlo de verdad.</p>")
    a('<div class="kpis">' + "".join(f'<div class="kpi"><strong>{v}</strong><span>{k}</span></div>' for v, k in (
        (f"{o['ia']['tipo']}%", "de los tipos los acertó la IA sola"), (f"{o['revisar_pct']}%", "de los reportes necesitó revisión de una persona"),
        (f"{o['lat']['POST /api/webhook/whatsapp']['mediana'] / 1000:.2f} s", "tarda en registrar un mensaje de WhatsApp"), (f"{o['prioridad']['Alta']['a_tiempo']}%", "de lo urgente se resolvió en su hora"))) + "</div>")

    a("<h2>Eficacia: ¿hace bien su trabajo?</h2>")
    a(f"<p>A medias. Registra todo lo que llega como texto y reconoce el lugar {o['ia']['area']} de cada 100 veces, pero falla al decidir qué tipo de problema es. En su propio examen saca {round(100 * t['fabrica'].get('tipo', 0))}%; con mensajes escritos de otra manera, {o['ia']['tipo']}%.</p>")
    fb = t["fabrica"]
    a('<div class="panel"><h3>Aciertos de la IA antes de que alguien corrija</h3><div class="ley"><span><i></i>Con mensajes de la prueba</span><span><i class="s2"></i>En su propio examen</span></div>'
      + barras([(NOMBRE[k], [(o["ia"][k], "", "en la prueba")] + ([(round(100 * fb[k]), "s2", "en su examen")] if k in fb else [])) for k in NOMBRE])
      + f'<p class="mut">Persona: cuando el mensaje dice el nombre acierta {o["persona_dicha"]}%. El resto no lo dice, y el sistema no aprovecha que ya conoce el teléfono o el correo. Su examen no mide la prioridad.</p></div>')
    a('<div class="panel"><h3>Por tipo de reporte</h3><div class="tw"><table><tr><th>Tipo</th><th>Reportes</th><th>La IA acertó</th><th>Resolver</th></tr>'
      + "".join(f"<tr><td>{e(k)}</td><td class=n>{v['n']}</td><td class=n>{v['ia']}%</td><td class=n>{dur(v['resolver'])}</td></tr>" for k, v in sorted(o["tipos"].items(), key=lambda z: -z[1]["ia"])) + "</table></div></div>")
    ju = t["ju"].get("limpias")
    if ju or ap:
        a("<h3 style='margin-top:26px'>¿Aprende de las correcciones?</h3>")
    if ju:
        a(f"<p>Memoriza, pero no generaliza. Cuando vuelve a llegar una frase que ya le corrigieron, acierta casi siempre. Con frases nuevas no mejora en lo más importante. Le enseñé {ju['aprendio_de']} mensajes bien corregidos y la examiné con frases que nunca había visto ({ju['n']} mensajes):</p>"
          '<div class="panel"><div class="ley"><span><i></i>Como viene</span><span><i class="s2"></i>Después de aprender</span></div>'
          + barras([(n, [(ju["antes"][k], "", "como viene"), (ju["despues"][k], "s2", "después de aprender")]) for k, n in (*NOMBRE.items(), ("urgentes", "Urgencias vistas"))])
          + f"<p class='mut'>Aquí «Persona» solo pide reconocer el nombre si el mensaje lo dice, y dejarlo vacío si no. Aprendió de unas {o["frases"] // 2} frases distintas; con muchas más quizá mejore, pero no lo pude comprobar.</p></div>")
    if ap:
        c, s = ap["con"], ap["sin"]
        a(f"<p>También repetí las dos semanas completas con el aprendizaje encendido. Las revisiones bajaron de {s['revisiones']} a {c['revisiones']} y los datos corregidos de {s['correcciones']} a {c['correcciones']}. "
          "Ese ahorro es optimista: en la segunda semana volvían a llegar las mismas frases de la primera, y la IA ya se las sabía. El resto de esta página usa la IA tal como viene, que es lo que verías los primeros días.</p>")

    a("<h2>Velocidad: ¿cuánto tarda?</h2>")
    a(f"<p>La computadora es rápida; lo lento es lo que pasa entre personas. Registrar un mensaje toma centésimas de segundo, pero lo urgente espera {dur(o['prioridad']['Alta']['iniciar'])} para que alguien empiece.</p>")
    a('<div class="panel"><div class="tw"><table><tr><th>Prioridad</th><th>Empezar a atender</th><th>Resolver</th><th>1 de cada 10 tardó más de</th><th>Meta</th><th>A tiempo</th></tr>'
      + "".join(f"<tr><td>{k}</td><td class=n>{dur(v['iniciar'])}</td><td class=n>{dur(v['resolver'])}</td><td class=n>{dur(v['resolver_p90'])}</td><td class=n>{dur(v['objetivo'])}</td><td class=n>{v['a_tiempo']}%</td></tr>" for k, v in o["prioridad"].items())
      + "</table></div><p class='mut'>Las metas cuentan las 24 horas, también noches y domingos. «Empezar» y «Resolver» son valores centrales: la mitad tardó menos.</p></div>")
    if "normal" in av:
        n, z = av["normal"], av["aprendiendo"]
        a('<div class="panel"><h3>¿Y si llega todo de golpe? 300 mensajes seguidos con 10 pantallas abiertas</h3><div class="tw"><table><tr><th></th><th>Guardados</th><th>Por segundo</th><th>Normal por mensaje</th><th>El más lento</th></tr>'
          + "".join(f"<tr><td>{k}</td><td class=n>{v['unicos']} de {v['enviados']}</td><td class=n>{v['por_segundo']:.0f}</td><td class=n>{v['mediana_ms'] / 1000:.2f} s</td><td class=n>{v['max_ms'] / 1000:.1f} s</td></tr>" for k, v in (("Día normal", n), ("Mientras la IA aprende", z)))
          + "</table></div></div>")
    if fut:
        a('<div class="panel"><h3>¿Y dentro de unos años?</h3><div class="tw"><table><tr><th>Reportes guardados</th><th>Abrir la pantalla</th><th>Descargar el Excel completo</th><th>Memoria</th></tr>'
          + "".join(f"<tr><td class=n>{mil(int(k))}</td><td class=n>{v['tablero']['ms'] / 1000:.1f} s</td><td class=n>{v['excel']['ms'] / 1000:.0f} s</td><td class=n>{v['memoria_mb']} MB</td></tr>" for k, v in fut.items() if k.isdigit())
          + "</table></div><p class='mut'>El plan de nube que quedó configurado (Starter de Render) trae 512 MB. Confírmalo en su página antes de contratar.</p></div>")

    a("<h2>Ritmo: ¿cuándo llega el trabajo?</h2>")
    pd = o["por_dia"]
    top = max(pd, key=pd.get)
    hp = max(range(24), key=lambda h: o["por_hora"][h])
    a(f"<p>El día más cargado ({dia(top)}) llegaron {pd[top]} reportes, y en la peor hora {o['horas_pico']}. {o['fuera_de_horario']}% llegó de noche o en domingo, cuando casi nadie está viendo la pantalla.</p>")
    a('<div class="panel"><h3>Reportes por día</h3>' + columnas([(dia(k), v, f"{dia(k)}: {v} reportes") for k, v in pd.items()]) + "</div>")
    a('<div class="panel muchas"><h3>Reportes por hora del día</h3>' + columnas([(f"{h}", v, f"{h}:00 a {h}:59: {v} reportes") for h, v in enumerate(o["por_hora"])], 130) + f'<p class="mut">El punto más alto, a las {hp}:00, incluye la tormenta del miércoles 2.</p></div>')

    a("<h2>Eficiencia: ¿cuánto trabajo ahorra?</h2>")
    a(f"<ul><li>Recepción revisó <b>{x.get('revisiones', 0)}</b> reportes y corrigió <b>{x.get('datos_corregidos', 0)}</b> datos: {o['correcciones_por_reporte']} por reporte.</li>"
      f"<li>El equipo hizo <b>{x.get('vueltas_en_vano', 0)}</b> vueltas en vano por un tipo o lugar equivocado: {dur(x.get('min_en_vano', 0))} perdidas.</li>"
      f"<li>Coordinación tuvo que hacer <b>{x.get('encargos_a_coordinacion', 0)}</b> cambios que otros no tenían permiso de hacer.</li>"
      f"<li>Se resolvieron <b>{o['resueltos']}</b> de {o['reales']} reportes verdaderos; {o['abiertos']} seguían abiertos al terminar.</li></ul>")

    a("<h2>Contratiempos: ¿qué pasó cuando algo salió mal?</h2>")
    a('<div class="panel"><div class="tw"><table><tr><th>Lo que provoqué</th><th>Qué hizo el sistema</th></tr>'
      f"<tr><td>Se fue la luz 40 minutos a media jornada</td><td>Volvió en {o['arranque_s']:.0f} segundos sin perder reportes. Hubo {x.get('intentos_con_el_sistema_caido', 0)} intentos fallidos mientras tanto.</td></tr>"
      f"<tr><td>{co.get('cortes', 0)} cortes de golpe mientras guardaba</td><td>De {co.get('confirmados', 0)} mensajes confirmados se perdieron {co.get('perdidos', 0)}. Base de datos intacta. {co.get('sin_historial', 0)} quedaron sin su anotación de «llegó».</td></tr>"
      f"<tr><td>Bitácora de radio escrita a mano en Excel</td><td>Entendió {o['excel']['agregados']} de 18 filas, aunque las columnas tenían otros nombres.</td></tr>"
      "<tr><td>Lugares y personas que no estaban en las listas</td><td>Se agregaron el segundo día. La IA no los reconoce hasta que aprende.</td></tr>"
      "<tr><td>Faltaron dos personas</td><td>El trabajo se retrasó; el sistema no avisa ni lo reparte.</td></tr>"
      f"<tr><td>{x.get('reabiertos', 0)} arreglos que no quedaron bien</td><td>Se reabrieron sin problema y con su historial.</td></tr></table></div></div>")

    a(f"<h2>Qué falla, por qué importa y cómo mejorarlo</h2><p>{len(vivos)} hallazgos, del más grave al más leve. Toca cada uno para ver los detalles.</p>")
    for i, (sev, area, tit, que, imp, arr, sigue) in enumerate(H):
        a(f'<details{" open" if i < 1 else ""}><summary><span class="sev {sev if sigue else "listo"}">{sev if sigue else "Resuelto"}</span><b>{tit}</b><span class="area">{area}</span></summary>'
          f"<div><p>{que}</p><dl><dt>Por qué importa</dt><dd>{imp}</dd><dt>Cómo se arregla</dt><dd>{arr}</dd></dl></div></details>")

    a("<h2>Por dónde empezar</h2><ol><li><b>Antes de usarlo de verdad:</b> las respuestas mezcladas, el carácter invisible, las fotos y audios perdidos, los mensajes repetidos y el informe de la noche. Son cambios pequeños y no dependen de ti.</li>"
      "<li><b>Lo que más tiempo ahorra:</b> que cualquiera pueda cambiar el estado, recordar de quién es cada teléfono, y avisar de lo urgente.</li>"
      "<li><b>Lo que más mejora la IA:</b> probar un modelo de lenguaje con estos mismos mensajes, y una lista de palabras de emergencia. Para medir de verdad ayudaría que juntes 100 mensajes reales; puedes cambiar los nombres.</li>"
      "<li><b>Después:</b> guardar la solución y la persona responsable, y aligerar el Excel y la memoria para cuando haya miles de reportes.</li></ol>")

    a("<h2>Lo que esta prueba no puede decir</h2><ul><li>Los mensajes, y su respuesta correcta, los inventé yo. Con los reales la IA puede acertar más o menos; el dato firme es que su examen no predice lo que pasa con mensajes distintos.</li>"
      "<li>Los tiempos de atención dependen de cómo imaginé al equipo: turnos, distancias, cada cuánto miran la pantalla (unos 11 minutos). Sirven para comparar antes y después de un cambio, no como pronóstico.</li>"
      "<li>La velocidad se midió en una computadora de prueba, no en el servicio en la nube que uses.</li>"
      "<li>Gmail, WhatsApp y Make no estaban conectados: se imitó lo que envían.</li></ul>")
    a(f'<p class="mut">Periodo simulado: del {ini.day} de noviembre al 13 de diciembre de 2026 · {mil(o["peticiones"])} acciones contra el sistema real, sin errores internos durante la operación normal.</p>' if not o["errores_500"]
      else f'<p class="mut">{mil(o["peticiones"])} acciones contra el sistema real, {o["errores_500"]} con error interno.</p>')
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Prueba de dos semanas</title>'
            f"<style>{CSS}</style></head><body><main>{''.join(P)}</main></body></html>")


if __name__ == "__main__":
    t = todo()
    (SALIDA / "analisis.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    (SALIDA / "informe.html").write_text(pagina(t), encoding="utf-8")
    H = hallazgos(t)
    print(f"{SALIDA / 'informe.html'}  ·  {sum(h[6] for h in H)} hallazgos, {sum(h[6] and h[0] == 'Grave' for h in H)} graves")
