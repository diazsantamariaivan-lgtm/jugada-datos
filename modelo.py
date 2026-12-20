"""Modelo propio de La Jugada para fútbol (el "cerebro" del piloto).

1. Fuerza de cada equipo (ataque y defensa) a partir de los goles, con más peso a lo reciente
   (modelo de Poisson con ventaja de campo, ajustado semana a semana por liga).
2. Goles esperados de cada partido -> probabilidad de 1, X, 2 y de cada marcador.
3. Combinación aprendida: mezcla la opinión del modelo con la de las casas de apuestas con los pesos
   que mejor acertaron en partidos que NO usó para aprender (validación honesta).
Si la mezcla no mejora a las cuotas, usa solo las cuotas: no se engaña a sí mismo.
"""
import math, datetime as dt
import numpy as np

SEMIVIDA = 180.0   # días: un partido de hace 6 meses pesa la mitad
MAXG = 10

def _pois(l):
    k = np.arange(MAXG + 1)
    lg = np.array([math.lgamma(i + 1) for i in k])
    return np.exp(-l + k * math.log(max(l, 1e-9)) - lg)

def probs_goles(lh, la):
    """Matriz de marcadores y 1X2. Corrección de Dixon-Coles para 0-0, 1-0, 0-1 y 1-1."""
    M = np.outer(_pois(lh), _pois(la))
    rho = -0.06
    M[0, 0] *= 1 - lh * la * rho; M[0, 1] *= 1 + lh * rho; M[1, 0] *= 1 + la * rho; M[1, 1] *= 1 - rho
    M /= M.sum()
    return M, [float(np.tril(M, -1).sum()), float(np.trace(M)), float(np.triu(M, 1).sum())]

def ajustar_fuerzas(partidos, hasta, iters=60):
    """partidos: lista de dicts con fecha (date), local, visit, gl, gv. Devuelve parámetros o None."""
    P = [m for m in partidos if m['fecha'] < hasta]
    if len(P) < 60:
        return None
    eq = sorted({m['local'] for m in P} | {m['visit'] for m in P}); ix = {e: i for i, e in enumerate(eq)}
    n = len(eq)
    h = np.array([ix[m['local']] for m in P]); a = np.array([ix[m['visit']] for m in P])
    gh = np.array([m['gl'] for m in P], float); ga = np.array([m['gv'] for m in P], float)
    w = np.array([0.5 ** ((hasta - m['fecha']).days / SEMIVIDA) for m in P])
    att = np.zeros(n); de = np.zeros(n); mu = math.log(max(gh.mean() * 0.5 + ga.mean() * 0.5, 0.3)); home = 0.25
    for _ in range(iters):  # ascenso por coordenadas (rápido y estable)
        lh = np.exp(mu + home + att[h] - de[a]); la = np.exp(mu + att[a] - de[h])
        num = np.bincount(h, w * gh, n) + np.bincount(a, w * ga, n)
        den = np.bincount(h, w * lh, n) + np.bincount(a, w * la, n)
        att += 0.7 * np.log((num + 1) / (den + 1)); att -= att.mean()
        lh = np.exp(mu + home + att[h] - de[a]); la = np.exp(mu + att[a] - de[h])
        num = np.bincount(a, w * gh, n) + np.bincount(h, w * ga, n)
        den = np.bincount(a, w * lh, n) + np.bincount(h, w * la, n)
        de -= 0.7 * np.log((num + 1) / (den + 1)); de -= de.mean()
        lh = np.exp(mu + home + att[h] - de[a]); la = np.exp(mu + att[a] - de[h])
        home += 0.7 * math.log((np.sum(w * gh) + 1) / (np.sum(w * lh) + 1))
        mu += 0.7 * math.log((np.sum(w * (gh + ga)) + 1) / (np.sum(w * (lh + la)) + 1))
    jug = np.bincount(h, None, n) + np.bincount(a, None, n)
    return {'ix': ix, 'att': att, 'de': de, 'mu': mu, 'home': home, 'jug': jug}

def predecir(F, local, visit):
    if not F or local not in F['ix'] or visit not in F['ix']:
        return None
    i, j = F['ix'][local], F['ix'][visit]
    if F['jug'][i] < 6 or F['jug'][j] < 6:
        return None
    lh = math.exp(F['mu'] + F['home'] + F['att'][i] - F['de'][j])
    la = math.exp(F['mu'] + F['att'][j] - F['de'][i])
    M, p = probs_goles(lh, la)
    return {'lh': lh, 'la': la, 'p': p, 'M': M}

