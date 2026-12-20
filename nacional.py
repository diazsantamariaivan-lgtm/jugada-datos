"""Lotería Nacional (jueves, sábados, extraordinarios, Navidad, El Niño) para el piloto de La Jugada.
Lee los resultados oficiales, juega décimos ficticios y los comprueba. Los premios principales,
pedrea, terminaciones y reintegros vienen en los datos oficiales. Aproximaciones, centenas y
terminaciones de Navidad se calculan con su programa de premios. Siempre se enlaza la lista oficial."""
import datetime as dt, random, secrets

RNG = random.SystemRandom()
BASE = 'https://www.loteriasyapuestas.es'

def _lista(v):
    return v if isinstance(v, list) else []

def _e(cent):
    try:
        return round(float(cent) / 100, 2)
    except (TypeError, ValueError):
        return 0.0

def parsear(it):
    """Resultado de un sorteo en formato sencillo (premios en € por décimo)."""
    try:
        fecha = str(it.get('fecha_sorteo', ''))[:10]
        p1 = it.get('primerPremio') or {}
        if not fecha or not p1.get('decimo'):
            return None
        def ex(k): return [{'n': str(z.get('decimo')), 'e': _e(z.get('prize'))} for z in _lista(it.get(k)) if z.get('decimo') is not None]
        p2 = it.get('segundoPremio') or {}
        nombre = ' '.join(str(it.get('nombre', '')).split())
        return {'fecha': fecha, 'id': str(it.get('id_sorteo', '')), 'nombre': nombre, 'tipo': it.get('tipoSorteo'),
                'precio': float(it.get('precioDecimo') or 0), 'navidad': 'NAVIDAD' in nombre.upper(),
                'nino': 'NIÑO' in nombre.upper() or 'NINO' in nombre.upper(),
                'primero': {'n': p1['decimo'], 'e': _e(p1.get('prize'))},
                'segundo': {'n': p2.get('decimo'), 'e': _e(p2.get('prize'))} if p2.get('decimo') else None,
                'terceros': ex('tercerosPremios'), 'cuartos': ex('cuartosPremios'), 'quintos': ex('quintosPremios'),
                'cinco': ex('extraccionesDeCincoCifras'), 'cuatro': ex('extraccionesDeCuatroCifras'),
                'tres': ex('extraccionesDeTresCifras'), 'dos': ex('extraccionesDeDosCifras'), 'reint': ex('reintegros'),
                'lista': BASE + str(it.get('urlListadoOficial') or '') if it.get('urlListadoOficial') else None}
    except Exception:
        return None

def premio(num, r):
    """Premio estimado de un décimo (en €) y su explicación."""
    num = str(num).zfill(5); total = 0.0; por = []
    def suma(e, t):
        nonlocal total
        if e > 0:
            total += e; por.append(f'{t}: {e:.2f} €')
    mayores = [('1er premio', r['primero'])] + ([('2º premio', r['segundo'])] if r.get('segundo') else []) + \
              [('3er premio', x) for x in r['terceros']] + [('4º premio', x) for x in r['cuartos']] + \
              [('5º premio', x) for x in r['quintos']] + [('Pedrea', x) for x in r['cinco']]
    exacto = False
    for t, x in mayores:
        if x and x['n'] == num:
            suma(x['e'], t); exacto = True
    if r.get('navidad'):
        n = int(num)
        def vecino(x): return n in ((int(x) - 1) % 100000, (int(x) + 1) % 100000)
        for t, x, e in [('Aproximación al 1º', r['primero'], 2000), ('Aproximación al 2º', r.get('segundo'), 1250)] + \
                       [('Aproximación al 3º', x, 960) for x in r['terceros'][:1]]:
            if x and vecino(x['n']): suma(e, t)
        for t, x in mayores[:1 + bool(r.get('segundo')) + len(r['terceros']) + len(r['cuartos'])]:
            if x and x['n'] != num and x['n'][:3] == num[:3]: suma(100, f'Centena del {t}')
        for t, x in mayores[:1 + bool(r.get('segundo')) + len(r['terceros'])]:
            if x and x['n'] != num and x['n'][-2:] == num[-2:]: suma(100, f'Dos últimas cifras del {t}')
        if not exacto and num[-1] == r['primero']['n'][-1] and num[-2:] != r['primero']['n'][-2:]:
            suma(r['precio'] or 20, 'Reintegro')
    else:
        for k, t in (('cuatro', 'Terminación 4 cifras'), ('tres', 'Terminación 3 cifras'), ('dos', 'Terminación 2 cifras')):
            for x in r[k]:
                if num.endswith(x['n']): suma(x['e'], t)
        if not exacto:
            for x in r['reint']:
                if num.endswith(x['n']): suma(x['e'], 'Reintegro'); break
    return round(total, 2), por

def proximos(lista):
    """Sorteos aún no celebrados: fecha, nombre y precio."""
    out = []
    for it in lista:
        f = str(it.get('fecha_sorteo', ''))[:10]
        try:
            pr = float(it.get('precioDecimo') or 0)
        except ValueError:
            pr = 0
        if f and pr > 0:
            out.append({'fecha': f, 'nombre': ' '.join(str(it.get('nombre', '')).split()), 'precio': pr, 'id': str(it.get('id_sorteo', ''))})
    return sorted(out, key=lambda x: x['fecha'])

def ejecutar(hoy, celebrados, futuros, carteras, resultados):
    """Guarda resultados, comprueba décimos ficticios y compra los de los próximos sorteos (hasta 3 días)."""
    R = resultados.setdefault('LNAC', {})
    for it in celebrados:
        p = parsear(it)
        if p:
            R[p['fecha']] = p
    resultados['LNAC'] = dict(sorted(R.items())[-60:])
    resultados['LNAC_proximos'] = proximos(futuros)
    cs = carteras.setdefault('nacional', [])
    if not cs:
        cs += [{'id': 'LNAC-azar', 'nombre': 'Un décimo al azar en cada sorteo', 'inicial': 1000.0, 'apostado': 0.0, 'ganado': 0.0, 'apuestas': []},
               {'id': 'LNAC-fijo', 'nombre': 'Siempre el mismo número', 'fijo': f'{RNG.randrange(100000):05d}', 'inicial': 1000.0, 'apostado': 0.0, 'ganado': 0.0, 'apuestas': []}]
    resumen = []
    for c in cs:
        for a in c['apuestas']:
            if a['estado'] == 'pendiente' and a['fecha'] in R:
                e, por = premio(a['numero'], R[a['fecha']])
                a.update(estado='resuelta', premio=e, detalle=por); c['ganado'] = round(c['ganado'] + e, 2)
                if e > 0: resumen.append(f"Nacional {a['fecha']}: {a['numero']} → {e:.2f} €")
        for s in resultados['LNAC_proximos']:
            dias = (dt.date.fromisoformat(s['fecha']) - hoy).days
            if 0 <= dias <= 3 and not any(a['fecha'] == s['fecha'] for a in c['apuestas']):
                if c['inicial'] - c['apostado'] + c['ganado'] < s['precio']:
                    continue
                n = c.get('fijo') or f'{RNG.randrange(100000):05d}'
                c['apuestas'].append({'id': secrets.token_hex(4), 'fecha': s['fecha'], 'sorteo': s['nombre'], 'numero': n,
                                      'importe': s['precio'], 'estado': 'pendiente', 'premio': 0.0})
                c['apostado'] = round(c['apostado'] + s['precio'], 2)
        c['apuestas'] = c['apuestas'][-80:]
    return resumen
