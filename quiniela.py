"""Quiniela y Quinigol oficiales de cada semana, rellenados solos con el cerebro.
Lee los partidos de la jornada de Loterías, los busca entre los partidos con cuotas y probabilidades
(predicciones.json) y propone la columna más probable, un boleto con dobles y triples y el pleno al 15."""
import difflib, math, re, unicodedata, datetime as dt

ALIAS = {  # nombre de Loterías (normalizado) -> nombre de la fuente de cuotas (normalizado)
    'at madrid': 'ath madrid', 'atletico madrid': 'ath madrid', 'atletico': 'ath madrid',
    'athletic club': 'ath bilbao', 'athletic': 'ath bilbao', 'deportivo': 'la coruna', 'dep coruna': 'la coruna',
    'sporting': 'sp gijon', 'sporting gijon': 'sp gijon', 'r oviedo': 'oviedo', 'real oviedo': 'oviedo',
    'rayo vallecano': 'vallecano', 'rayo': 'vallecano', 'real sociedad': 'sociedad', 'r sociedad': 'sociedad',
    'espanyol': 'espanol', 'racing santander': 'santander', 'racing': 'santander', 'real zaragoza': 'zaragoza',
    'r zaragoza': 'zaragoza', 'r valladolid': 'valladolid', 'real valladolid': 'valladolid', 'r betis': 'betis',
    'real betis': 'betis', 'r madrid': 'real madrid', 'r mallorca': 'mallorca', 'cultural leonesa': 'cultural leonesa',
    'r racing club': 'santander', 'celta vigo': 'celta', 'r celta': 'celta', 'ud las palmas': 'las palmas',
    'man city': 'man city', 'manchester city': 'man city', 'manchester utd': 'man united', 'manchester united': 'man united',
    'inter': 'inter', 'inter milan': 'inter', 'ac milan': 'milan', 'bayern munich': 'bayern munich', 'b munich': 'bayern munich',
    'psg': 'paris sg', 'paris saint germain': 'paris sg',
}