# ---------------- combinación aprendida ----------------
def _softmax(Z):
    Z = Z - Z.max(axis=1, keepdims=True); E = np.exp(Z); return E / E.sum(axis=1, keepdims=True)

def _feats(pm, pd):
    lm = np.log(np.clip(pm, 1e-6, 1)); ld = np.log(np.clip(pd, 1e-6, 1))
    return lm, ld

def ajustar_mezcla(pm, pd, y, iters=400, lr=0.5):
    """Aprende: log p = a*log(cuotas) + b*log(modelo) + sesgo(1,X,2). Gradiente sobre la verosimilitud."""
    lm, ld = _feats(pm, pd); n = len(y)
    a, b = 1.0, 0.0; s = np.zeros(3); Y = np.eye(3)[y]
    for _ in range(iters):
        P = _softmax(a * lm + b * ld + s); G = (P - Y) / n
        a -= lr * float((G * lm).sum()); b -= lr * float((G * ld).sum()); s -= lr * G.sum(axis=0); s -= s.mean()
    return {'a': a, 'b': b, 's': s.tolist()}

def mezclar(W, pm, pd):
    if pd is None or W is None:
        return list(pm)
    z = W['a'] * np.log(np.clip(pm, 1e-6, 1)) + W['b'] * np.log(np.clip(pd, 1e-6, 1)) + np.array(W['s'])
    z = np.exp(z - z.max()); return (z / z.sum()).tolist()

def logloss(P, y):
    P = np.clip(np.asarray(P), 1e-9, 1); return float(-np.mean(np.log(P[np.arange(len(y)), y])))

def acierto(P, y):
    return float(np.mean(np.argmax(np.asarray(P), axis=1) == np.asarray(y)))

def entrenar(por_liga, hoy):
    """por_liga: {div: [partido con fecha, local, visit, gl, gv, o, pm (o None), ...]}.
    Calcula la opinión del modelo de cada partido SIN mirar ese partido (ajuste semanal hacia delante),
    aprende la mezcla con el 70 % más antiguo y la examina con el 30 % más reciente."""
    filas = []
    for div, P in por_liga.items():
        P = sorted(P, key=lambda m: m['fecha'])
        if len(P) < 120:
            continue
        lunes = sorted({m['fecha'] - dt.timedelta(days=m['fecha'].weekday()) for m in P})
        F = None
        for k, semana in enumerate(lunes):
            if k % 1 == 0:
                F = ajustar_fuerzas(P, semana, iters=40)
            fin = semana + dt.timedelta(days=7)
            for m in P:
                if semana <= m['fecha'] < fin:
                    pr = predecir(F, m['local'], m['visit'])
                    m['pd'] = pr['p'] if pr else None
        filas += [m for m in P if m.get('pd') and m.get('pm')]
    filas.sort(key=lambda m: m['fecha'])
    res = {'partidos_examen': 0}
    if len(filas) < 400:
        res['W'] = None; return res
    corte = int(len(filas) * 0.7)
    tr, te = filas[:corte], filas[corte:]
    pm = lambda L: np.array([m['pm'] for m in L]); pd = lambda L: np.array([m['pd'] for m in L]); yy = lambda L: np.array([m['o'] for m in L])
    W = ajustar_mezcla(pm(tr), pd(tr), yy(tr))
    Pmix = np.array([mezclar(W, a, b) for a, b in zip(pm(te), pd(te))])
    res.update({
        'partidos_aprende': len(tr), 'partidos_examen': len(te),
        'examen': {
            'cuotas': {'logloss': logloss(pm(te), yy(te)), 'acierto': acierto(pm(te), yy(te))},
            'modelo': {'logloss': logloss(pd(te), yy(te)), 'acierto': acierto(pd(te), yy(te))},
            'mezcla': {'logloss': logloss(Pmix, yy(te)), 'acierto': acierto(Pmix, yy(te))},
        }})
    mejora = res['examen']['cuotas']['logloss'] - res['examen']['mezcla']['logloss']
    res['mejora'] = mejora
    # pesos finales con todos los datos, pero solo se usan si en el examen mejoró a las cuotas
    Wf = ajustar_mezcla(pm(filas), pd(filas), yy(filas))
    res['W'] = Wf if mejora > 0 else None
    res['pesos'] = {'cuotas': round(Wf['a'], 3), 'modelo': round(Wf['b'], 3)}
    return res
