"""Estudio del historial de los sorteos: ¿hay algún método que acierte más que el azar?
Baja todos los sorteos oficiales (poco a poco, una vez) y prueba cada método de forma honesta:
en cada sorteo, el método elige sus números SOLO con lo que había salido antes, y se cuenta
cuántos acierta. Se compara con lo que acertaría el azar y se mide si la diferencia es real o suerte."""
import json, math, random, re, time, datetime as dt
from collections import deque

INICIO = {'BONO': 1988, 'LAPR': 1985, 'EMIL': 2004, 'ELGR': 2005}
METODOS = [
    ('azar', 'Al azar'),
    ('calientes50', 'Los más salidos en los últimos 50 sorteos'),
    ('calientes', 'Los más salidos de toda la historia'),
    ('frias50', 'Los menos salidos en los últimos 50 sorteos'),
    ('retrasados', 'Los que más tiempo llevan sin salir'),
    ('repetir', 'Repetir los del último sorteo'),
    ('parejas', 'Los que más salen juntos'),
    ('equilibrada', 'Combinación «típica» (suma y pares/impares habituales)'),
]

def numeros(jid, g, comb):
    sueltos = [int(x) for x in re.findall(r'\d+', re.sub(r'[A-Za-z]+\(\s*\d+\s*\)', ' ', str(comb)))]
    nums = sueltos[:g['k']]
    extra = sueltos[5:7] if jid == 'EMIL' else []
    if jid == 'ELGR':
        r = re.search(r'R\(\s*(\d+)\s*\)', str(comb))
        extra = [int(r.group(1))] if r else (sueltos[5:6] if len(sueltos) > 5 else [])
    if len(set(nums)) != g['k'] or not all(1 <= x <= g['N'] for x in nums):
        return None
    return sorted(nums), extra

def descargar_historial(jid, g, descargar, H, max_peticiones=40):
    """Completa el historial guardado pidiendo medio año cada vez (como mucho max_peticiones por pasada)."""
    sorteos = {x[0]: x for x in H.get('sorteos', [])}
    hecho = set(H.get('tramos', []))
    hoy = dt.date.today(); pet = 0
    for y in range(INICIO[jid], hoy.year + 1):
        for (a, b) in ((f'{y}0101', f'{y}0630'), (f'{y}0701', f'{y}1231')):
            clave = a
            if clave in hecho:
                continue
            if pet >= max_peticiones:
                break
            ini = dt.date(int(a[:4]), int(a[4:6]), int(a[6:]))
            fin = min(dt.date(int(b[:4]), int(b[4:6]), int(b[6:])), hoy)
            if ini > hoy:
                continue
            try:
                lista = descargar(jid, ini, fin); pet += 1; time.sleep(1)
            except Exception:
                pet += 1; continue
            for it in lista:
                f = str(it.get('fecha_sorteo', ''))[:10]; n = numeros(jid, g, it.get('combinacion'))
                if f and n:
                    sorteos[f] = [f, n[0], n[1]]
            if fin < hoy:
                hecho.add(clave)
    H['sorteos'] = sorted(sorteos.values()); H['tramos'] = sorted(hecho)
    H['completo'] = all(f'{y}{m}' in hecho for y in range(INICIO[jid], hoy.year) for m in ('0101', '0701'))
    return H

def _top(score, k, mayor=True):
    orden = sorted(range(1, len(score)), key=lambda x: (-score[x] if mayor else score[x], x))
    return sorted(orden[:k])