def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'\([^)]*\)', ' ', s).replace('.', ' ').replace('-', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    return ALIAS.get(s, s)

def parecido(a, b):
    a, b = norm(a), norm(b)
    if a == b:
        return 1.0
    if a and b and (a in b or b in a):
        return 0.9
    return difflib.SequenceMatcher(None, a, b).ratio()

def buscar(local, visit, fecha, preds):
    """Partido de predicciones que corresponde a uno de la Quiniela (mismos equipos y fecha cercana)."""
    mejor, score = None, 0.0
    for m in preds:
        try:
            h, a = m['partido'].split(' - ', 1)
        except ValueError:
            continue
        if fecha and abs((dt.date.fromisoformat(m['fecha']) - fecha).days) > 2:
            continue
        sc = min(parecido(local, h), parecido(visit, a))
        if sc > score:
            mejor, score = m, sc
    return (mejor, score) if score >= 0.72 else (None, score)

def _pois(l, k):
    return math.exp(-l) * l ** k / math.factorial(k)

def cubos(l):
    p = [_pois(l, 0), _pois(l, 1), _pois(l, 2)]
    return p + [max(0.0, 1 - sum(p))]

GL = ['0', '1', '2', 'M']
SIG = ['1', 'X', '2']

def marcador_probable(lh, la, n=3):
    H, A = cubos(lh), cubos(la)
    r = sorted(((H[i] * A[j], f'{GL[i]}-{GL[j]}') for i in range(4) for j in range(4)), reverse=True)[:n]
    return [{'r': x, 'p': round(p, 4)} for p, x in r]

def boleto(probs, max_cols):
    """Dobles y triples donde más suben las opciones de acertar los 14."""
    orden = [sorted(range(3), key=lambda i: -p[i]) for p in probs]
    nivel = [1] * len(probs); cols = 1
    while True:
        best, bg = -1, 0
        for j, p in enumerate(probs):
            if nivel[j] >= 3:
                continue
            mult = (nivel[j] + 1) / nivel[j]
            if cols * mult > max_cols + 1e-9:
                continue
            cub = sum(p[i] for i in orden[j][:nivel[j]])
            g = math.log((cub + p[orden[j][nivel[j]]]) / cub) / math.log(mult)
            if g > bg:
                best, bg = j, g
        if best < 0:
            break
        cols *= (nivel[best] + 1) / nivel[best]; nivel[best] += 1
    marcas = [orden[j][:nivel[j]] for j in range(len(probs))]
    p14 = 1.0
    for j, p in enumerate(probs):
        p14 *= sum(p[i] for i in marcas[j])
    return {'apuestas': round(cols), 'coste': round(round(cols) * 0.75, 2),
            'marcas': [''.join(SIG[i] for i in sorted(m)) for m in marcas], 'p14': p14}

def _jornada(lista):
    return sorted(lista, key=lambda x: str(x.get('fecha_sorteo', '')))[-1] if lista else None

def _fecha(p):
    try:
        return dt.date.fromisoformat(str(p.get('fecha_completa', ''))[:10])
    except ValueError:
        return None

def preparar(laqu, qgol, preds, ahora):
    out = {'actualizado': ahora.isoformat(timespec='minutes')}
    J = _jornada(laqu)
    if J and J.get('partidos'):
        filas, probs = [], []
        for p in sorted(J['partidos'], key=lambda x: int(x.get('posicion', 0))):
            m, sc = buscar(p.get('local'), p.get('visitante'), _fecha(p), preds)
            pr = m['p'] if m else [0.45, 0.28, 0.27]
            jugado = p.get('signo') if p.get('signo') in SIG else None
            f = {'pos': int(p.get('posicion', 0)), 'local': re.sub(r'\s*\(m\)', '', str(p.get('local'))),
                 'visitante': re.sub(r'\s*\(m\)', '', str(p.get('visitante'))), 'fecha': str(p.get('fecha_completa', ''))[:16],
                 'p': [round(x, 4) for x in pr], 'con_datos': bool(m), 'liga': m['liga'] if m else None,
                 'goles': m.get('goles') if m else None, 'resultado': jugado, 'marcador': p.get('marcador')}
            k = max(range(3), key=lambda i: pr[i]); f['signo'] = SIG[k]; f['prob'] = round(pr[k], 4)
            filas.append(f)
            if f['pos'] <= 14:
                probs.append(pr)
        catorce = [f for f in filas if f['pos'] <= 14]
        p_col = 1.0
        for f in catorce:
            p_col *= f['prob']
        out['quiniela'] = {
            'jornada': J.get('jornada'), 'temporada': J.get('temporada'), 'fecha': str(J.get('fecha_sorteo', ''))[:10],
            'bote': J.get('premio_bote'), 'partidos': filas, 'sin_datos': sum(1 for f in catorce if not f['con_datos']),
            'columna': ''.join(f['signo'] for f in catorce), 'p14_columna': p_col,
            'boletos': {str(n): boleto(probs, n) for n in (2, 8, 16, 32)},
        }
        p15 = next((f for f in filas if f['pos'] == 15), None)
        if p15 and p15.get('goles'):
            out['quiniela']['pleno15'] = marcador_probable(*p15['goles'])
    Q = _jornada(qgol)
    if Q and Q.get('partidos'):
        filas = []
        for p in sorted(Q['partidos'], key=lambda x: int(x.get('posicion', 0))):
            m, sc = buscar(p.get('local'), p.get('visitante'), _fecha(p), preds)
            filas.append({'pos': int(p.get('posicion', 0)), 'local': p.get('local'), 'visitante': p.get('visitante'),
                          'fecha': str(p.get('fecha_completa', ''))[:16], 'con_datos': bool(m and m.get('goles')),
                          'marcadores': marcador_probable(*m['goles']) if m and m.get('goles') else [],
                          'resultado': p.get('signo') if p.get('signo') not in (None, 'None') else None})
        out['quinigol'] = {'jornada': Q.get('jornada'), 'fecha': str(Q.get('fecha_sorteo', ''))[:10], 'bote': Q.get('premio_bote'), 'partidos': filas}
    return out

def _num(x):
    s = str(x or '').replace('€', '').strip()
    if ',' in s and '.' in s:
        s = s.replace('.', '').replace(',', '.')
    else:
        s = s.replace(',', '.')
    try:
        return float(s)
    except ValueError:
        return None

def resultados(laqu):
    """Jornadas ya jugadas: signos oficiales de los 14 partidos, pleno al 15 y premio de cada categoría."""
    out = {}
    for J in laqu or []:
        P = sorted(J.get('partidos') or [], key=lambda x: int(x.get('posicion', 0)))
        signos = [str(p.get('signo') or '').strip().upper() for p in P if int(p.get('posicion', 0)) <= 14]
        if len(signos) != 14 or any(s not in SIG for s in signos):
            continue
        p15 = next((p for p in P if int(p.get('posicion', 0)) == 15), None)
        pleno = re.sub(r'\s+', '', str(p15.get('signo') or '')).upper() if p15 else ''
        premios = {}
        for e in J.get('escrutinio') or []:
            t = str(e.get('tipo') or '').lower(); v = _num(e.get('premio'))
            if v is None:
                continue
            if 'pleno' in t or '15' in t:
                premios['15'] = v
            else:
                m = re.search(r'(1[0-4])', t)
                if m:
                    premios[m.group(1)] = v
        out[str(J.get('jornada'))] = {'jornada': str(J.get('jornada')), 'temporada': J.get('temporada'),
                                      'fecha': str(J.get('fecha_sorteo', ''))[:10], 'signos': ''.join(signos),
                                      'pleno': pleno, 'premios': premios, 'escrutinio_ok': bool(premios)}
    return out
