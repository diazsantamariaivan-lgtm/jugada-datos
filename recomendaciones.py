"""«Qué jugar»: la mejor jugada de cada juego, calculada cada día por el piloto.
Sorteos: todas las combinaciones tienen la misma probabilidad; se elige la que menos gente juega
(si toca, se reparte menos) y se calcula qué sorteo devuelve más por euro según su bote.
Fútbol: los pronósticos con más probabilidad según el cerebro."""
import math, random

RNG = random.SystemRandom()
R_PREMIOS = {'BONO': (0.55, 0.45), 'LAPR': (0.55, 0.45), 'EMIL': (0.55, 0.50), 'ELGR': (0.55, 0.50)}  # % a premios, parte de 1ª (aprox.)
VENTAS_DEF = {'BONO': 8e6, 'LAPR': 6e6, 'EMIL': 25e6, 'ELGR': 2.5e6}

def reparto(l):
    return 1.0 if l < 1e-9 else (1 - math.exp(-l)) / l

def pop_media(g, popularidad, n=3000):
    return sum(popularidad(sorted(RNG.sample(range(1, g['N'] + 1), g['k'])), g['N']) for _ in range(n)) / n

def num(x):
    try:
        return float(str(x).replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0

def sorteos(JUEGOS, futuros, celebrados, previo, popularidad, combinacion, carteras, pPrimera):
    out = []
    for jid, g in JUEGOS.items():
        prox = sorted([it for it in futuros.get(jid, []) if str(it.get('fecha_sorteo', ''))[:10]], key=lambda x: x['fecha_sorteo'])
        if not prox:
            continue
        it = prox[0]; fecha = str(it['fecha_sorteo'])[:10]
        bote = num(it.get('premio_bote')) or num(it.get('bote'))
        ult = sorted(celebrados.get(jid, []), key=lambda x: str(x.get('fecha_sorteo', '')))
        ventas = num(ult[-1].get('apuestas')) if ult else 0
        ventas = ventas or VENTAS_DEF[jid]
        ant = next((x for x in previo if x.get('jid') == jid and x.get('fecha') == fecha), None)
        if ant:  # la combinación de un sorteo no cambia de un día para otro
            nums, extra = ant['nums'], ant['extra']
        else:
            nums, extra = combinacion('antipop', g, {}, {})
        p = pPrimera(g) / (10 if jid == 'LAPR' else 1)  # en La Primitiva el bote es para 6 aciertos + reintegro
        R, f1 = R_PREMIOS[jid]
        hacienda = 1 - 0.2 * max(0.0, 1 - 40000 / bote) if bote else 1
        pop = popularidad(nums, g['N']); media = pop_media(g, popularidad, 1500)
        devuelve = R * (1 - f1) + (p * bote * hacienda * reparto(ventas * p * pop) / g['precio'] if bote else R * f1)
        cs = [c for c in carteras if c['juego'] == jid and c['apostado'] > 0]
        mejor = max(cs, key=lambda c: (c['ganado'] - c['apostado']) / c['apostado'], default=None)
        out.append({'jid': jid, 'nombre': g['n'], 'fecha': fecha, 'precio': g['precio'], 'bote': bote,
                    'nums': nums, 'extra': extra, 'pop': round(pop, 2), 'menos_gente': round(media / pop, 2),
                    'prob_primera': p, 'devuelve': round(devuelve, 3),
                    'mejor_estrategia': {'nombre': mejor['nombre'], 'devuelto': round(mejor['ganado'] / mejor['apostado'], 3),
                                         'apuestas': mejor['n']} if mejor else None})
    out.sort(key=lambda x: -x['devuelve'])
    return out

def nacional(proximos):
    """Probabilidad aproximada de cobrar algo por décimo según el tipo de sorteo (reintegro incluido)."""
    out = []
    for s in proximos:
        n = s['nombre'].upper()
        if 'NAVIDAD' in n:
            prob, dev = 0.15, 0.70
        elif 'NIÑO' in n:
            prob, dev = 0.33, 0.70
        else:
            prob, dev = 0.13, 0.70
        out.append(dict(s, prob_algo=prob, devuelve=dev))
    return out

def futbol(pred, n=15):
    P = pred or []
    mas = sorted(P, key=lambda m: -m['prob_signo'])[:n]
    val = sorted([m for m in P if max(v or -9 for v in m['valor']) > 0.02], key=lambda m: -max(v or -9 for v in m['valor']))[:n]
    return {'mas_probables': mas, 'con_valor': val}
