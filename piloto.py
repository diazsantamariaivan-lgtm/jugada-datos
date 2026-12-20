#!/usr/bin/env python3
"""Piloto automático de La Jugada.
Se ejecuta solo en GitHub (no hace falta el móvil ni el ordenador):
  1. Baja los resultados oficiales de los últimos días.
  2. Comprueba las apuestas pendientes de las carteras ficticias.
  3. Hace las apuestas ficticias del próximo sorteo.
  4. Guarda todo en data/ para que la app lo lea, y avisa al móvil (ntfy) si está configurado.
Todo es dinero ficticio: no compra nada de verdad.
"""
import json, os, re, random, secrets, sys, urllib.request, urllib.parse, datetime as dt
from zoneinfo import ZoneInfo

VERSION = '1.6.0'
CAPITAL = 1000.0
TZ = ZoneInfo('Europe/Madrid')
BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
RNG = random.SystemRandom()

# dias: 0=lunes ... 6=domingo
JUEGOS = {
    'BONO': {'n': 'Bonoloto', 'k': 6, 'N': 49, 'ek': 0, 'EN': 0, 'e0': 1, 'precio': 0.5, 'dias': [0,1,2,3,4,5,6]},
    'LAPR': {'n': 'La Primitiva', 'k': 6, 'N': 49, 'ek': 0, 'EN': 0, 'e0': 1, 'precio': 1.0, 'dias': [0,3,5]},
    'EMIL': {'n': 'Euromillones', 'k': 5, 'N': 50, 'ek': 2, 'EN': 12, 'e0': 1, 'precio': 2.5, 'dias': [1,4]},
    'ELGR': {'n': 'El Gordo de la Primitiva', 'k': 5, 'N': 54, 'ek': 1, 'EN': 10, 'e0': 0, 'precio': 1.5, 'dias': [6]},
}
ESTRATEGIAS = [
    ('azar', 'Al azar'), ('fija', 'Siempre la misma'), ('fechas', 'Fechas (≤ 31)'),
    ('antipop', 'Poco jugada'), ('calientes', 'Números calientes'), ('frias', 'Números fríos'),
]
URL = 'https://www.loteriasyapuestas.es/servicios/buscadorSorteos'