def elegir(metodo, g, est, rng):
    k, N = g['k'], g['N']
    if metodo == 'azar' or est['n'] < 30:
        return sorted(rng.sample(range(1, N + 1), k))
    if metodo == 'calientes50':
        return _top(est['ventana'], k)
    if metodo == 'calientes':
        return _top(est['total'], k)
    if metodo == 'frias50':
        return _top(est['ventana'], k, mayor=False)
    if metodo == 'retrasados':
        return _top([-1] + [est['n'] - est['ultima'][x] for x in range(1, N + 1)], k)
    if metodo == 'repetir':
        return list(est['ultimo'])
    if metodo == 'parejas':
        P = est['pares']; i, j = max(((i, j) for i in range(1, N + 1) for j in range(i + 1, N + 1)), key=lambda t: (P[t[0]][t[1]], -t[0]))
        sel = [i, j]
        while len(sel) < k:
            sel.append(max((x for x in range(1, N + 1) if x not in sel), key=lambda x: (sum(P[min(x, y)][max(x, y)] for y in sel), -x)))
        return sorted(sel)
    if metodo == 'equilibrada':
        lo, hi = est['suma_rango']
        for _ in range(300):
            c = sorted(rng.sample(range(1, N + 1), k)); pares = sum(1 for x in c if x % 2 == 0)
            if lo <= sum(c) <= hi and abs(pares - k / 2) <= 1:
                return c
        return c
    return sorted(rng.sample(range(1, N + 1), k))

def estudiar(jid, g, sorteos):
    """Prueba hacia delante: cada método solo ve el pasado. Devuelve el examen y la combinación para el próximo."""
    k, N = g['k'], g['N']; rng = random.Random(12345)
    est = {'n': 0, 'total': [0] * (N + 1), 'ventana': [0] * (N + 1), 'ultima': [-1] * (N + 1), 'ultimo': [],
           'pares': [[0] * (N + 1) for _ in range(N + 1)], 'sumas': deque(maxlen=500), 'suma_rango': (0, 10 ** 6)}
    cola = deque()
    res = {m: {'aciertos': 0, 'tres': 0, 'n': 0} for m, _ in METODOS}
    for f, nums, extra in sorteos:
        if est['n'] >= 100:  # empieza a examinar cuando ya hay historia que mirar
            s = set(nums)
            for m, _ in METODOS:
                ac = len(s.intersection(elegir(m, g, est, rng)))
                r = res[m]; r['aciertos'] += ac; r['n'] += 1; r['tres'] += ac >= 3
        # aprender este sorteo
        est['n'] += 1
        for x in nums:
            est['total'][x] += 1; est['ventana'][x] += 1; est['ultima'][x] = est['n']
        for a in range(len(nums)):
            for b in range(a + 1, len(nums)):
                est['pares'][nums[a]][nums[b]] += 1
        cola.append(nums)
        if len(cola) > 50:
            for x in cola.popleft():
                est['ventana'][x] -= 1
        est['ultimo'] = nums; est['sumas'].append(sum(nums))
        ss = sorted(est['sumas']); est['suma_rango'] = (ss[len(ss) // 4], ss[3 * len(ss) // 4]) if ss else (0, 10 ** 6)
    esperada = k * k / N
    var = k * (k / N) * ((N - k) / N) * ((N - k) / (N - 1))
    metodos = []
    for m, nombre in METODOS:
        r = res[m]
        if not r['n']:
            continue
        media = r['aciertos'] / r['n']; z = (media - esperada) / math.sqrt(var / r['n'])
        metodos.append({'id': m, 'nombre': nombre, 'sorteos': r['n'], 'media': round(media, 4), 'esperada': round(esperada, 4),
                        'diferencia_pct': round((media / esperada - 1) * 100, 2), 'z': round(z, 2), 'veces_3_o_mas': r['tres']})
    metodos.sort(key=lambda x: -x['media'])
    mejor = metodos[0] if metodos else None
    proximo = {m: elegir(m, g, est, random.Random()) for m, _ in METODOS}
    real = bool(mejor and mejor['z'] >= 3 and mejor['id'] != 'azar')
    return {'sorteos': len(sorteos), 'desde': sorteos[0][0] if sorteos else None, 'hasta': sorteos[-1][0] if sorteos else None,
            'metodos': metodos, 'mejor': mejor, 'mejora_real': real, 'combinaciones': proximo,
            'conclusion': ('El método «%s» acierta claramente más que el azar.' % mejor['nombre']) if real else
                          'Ningún método acierta más que el azar de forma clara: las diferencias son suerte.'}
