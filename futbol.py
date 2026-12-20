"""Fútbol para el piloto de La Jugada: aprende solo con cuotas y resultados públicos y gratuitos
(football-data.co.uk). Todo con dinero ficticio.

Qué aprende:
  * Calibración: con miles de partidos ya jugados mide si las cuotas exageran a los favoritos o a las
    sorpresas, y corrige las probabilidades (factor α, global y por liga).
  * Estrategias: varias carteras de apuestas de valor con distintos ajustes. Las que pierden se retiran
    y nacen variantes nuevas a partir de la mejor, probadas antes con la temporada pasada.
  * Quiniela de práctica: con los próximos 14 partidos de Primera y Segunda juega un boleto y cuenta aciertos.
"""
import csv, io, json, math, os, random, secrets, urllib.request, datetime as dt
import modelo

RNG = random.SystemRandom()
CAPITAL = 1000.0
ACTIVAS = 8
LIGAS = {
    'E0': 'Premier League', 'E1': 'Championship', 'E2': 'League One', 'E3': 'League Two', 'EC': 'Conference',
    'SC0': 'Escocia', 'SC1': 'Escocia 2', 'SC2': 'Escocia 3', 'SC3': 'Escocia 4',
    'D1': 'Bundesliga', 'D2': '2. Bundesliga', 'I1': 'Serie A', 'I2': 'Serie B',
    'SP1': 'LaLiga', 'SP2': 'LaLiga Hypermotion', 'F1': 'Ligue 1', 'F2': 'Ligue 2',
    'N1': 'Eredivisie', 'B1': 'Bélgica', 'P1': 'Portugal', 'T1': 'Turquía', 'G1': 'Grecia',
}
SEL = ['H', 'D', 'A']
SIGNO = {'H': '1', 'D': 'X', 'A': '2'}
FUENTE = 'https://www.football-data.co.uk/'

# ---------------- descarga ----------------
def _get(url):
    mock = os.environ.get('JUGADA_MOCK_FUTBOL')
    if mock:
        nombre = url.replace(FUENTE, '').replace('/', '_')
        ruta = os.path.join(mock, nombre)
        if not os.path.exists(ruta):
            raise FileNotFoundError(nombre)
        with open(ruta, 'rb') as f:
            return f.read()
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (piloto La Jugada)'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()

def _csv(url):
    raw = _get(url).decode('utf-8-sig', errors='replace')
    return [r for r in csv.DictReader(io.StringIO(raw)) if r.get('HomeTeam')]

def temporada(d, atras=0):
    y = d.year if d.month >= 7 else d.year - 1
    y -= atras
    return f'{y % 100:02d}{(y + 1) % 100:02d}'

def fecha_iso(s):
    s = (s or '').strip()
    for fmt in ('%d/%m/%Y', '%d/%m/%y'):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None

def f(x):
    try:
        v = float(str(x).replace(',', '.'))
        return v if v > 1.0 else None
    except (TypeError, ValueError):
        return None

def cuotas(r):
    """Probabilidad justa (Pinnacle si hay; si no, media del mercado) y mejor cuota disponible."""
    base = [f(r.get('PS' + s)) for s in SEL]
    if None in base:
        base = [f(r.get('Avg' + s)) or f(r.get('BbAv' + s)) for s in SEL]
    if None in base:
        base = [f(r.get('B365' + s)) for s in SEL]
    if None in base:
        return None
    mx = [f(r.get('Max' + s)) or f(r.get('BbMx' + s)) or b for s, b in zip(SEL, base)]
    imp = [1 / x for x in base]; t = sum(imp)
    return {'p': [x / t for x in imp], 'max': mx, 'margen': t - 1}

def clave(div, fecha, local, visit):
    return f'{div}|{fecha}|{local.strip()}|{visit.strip()}'

# ---------------- aprendizaje: calibración ----------------
def ajustar(p, a):
    q = [max(x, 1e-6) ** a for x in p]; t = sum(q)
    return [x / t for x in q]

def ajustar_alfa(muestras):
    """α que mejor explica los resultados (máxima verosimilitud). <1: las cuotas exageran al favorito."""
    if len(muestras) < 200:
        return 1.0
    mejor, ll_mejor = 1.0, -1e18
    a = 0.70
    while a <= 1.30001:
        ll = sum(math.log(max(ajustar(p, a)[o], 1e-9)) for p, o in muestras)
        if ll > ll_mejor:
            mejor, ll_mejor = round(a, 2), ll
        a += 0.02
    return mejor