# ---------------- archivos ----------------
def leer(nombre, defecto):
    try:
        with open(os.path.join(DATA, nombre), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return defecto

def escribir(nombre, obj):
    os.makedirs(os.path.dirname(os.path.join(DATA, nombre)), exist_ok=True)
    tmp = os.path.join(DATA, nombre + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(DATA, nombre))

# ---------------- resultados ----------------
def descargar(jid, desde, hasta, celebrados=True):
    if os.environ.get('JUGADA_MOCK'):  # solo para pruebas
        with open(os.environ['JUGADA_MOCK'], encoding='utf-8') as f:
            return json.load(f).get(jid if celebrados else jid + '_futuros', [])
    q = urllib.parse.urlencode({'game_id': jid, 'celebrados': 'true' if celebrados else 'false',
                                'fechaInicioInclusiva': desde.strftime('%Y%m%d'),
                                'fechaFinInclusiva': hasta.strftime('%Y%m%d')})
    req = urllib.request.Request(URL + '?' + q, headers={
        'User-Agent': 'LaJugada-piloto/1.1 (uso personal, 2 consultas al dia por juego)',
        'Accept': '*/*'})
    with urllib.request.urlopen(req, timeout=40) as r:
        datos = json.loads(r.read().decode('utf-8'))
    return datos if isinstance(datos, list) else []

def numero(s):
    s = str(s or '').strip().replace('€', '').replace(' ', '')
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    else:
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None

def parsear(jid, it):
    g = JUEGOS[jid]
    comb = str(it.get('combinacion') or '')
    fecha = str(it.get('fecha_sorteo') or '')[:10]
    if not re.match(r'\d{4}-\d{2}-\d{2}$', fecha) or not comb:
        return None
    c = re.search(r'C\(\s*(\d+)\s*\)', comb)
    r = re.search(r'R\(\s*(\d+)\s*\)', comb)
    sueltos = [int(x) for x in re.findall(r'\d+', re.sub(r'[A-Za-z]+\(\s*\d+\s*\)', ' ', comb))]
    nums, extra = sueltos[:g['k']], []
    if jid == 'EMIL':
        extra = sueltos[5:7]
        if len(extra) < 2 and it.get('estrellas'):
            extra = [int(x) for x in re.findall(r'\d+', str(it['estrellas']))][:2]
    elif jid == 'ELGR':
        if r: extra = [int(r.group(1))]
        elif len(sueltos) > 5: extra = [sueltos[5]]
    if len(set(nums)) != g['k'] or len(extra) != g['ek']:
        return None
    return {'fecha': fecha, 'nums': sorted(nums), 'extra': extra,
            'comp': int(c.group(1)) if c else None,
            'reint': int(r.group(1)) if (r and jid != 'ELGR') else None,
            'premios': premios(jid, it.get('escrutinio') or []),
            'texto': comb}

def clave_categoria(jid, tipo):
    t = str(tipo).lower()
    if 'reintegro' in t:
        return 'R'
    if 'especial' in t:
        return 'E'
    m = re.search(r'(\d)\s*\+\s*(\d)', t)
    if m and jid in ('EMIL', 'ELGR'):
        return f'{m.group(1)}+{m.group(2)}'
    m = re.search(r'(\d)\s*aciertos?', t)
    if m:
        n = m.group(1)
        if jid in ('LAPR', 'BONO'):
            return n + ('C' if re.search(r'\+\s*c\b|complementario', t) else '')
        if jid == 'ELGR':
            return f'{n}+' + ('1' if 'clave' in t else '0')
        if jid == 'EMIL':
            e = re.search(r'(\d)\s*estrellas?', t)
            return f'{n}+' + (e.group(1) if e else '0')
    return None

def premios(jid, esc):
    out = {}
    for e in esc if isinstance(esc, list) else []:
        if not isinstance(e, dict):
            continue
        k = clave_categoria(jid, e.get('tipo') or e.get('categoria') or '')
        v = numero(e.get('premio'))
        if k and v is not None:
            out[k] = v
    return out

# ---------------- premios de una apuesta ----------------
def categorias(jid, t, r):
    m = len(set(t['nums']) & set(r['nums']))
    out = []
    if jid in ('LAPR', 'BONO'):
        rein = t.get('reint') is not None and r.get('reint') is not None and t['reint'] == r['reint']
        if m == 6:
            out.append('E' if (jid == 'LAPR' and rein) else '6')
        elif m == 5:
            out.append('5C' if r.get('comp') in t['nums'] else '5')
        elif m >= 3:
            out.append(str(m))
        if rein and 'E' not in out:
            out.append('R')
    elif jid == 'EMIL':
        e = len(set(t['extra']) & set(r['extra']))
        validas = {'5+2','5+1','5+0','4+2','4+1','3+2','4+0','2+2','3+1','3+0','1+2','2+1','2+0'}
        if f'{m}+{e}' in validas:
            out.append(f'{m}+{e}')
    elif jid == 'ELGR':
        e = 1 if t['extra'] == r['extra'] else 0
        if m >= 2:
            out.append(f'{m}+{e}')
        elif e:
            out.append('R')
    return out

# ---------------- estrategias ----------------
def popularidad(a, N):
    a = sorted(a); f = 1.0
    bajos = sum(1 for x in a if x <= 31)
    if bajos == len(a): f *= 1.9
    elif bajos >= len(a) - 1: f *= 1.3
    elif N > 31 and sum(1 for x in a if x > 31) >= 2: f *= 0.75
    run = mx = 1
    for i in range(1, len(a)):
        run = run + 1 if a[i] == a[i-1] + 1 else 1; mx = max(mx, run)
    if mx >= 3: f *= 1.6
    if len({a[i+1]-a[i] for i in range(len(a)-1)}) == 1: f *= 3
    if len({x % 10 for x in a}) <= len(a) - 3: f *= 1.3
    if len({(x-1)//10 for x in a}) <= 2: f *= 1.3
    if sum(1 for x in a if x in (3,7,9,11,13,17,21,23)) >= 3: f *= 1.25
    return f

def elegir(g, desde):
    return sorted(RNG.sample(desde, g['k']))

def combinacion(est, g, hist, cartera):
    todos = list(range(1, g['N'] + 1))
    extra = sorted(RNG.sample(range(g['e0'], g['e0'] + g['EN']), g['ek'])) if g['ek'] else []
    if est == 'fija':
        if not cartera.get('fija'):
            cartera['fija'] = {'nums': elegir(g, todos), 'extra': extra}
        return cartera['fija']['nums'], cartera['fija']['extra']
    if est == 'fechas':
        return elegir(g, list(range(1, 32))), extra
    if est == 'antipop':
        for _ in range(500):
            n = elegir(g, todos)
            if popularidad(n, g['N']) <= 0.8:
                return n, extra
        return n, extra
    if est in ('calientes', 'frias') and sum(hist.values()) > 0:
        orden = sorted(todos, key=lambda x: hist.get(x, 0), reverse=(est == 'calientes'))
        return elegir(g, orden[:12]), extra
    return elegir(g, todos), extra

def pPrimera(g):
    return 1 / (comb(g['N'], g['k']) * (comb(g['EN'], g['ek']) if g['ek'] else 1))

def comb(n, k):
    from math import comb as c
    return c(n, k)

# ---------------- avisos ----------------
def avisar(texto):
    tema = os.environ.get('NTFY_TEMA', '').strip()
    if not tema or os.environ.get('JUGADA_MOCK'):
        return
    try:
        req = urllib.request.Request('https://ntfy.sh/' + urllib.parse.quote(tema), data=texto.encode('utf-8'),
                                     headers={'Title': 'La Jugada - piloto', 'Tags': 'game_die'})
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as e:
        print('Aviso ntfy no enviado:', e)

# ---------------- programa ----------------
def main():
    ahora = dt.datetime.now(TZ) if not os.environ.get('JUGADA_AHORA') else dt.datetime.fromisoformat(os.environ['JUGADA_AHORA']).replace(tzinfo=TZ)
    hoy = ahora.date()
    resultados = leer('resultados.json', {})
    carteras = leer('carteras.json', {'version': VERSION, 'inicio': hoy.isoformat(), 'carteras': []})
    estado = {'version': VERSION, 'actualizado': ahora.isoformat(timespec='minutes'), 'fuentes': {}, 'errores': []}

    # 1. resultados
    crudos, futuros = {}, {}
    for jid in JUEGOS:
        try:
            futuros[jid] = descargar(jid, hoy, hoy + dt.timedelta(days=8), celebrados=False)
        except Exception:
            futuros[jid] = []
        dias = 10 if resultados.get(jid) else 70
        try:
            lista = descargar(jid, hoy - dt.timedelta(days=dias), hoy)
            crudos[jid] = lista
            nuevos = 0
            for it in lista:
                p = parsear(jid, it)
                if p:
                    resultados.setdefault(jid, {})
                    if p['fecha'] not in resultados[jid] or (p['premios'] and not resultados[jid][p['fecha']].get('premios')):
                        nuevos += 1
                    resultados[jid][p['fecha']] = p
            estado['fuentes'][jid] = {'ok': True, 'recibidos': len(lista), 'nuevos': nuevos}
            if lista and not any(parsear(jid, it) for it in lista):
                estado['errores'].append(f'{jid}: llegaron datos pero no se entienden. Muestra: ' + json.dumps(lista[0], ensure_ascii=False)[:400])
        except Exception as e:
            estado['fuentes'][jid] = {'ok': False}
            estado['errores'].append(f'{jid}: no se pudieron bajar resultados ({type(e).__name__}: {e})')
        if jid in resultados:  # guardar solo los 150 últimos sorteos
            resultados[jid] = dict(sorted(resultados[jid].items())[-150:])

    # 1b. Lotería Nacional (jueves, sábados, Navidad, El Niño...): se guarda tal cual llega para preparar la comprobación de décimos
    ln, ln_fut = [], []
    try:
        ln = descargar('LNAC', hoy - dt.timedelta(days=40), hoy)
        try:
            ln_fut = descargar('LNAC', hoy, hoy + dt.timedelta(days=20), celebrados=False)
        except Exception:
            ln_fut = []
        estado['fuentes']['LNAC'] = {'ok': True, 'recibidos': len(ln), 'proximos': len(ln_fut)}
    except Exception as e:
        estado['fuentes']['LNAC'] = {'ok': False}
        estado['errores'].append(f'LNAC: no se pudieron bajar resultados ({type(e).__name__}: {e})')

    # carteras: una por juego y estrategia
    existentes = {c['id'] for c in carteras['carteras']}
    for jid, g in JUEGOS.items():
        for est, nom in ESTRATEGIAS:
            cid = f'{jid}-{est}'
            if cid not in existentes:
                carteras['carteras'].append({'id': cid, 'juego': jid, 'juego_nombre': g['n'], 'estrategia': est,
                                             'nombre': nom, 'inicial': CAPITAL, 'apostado': 0.0, 'ganado': 0.0, 'n': 0,
                                             'aciertos': {}, 'apuestas': []})

    # 2. comprobar pendientes
    resumen = []
    for c in carteras['carteras']:
        jid = c['juego']
        for a in c['apuestas']:
            if a['estado'] != 'pendiente':
                continue
            r = resultados.get(jid, {}).get(a['fecha'])
            if not r:
                vieja = (hoy - dt.date.fromisoformat(a['fecha'])).days > 10
                if vieja:
                    a['estado'] = 'sin datos'
                continue
            cats = categorias(jid, a, r)
            falta = [k for k in cats if k not in r['premios']]
            if falta and (hoy - dt.date.fromisoformat(a['fecha'])).days <= 7:
                continue  # el escrutinio aún no está publicado; se mira mañana
            a['cats'] = cats
            a['premio'] = round(sum(r['premios'].get(k, 0) for k in cats), 2)
            a['estado'] = 'resuelta'
            c['ganado'] = round(c['ganado'] + a['premio'], 2)
            for k in cats:
                c['aciertos'][k] = c['aciertos'].get(k, 0) + 1
            if a['premio'] > 0:
                resumen.append(f"{c['juego_nombre']} · {c['nombre']}: {', '.join(cats)} → {a['premio']:.2f} €")
        c['apuestas'] = c['apuestas'][-80:]

    # 3. apostar en el próximo sorteo (hoy si aún no es de noche, si no mañana)
    objetivo = hoy if ahora.hour < 19 else hoy + dt.timedelta(days=1)
    for c in carteras['carteras']:
        jid = c['juego']; g = JUEGOS[jid]
        if objetivo.weekday() not in g['dias']:
            continue
        if any(a['fecha'] == objetivo.isoformat() for a in c['apuestas']):
            continue
        if c.get('inicial', CAPITAL) - c['apostado'] + c['ganado'] < g['precio']:
            continue  # se ha quedado sin dinero ficticio
        ult = sorted(resultados.get(jid, {}).items())[-50:]
        hist = {}
        for _, r in ult:
            for x in r['nums']:
                hist[x] = hist.get(x, 0) + 1
        nums, extra = combinacion(c['estrategia'], g, hist, c)
        ap = {'id': secrets.token_hex(5), 'fecha': objetivo.isoformat(), 'nums': nums, 'extra': extra,
              'reint': RNG.randrange(10) if jid in ('LAPR', 'BONO') else None,
              'importe': g['precio'], 'estado': 'pendiente', 'cats': [], 'premio': 0}
        c['apuestas'].append(ap)
        c['apostado'] = round(c['apostado'] + g['precio'], 2); c['n'] += 1

    carteras['version'] = VERSION
    carteras['actualizado'] = estado['actualizado']

    # 3b. Lotería Nacional: décimos ficticios
    try:
        import nacional
        resumen += nacional.ejecutar(hoy, ln, ln_fut, carteras, resultados)
    except Exception as e:
        estado['errores'].append(f'Nacional: {type(e).__name__}: {e}')

    # 4. fútbol: apuestas deportivas y Quiniela de práctica que aprenden solas
    try:
        import futbol
        resumen_f = futbol.ejecutar(ahora, carteras, estado, leer, escribir)
    except Exception as e:
        import traceback; traceback.print_exc()
        estado['errores'].append(f'Fútbol: {type(e).__name__}: {e}')
        resumen_f = []

    # 4b. estudio del historial completo de los sorteos (se baja poco a poco la primera vez)
    estudio = leer('historial_estudio.json', {})
    try:
        import historial
        for jid, g in JUEGOS.items():
            H = leer(f'historial/{jid}.json', {})
            if not H.get('completo') or len(H.get('sorteos', [])) < 100:
                H = historial.descargar_historial(jid, g, descargar, H, max_peticiones=40)
            sor = {x[0]: x for x in H.get('sorteos', [])}
            for f, r in resultados.get(jid, {}).items():  # sumar los sorteos nuevos
                sor[f] = [f, r['nums'], r['extra']]
            H['sorteos'] = sorted(sor.values())
            escribir(f'historial/{jid}.json', H)
            if len(H['sorteos']) >= 300:
                e = historial.estudiar(jid, g, H['sorteos'])
                e['completo'] = H.get('completo', False)
                estudio[jid] = e
        estudio['actualizado'] = estado['actualizado']
        escribir('historial_estudio.json', estudio)
    except Exception as e:
        import traceback; traceback.print_exc()
        estado['errores'].append(f'Historial: {type(e).__name__}: {e}')

    # 5. «Qué jugar»: la mejor jugada de cada juego
    try:
        import recomendaciones as rec
        previo = leer('jugar.json', {}).get('sorteos', [])
        jugar = {'actualizado': estado['actualizado'],
                 'sorteos': rec.sorteos(JUEGOS, futuros, crudos, previo, popularidad, combinacion, carteras['carteras'], pPrimera),
                 'nacional': rec.nacional(resultados.get('LNAC_proximos', [])),
                 'futbol': rec.futbol(leer('predicciones.json', {}).get('partidos', []))}
        escribir('jugar.json', jugar)
    except Exception as e:
        import traceback; traceback.print_exc()
        estado['errores'].append(f'Qué jugar: {type(e).__name__}: {e}')
    # Quiniela y Quinigol oficiales de la semana, rellenados solos
    try:
        import quiniela
        jq = {}
        for g in ('LAQU', 'QGOL'):
            try:
                jq[g] = descargar(g, hoy - dt.timedelta(days=1), hoy + dt.timedelta(days=10), celebrados=False)
            except Exception:
                jq[g] = []
        pr = leer('predicciones.json', {})
        qj = quiniela.preparar(jq['LAQU'], jq['QGOL'], pr.get('partidos', []) + pr.get('recientes', []), ahora)
        try:  # jornadas ya jugadas, con los premios oficiales, para comprobar las quinielas
            hechas = descargar('LAQU', hoy - dt.timedelta(days=35), hoy)
            if hechas:
                escribir('muestras/LAQU.json', hechas[:2])
            qj['resultados'] = quiniela.resultados(hechas)
        except Exception as e:
            estado['errores'].append(f'Quiniela (resultados): {type(e).__name__}: {e}')
        escribir('quiniela.json', qj)
    except Exception as e:
        import traceback; traceback.print_exc()
        estado['errores'].append(f'Quiniela: {type(e).__name__}: {e}')

    escribir('resultados.json', resultados)
    escribir('carteras.json', carteras)
    escribir('estado.json', estado)

    sor = [c for c in carteras['carteras']]
    s_ap = sum(c['apostado'] for c in sor); s_g = sum(c['ganado'] for c in sor)
    print(f'Sorteos: apostado {s_ap:.2f} € · ganado {s_g:.2f} € · errores {len(estado["errores"])}')
    for e in estado['errores']:
        print('ERROR', e)
    # resumen diario: solo en la pasada de la noche
    if ahora.hour >= 19 or os.environ.get('JUGADA_RESUMEN'):
        lineas = ['Sorteos (6 estrategias x 4 juegos): ' + f'{s_g - s_ap:+.2f} € en total']
        lineas += resumen[:5]
        lineas += resumen_f
        if estado['errores']:
            lineas.append('⚠ ' + estado['errores'][0][:150])
        avisar('\n'.join(lineas))

if __name__ == '__main__':
    main()