def log_loss(muestras, a):
    if not muestras:
        return None
    return -sum(math.log(max(ajustar(p, a)[o], 1e-9)) for p, o in muestras) / len(muestras)

# ---------------- estrategias ----------------
def apuesta_de(c, params, p):
    """Mejor selección de un partido para una estrategia (p = probabilidades finales del cerebro)."""
    mejor = None
    for i in range(3):
        cu = c['max'][i]
        if not cu or cu > params['cuota_max'] or cu < params.get('cuota_min', 1.0):
            continue
        valor = cu * p[i] - 1
        if valor > params['umbral'] and (mejor is None or valor > mejor['valor']):
            b = cu - 1
            kelly = max(0.0, (b * p[i] - (1 - p[i])) / b) * params['kelly']
            mejor = {'i': i, 'cuota': cu, 'p': p[i], 'valor': valor, 'frac': min(kelly, 0.05)}
    return mejor

def backtest(partidos, params):
    """Prueba una estrategia con partidos ya jugados. Devuelve ROI y nº de apuestas."""
    saldo, apostado, ganado, n = CAPITAL, 0.0, 0.0, 0
    for m in partidos:
        a = apuesta_de(m['c'], params, m['pf'])
        if not a or saldo < 1:
            continue
        imp = max(1.0, round(a['frac'] * saldo, 2))
        if imp > saldo:
            continue
        n += 1; apostado += imp; saldo -= imp
        if m['o'] == a['i']:
            g = imp * a['cuota']; ganado += g; saldo += g
    return {'roi': (ganado - apostado) / apostado if apostado else 0.0, 'n': n, 'final': round(saldo, 2)}

VARIANTES_INICIALES = [
    {'umbral': 0.02, 'kelly': 0.25, 'cuota_max': 4.0},
    {'umbral': 0.03, 'kelly': 0.25, 'cuota_max': 6.0},
    {'umbral': 0.05, 'kelly': 0.25, 'cuota_max': 8.0},
    {'umbral': 0.08, 'kelly': 0.15, 'cuota_max': 12.0},
    {'umbral': 0.03, 'kelly': 0.10, 'cuota_max': 3.0},
    {'umbral': 0.04, 'kelly': 0.20, 'cuota_max': 5.0, 'cuota_min': 1.6},
    {'umbral': 0.06, 'kelly': 0.10, 'cuota_max': 15.0, 'cuota_min': 2.5},
    {'umbral': 0.02, 'kelly': 0.15, 'cuota_max': 2.2},
]

def describir(p):
    c = lambda x: f'{x:.2f}'.replace('.', ',')
    t = f"valor > {p['umbral']*100:.0f} %, cuotas"
    if p.get('cuota_min', 1.0) > 1.0:
        t += f" {c(p['cuota_min'])}-{c(p['cuota_max'])}"
    else:
        t += f" hasta {c(p['cuota_max'])}"
    return t + f", {c(p['kelly'])} de Kelly"

def mutar(p):
    q = dict(p)
    q['umbral'] = round(min(0.15, max(0.01, q['umbral'] + RNG.choice([-0.01, 0.01, 0.02, -0.02]))), 3)
    q['kelly'] = round(min(0.35, max(0.05, q['kelly'] + RNG.choice([-0.05, 0.0, 0.05]))), 2)
    q['cuota_max'] = round(min(20.0, max(1.8, q['cuota_max'] * RNG.choice([0.75, 1.0, 1.3]))), 2)
    if RNG.random() < 0.3:
        q['cuota_min'] = round(RNG.choice([1.0, 1.3, 1.6, 2.0, 2.5]), 2)
    if q.get('cuota_min', 1.0) >= q['cuota_max']:
        q['cuota_min'] = 1.0
    return q

def nueva_cartera(params, nacida, padre=None, bt=None):
    return {'id': secrets.token_hex(4), 'nombre': describir(params), 'params': params, 'inicial': CAPITAL,
            'saldo': CAPITAL, 'apostado': 0.0, 'ganado': 0.0, 'n': 0, 'resueltas': 0, 'aciertos': 0,
            'activa': True, 'nacida': nacida, 'padre': padre, 'backtest': bt, 'apuestas': []}

# ---------------- Quiniela de práctica ----------------
def plan_quiniela(partidos, alfa, max_cols=8):
    """Reparte dobles y triples donde más suben las opciones de 14 (como la app)."""
    M = [ajustar(m['c']['p'], alfa) for m in partidos]
    orden = [sorted(range(3), key=lambda i: -p[i]) for p in M]
    nivel = [1] * len(M); cols = 1
    while True:
        best, bg = -1, 0
        for j in range(len(M)):
            if nivel[j] >= 3:
                continue
            mult = (nivel[j] + 1) / nivel[j]
            if cols * mult > max_cols + 1e-9:
                continue
            cub = sum(M[j][i] for i in orden[j][:nivel[j]])
            g = math.log((cub + M[j][orden[j][nivel[j]]]) / cub) / math.log(mult)
            if g > bg:
                best, bg = j, g
        if best < 0:
            break
        cols *= (nivel[best] + 1) / nivel[best]; nivel[best] += 1
    marcas = [orden[j][:nivel[j]] for j in range(len(M))]
    p14 = 1.0
    for j in range(len(M)):
        p14 *= sum(M[j][i] for i in marcas[j])
    return marcas, round(cols), p14

# ---------------- programa ----------------
def ejecutar(ahora, carteras, estado, leer, escribir):
    hoy = ahora.date()
    F = carteras.setdefault('futbol', {'carteras': [], 'retiradas': [], 'quinielas': [], 'ultima_evolucion': None})
    resumen = []

    # 1. partidos jugados (esta temporada y la pasada) y próximos con cuotas
    jugados, errores = [], 0
    resultados_map = {}
    for div in LIGAS:
        for atras in (0, 1):
            try:
                filas = _csv(f'{FUENTE}mmz4281/{temporada(hoy, atras)}/{div}.csv')
            except Exception:
                if atras == 0:
                    errores += 1
                continue
            for r in filas:
                fe = fecha_iso(r.get('Date')); ftr = (r.get('FTR') or '').strip()
                if not fe or ftr not in SEL:
                    continue
                c = cuotas(r)
                k = clave(div, fe, r['HomeTeam'], r['AwayTeam'])
                resultados_map[k] = {'o': SEL.index(ftr), 'g': f"{r.get('FTHG','')}-{r.get('FTAG','')}"}
                try:
                    gl, gv = int(float(r.get('FTHG'))), int(float(r.get('FTAG')))
                except (TypeError, ValueError):
                    continue
                jugados.append({'div': div, 'fecha': fe, 'c': c, 'o': SEL.index(ftr), 'temp': atras,
                                'local': r['HomeTeam'].strip(), 'visit': r['AwayTeam'].strip(), 'gl': gl, 'gv': gv})
    try:
        prox = _csv(FUENTE + 'fixtures.csv')
    except Exception as e:
        prox = []
        estado['errores'].append(f'Fútbol: no se pudieron bajar los próximos partidos ({type(e).__name__})')
    if errores > len(LIGAS) // 2:
        estado['errores'].append(f'Fútbol: faltan resultados de {errores} ligas')
    estado['fuentes']['futbol'] = {'ok': bool(jugados), 'partidos_jugados': len(jugados), 'proximos': len(prox)}

    # 2. calibración aprendida (global y por liga)
    con_cuotas = [m for m in jugados if m['c']]
    muestras = [(m['c']['p'], m['o']) for m in con_cuotas]
    alfa_global = ajustar_alfa(muestras)
    alfa_liga = {}
    for div in LIGAS:
        ms = [(m['c']['p'], m['o']) for m in con_cuotas if m['div'] == div]
        if len(ms) >= 300:
            alfa_liga[div] = ajustar_alfa(ms)
    aprend = {'actualizado': ahora.isoformat(timespec='minutes'), 'partidos': len(muestras), 'alfa': alfa_global,
              'alfa_liga': alfa_liga, 'log_loss_cuotas': log_loss(muestras, 1.0),
              'log_loss_corregido': log_loss(muestras, alfa_global)}
    # calibración por tramos: cuando las cuotas dicen X %, ¿cuánto pasa de verdad?
    tramos = []
    for lo in range(0, 100, 10):
        n = ok = 0; sp = 0.0
        for p, o in muestras:
            for i, x in enumerate(p):
                if lo / 100 <= x < (lo + 10) / 100:
                    n += 1; sp += x; ok += (i == o)
        if n:
            tramos.append({'tramo': f'{lo}-{lo+10} %', 'casos': n, 'dicen': round(sp / n, 4), 'pasa': round(ok / n, 4)})
    aprend['tramos'] = tramos

    # 2b. el cerebro: fuerza de equipos + mezcla aprendida con las cuotas (examinada con partidos no vistos)
    por_liga = {}
    for m in jugados:
        m['fecha_d'] = dt.date.fromisoformat(m['fecha'])
        por_liga.setdefault(m['div'], []).append({'fecha': m['fecha_d'], 'local': m['local'], 'visit': m['visit'],
                                                  'gl': m['gl'], 'gv': m['gv'], 'o': m['o'],
                                                  'pm': m['c']['p'] if m['c'] else None, 'ref': m})
    cerebro = modelo.entrenar(por_liga, hoy)
    W = cerebro.get('W')
    for P in por_liga.values():
        for x in P:
            x['ref']['pd'] = x.get('pd')
    def final(div, pm, pd):
        if W and pd:
            return modelo.mezclar(W, pm, pd)
        return ajustar(pm, alfa_liga.get(div, alfa_global))
    for m in con_cuotas:
        m['pf'] = final(m['div'], m['c']['p'], m.get('pd'))
    fuerzas = {div: modelo.ajustar_fuerzas(P, hoy + dt.timedelta(days=1)) for div, P in por_liga.items()}
    aprend['cerebro'] = {k: v for k, v in cerebro.items() if k != 'W'}
    aprend['cerebro']['usa_modelo'] = bool(W)

    # 3. primeras carteras: se prueban con la temporada pasada antes de arrancar
    pasada = [m for m in con_cuotas if m['temp'] == 1]
    if not F['carteras']:
        for p in VARIANTES_INICIALES:
            F['carteras'].append(nueva_cartera(p, hoy.isoformat(), bt=backtest(pasada, p)))

    # 4. resolver apuestas abiertas
    nuevas_res = 0
    for c in F['carteras']:
        for a in c['apuestas']:
            if a['estado'] != 'pendiente':
                continue
            r = resultados_map.get(a['clave'])
            if not r:
                if (hoy - dt.date.fromisoformat(a['fecha'])).days > 12:  # aplazado o sin datos: se devuelve
                    a['estado'] = 'anulada'; a['premio'] = a['importe']; c['saldo'] = round(c['saldo'] + a['importe'], 2)
                continue
            a['resultado'] = r['g']; a['estado'] = 'ganada' if r['o'] == a['sel'] else 'perdida'
            a['premio'] = round(a['importe'] * a['cuota'], 2) if a['estado'] == 'ganada' else 0.0
            c['saldo'] = round(c['saldo'] + a['premio'], 2); c['ganado'] = round(c['ganado'] + a['premio'], 2)
            c['resueltas'] += 1; c['aciertos'] += a['estado'] == 'ganada'
            c['apostado_res'] = round(c.get('apostado_res', 0.0) + a['importe'], 2)
            nuevas_res += 1
        c['apuestas'] = [a for a in c['apuestas'] if a['estado'] == 'pendiente'] + \
                        [a for a in c['apuestas'] if a['estado'] != 'pendiente'][-60:]

    # 5. predicciones de los próximos 7 días y nuevas apuestas (hasta 4 días vista)
    nuevas_ap = 0; predicciones = []
    for r in prox:
        div = (r.get('Div') or '').strip(); fe = fecha_iso(r.get('Date'))
        if div not in LIGAS or not fe or not (0 <= (dt.date.fromisoformat(fe) - hoy).days <= 7):
            continue
        c_ = cuotas(r)
        if not c_:
            continue
        pr = modelo.predecir(fuerzas.get(div), r['HomeTeam'].strip(), r['AwayTeam'].strip())
        pf = final(div, c_['p'], pr['p'] if pr else None)
        r['_pf'] = pf
        marc = []
        if pr:
            M = pr['M']; idx = sorted(((M[i, j], i, j) for i in range(6) for j in range(6)), reverse=True)[:3]
            marc = [{'r': f'{i}-{j}', 'p': round(float(v), 4)} for v, i, j in idx]
        k = max(range(3), key=lambda i: pf[i])
        predicciones.append({'liga': LIGAS[div], 'div': div, 'fecha': fe, 'hora': r.get('Time', ''),
                             'partido': f"{r['HomeTeam']} - {r['AwayTeam']}", 'p': [round(x, 4) for x in pf],
                             'p_cuotas': [round(x, 4) for x in c_['p']],
                             'p_modelo': [round(x, 4) for x in pr['p']] if pr else None,
                             'goles': [round(pr['lh'], 2), round(pr['la'], 2)] if pr else None,
                             'marcadores': marc, 'signo': SIGNO[SEL[k]], 'prob_signo': round(pf[k], 4),
                             'cuotas_max': c_['max'], 'valor': [round(c_['max'][i] * pf[i] - 1, 4) if c_['max'][i] else None for i in range(3)]})
    predicciones.sort(key=lambda x: (x['fecha'], x['hora']))
    # partidos de los últimos 8 días con la probabilidad que tenían antes de jugarse (para completar la jornada)
    recientes = []
    for m in con_cuotas:
        if 0 <= (hoy - m['fecha_d']).days <= 8:
            pf = m.get('pf') or m['c']['p']; k = max(range(3), key=lambda i: pf[i])
            recientes.append({'liga': LIGAS[m['div']], 'div': m['div'], 'fecha': m['fecha'], 'hora': '',
                              'partido': f"{m['local']} - {m['visit']}", 'p': [round(x, 4) for x in pf],
                              'signo': SIGNO[SEL[k]], 'prob_signo': round(pf[k], 4), 'goles': None,
                              'resultado': SIGNO[SEL[m['o']]], 'marcador': f"{m['gl']}-{m['gv']}", 'valor': [None, None, None]})
    escribir('predicciones.json', {'actualizado': ahora.isoformat(timespec='minutes'), 'partidos': predicciones, 'recientes': recientes})
    for r in prox:
        div = (r.get('Div') or '').strip(); fe = fecha_iso(r.get('Date'))
        if div not in LIGAS or not fe:
            continue
        dias = (dt.date.fromisoformat(fe) - hoy).days
        if dias < 0 or dias > 4 or (dias == 0 and (r.get('Time') or '23:59') <= ahora.strftime('%H:%M')):
            continue
        c_ = cuotas(r)
        if not c_:
            continue
        k = clave(div, fe, r['HomeTeam'], r['AwayTeam'])
        for c in F['carteras']:
            if not c['activa'] or any(a['clave'] == k for a in c['apuestas']):
                continue
            a = apuesta_de(c_, c['params'], r.get('_pf') or ajustar(c_['p'], alfa_liga.get(div, alfa_global)))
            if not a:
                continue
            imp = max(1.0, round(a['frac'] * c['saldo'], 2))
            if imp > c['saldo']:
                continue
            c['saldo'] = round(c['saldo'] - imp, 2); c['apostado'] = round(c['apostado'] + imp, 2); c['n'] += 1
            c['apuestas'].append({'id': secrets.token_hex(4), 'clave': k, 'liga': LIGAS[div], 'fecha': fe,
                                  'hora': r.get('Time', ''), 'partido': f"{r['HomeTeam']} - {r['AwayTeam']}",
                                  'sel': a['i'], 'signo': SIGNO[SEL[a['i']]], 'cuota': a['cuota'],
                                  'p': round(a['p'], 4), 'valor': round(a['valor'], 4), 'importe': imp,
                                  'estado': 'pendiente', 'premio': 0.0})
            nuevas_ap += 1

    # 6. evolución semanal: se retiran las que pierden y nacen variantes probadas
    ult = F.get('ultima_evolucion')
    if not ult or (hoy - dt.date.fromisoformat(ult)).days >= 7:
        F['ultima_evolucion'] = hoy.isoformat()
        activas = [c for c in F['carteras'] if c['activa']]
        def r_(c): return (c['ganado'] - c.get('apostado_res', 0)) / c['apostado_res'] if c.get('apostado_res') else 0.0
        for c in activas:
            motivo = None
            if c['resueltas'] >= 40 and r_(c) < -0.05:
                motivo = f"pierde un {abs(r_(c))*100:.0f} % tras {c['resueltas']} apuestas"
            elif c['saldo'] + sum(a['importe'] for a in c['apuestas'] if a['estado'] == 'pendiente') < CAPITAL * 0.5:
                motivo = 'ha perdido más de la mitad del capital'
            if motivo:
                c['activa'] = False; c['retirada'] = hoy.isoformat(); c['motivo'] = motivo
                resumen.append(f"Retirada: {c['nombre']} ({motivo})")
        activas = [c for c in F['carteras'] if c['activa']]
        while len(activas) < ACTIVAS:
            buenas = sorted([c for c in activas if c['resueltas'] >= 20], key=r_, reverse=True)
            padre = buenas[0] if buenas else (RNG.choice(activas) if activas else None)
            base = padre['params'] if padre else RNG.choice(VARIANTES_INICIALES)
            candidatos = [mutar(base) for _ in range(6)]
            probados = [(p, backtest(pasada, p)) for p in candidatos]
            probados = [x for x in probados if x[1]['n'] >= 30] or probados
            p, bt = max(probados, key=lambda x: x[1]['roi'])
            nueva = nueva_cartera(p, hoy.isoformat(), padre['id'] if padre else None, bt)
            F['carteras'].append(nueva); activas.append(nueva)
            resumen.append(f"Nueva estrategia: {nueva['nombre']} (temporada pasada {bt['roi']*100:+.1f} %)")
        # guardar como mucho 40 carteras retiradas
        ret = [c for c in F['carteras'] if not c['activa']]
        if len(ret) > 40:
            fuera = {c['id'] for c in sorted(ret, key=lambda c: c.get('retirada', ''))[:-40]}
            F['carteras'] = [c for c in F['carteras'] if c['id'] not in fuera]

    # 7. Quiniela de práctica con los próximos 14 partidos de Primera y Segunda
    q_pend = [q for q in F['quinielas'] if q['estado'] == 'pendiente']
    for q in q_pend:
        res = [resultados_map.get(m['clave']) for m in q['partidos']]
        if all(res):
            for nombre, marcas in q['boletos'].items():
                q['aciertos'][nombre] = sum(1 for j, r in enumerate(res) if r['o'] in marcas[j])
            q['signos'] = ''.join(SIGNO[SEL[r['o']]] for r in res); q['estado'] = 'resuelta'
            resumen.append('Quiniela de práctica: ' + ', '.join(f'{k} {v}/14' for k, v in q['aciertos'].items()))
        elif (hoy - dt.date.fromisoformat(q['hasta'])).days > 10:
            q['estado'] = 'incompleta'
    if not any(q['estado'] == 'pendiente' for q in F['quinielas']):
        cand = []
        for r in prox:
            div = (r.get('Div') or '').strip(); fe = fecha_iso(r.get('Date'))
            if div in ('SP1', 'SP2') and fe and 0 <= (dt.date.fromisoformat(fe) - hoy).days <= 7:
                c_ = cuotas(r)
                if c_:
                    c_ = dict(c_, p=r.get('_pf') or c_['p'])
                    cand.append({'clave': clave(div, fe, r['HomeTeam'], r['AwayTeam']), 'fecha': fe,
                                 'partido': f"{r['HomeTeam']} - {r['AwayTeam']}", 'c': c_, 'div': div})
        cand.sort(key=lambda m: (m['div'], m['fecha']))
        if len(cand) >= 14:
            ps = cand[:14]
            marcas, cols, p14 = plan_quiniela(ps, 1.0, 8)
            fav = [[max(range(3), key=lambda i: m['c']['p'][i])] for m in ps]
            F['quinielas'].append({'id': secrets.token_hex(4), 'creada': hoy.isoformat(),
                                   'hasta': max(m['fecha'] for m in ps), 'estado': 'pendiente',
                                   'partidos': [{'clave': m['clave'], 'partido': m['partido'], 'fecha': m['fecha'],
                                                 'p': [round(x, 3) for x in m['c']['p']]} for m in ps],
                                   'boletos': {'La app (8 apuestas)': marcas, 'Favoritos (1 apuesta)': fav},
                                   'p14': p14, 'aciertos': {}})
    F['quinielas'] = F['quinielas'][-30:]

    # 8. resumen del día
    activas = [c for c in F['carteras'] if c['activa']]
    total = sum(c['saldo'] + sum(a['importe'] for a in c['apuestas'] if a['estado'] == 'pendiente') - c['inicial']
                for c in F['carteras'])
    def r_(c): return (c['ganado'] - c.get('apostado_res', 0)) / c['apostado_res'] if c.get('apostado_res') else 0.0
    mejor = max(activas, key=r_, default=None)
    resumen.insert(0, f'Deportes: {nuevas_ap} apuestas nuevas, {nuevas_res} resueltas, total {total:+.2f} € (ficticio)')
    if mejor and mejor.get('apostado_res'):
        resumen.insert(1, f"Mejor ahora: {mejor['nombre']} ({r_(mejor)*100:+.1f} %)")
    ex = cerebro.get('examen')
    if ex:
        resumen.insert(2 if mejor else 1, f"Cerebro: acierta el {ex['mezcla']['acierto']*100:.1f} % en partidos no vistos (cuotas solas {ex['cuotas']['acierto']*100:.1f} %)" + ('' if W else ' · aún no mejora a las cuotas, usa las cuotas'))
    else:
        resumen.insert(2 if mejor else 1, f'Aprendido con {len(muestras)} partidos: α = {alfa_global:.2f}')
    escribir('aprendizaje.json', aprend)
    return resumen
