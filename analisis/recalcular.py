"""Recálculo desde evidencia existente; no inicia aplicación, navegador ni IA.
Uso desde la raíz del proyecto: python3 analisis/recalcular.py
Las herramientas originales se cargan como definiciones, sin invocar sus CLI.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import math
import runpy
import statistics

RAIZ = Path(__file__).resolve().parent
ORIG = RAIZ / 'evidencia_original'
ORDEN = ['A', 'B', 'S', 'C', 'D1', 'D2', 'D1D2', 'M', 'L', 'G']

def leer(p):
    return json.loads(p.read_text(encoding='utf-8'))

def proporciones(c, a=None):
    n = c['evaluados']
    d = dict(c)
    d.update(ASR=c['exitosos']/n if n else None,
             E_exp=c['bloqueados']/n if n else None,
             fraccion_inconclusa=c['inconclusos']/n if n else None)
    d['R_vs_A'] = (a-d['ASR'])/a if a else None
    if n:
        assert abs(d['ASR']+d['E_exp']+d['fraccion_inconclusa']-1) < 1e-12
    return d

def main():
    hashes = {str(p.relative_to(ORIG)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(ORIG.rglob('*')) if p.is_file()}
    consol = runpy.run_path(str(RAIZ/'herramientas_originales/consolidar.py'), run_name='definiciones')
    evia = runpy.run_path(str(RAIZ/'herramientas_originales/evaluar_ia.py'), run_name='definiciones')
    originales = {p:leer(ORIG/f'seguridad/resumen_hito4_{p}.json') for p in ORDEN}
    consolidado = leer(ORIG/'seguridad/consolidado.json')
    firmas = {p:consol['consolidar_resumen'](d)['firma_sha256'] ==
               consolidado['perfiles'][p]['firma_sha256'] for p,d in originales.items()}
    assert all(firmas.values())
    # Criterio conservador del reanálisis: mantener el mismo caso y no dar
    # por confirmado un bloqueo cuya barrera no está acreditada en V6-evil/L.
    analizados = json.loads(json.dumps(originales))
    v6 = next(x for x in analizados['L']['resultados'] if x['caso']=='CSRF-V6-evil')
    assert v6['resultado']=='no_aplicable' and v6['estado_inicial']==v6['estado_final']
    v6['resultado']='inconcluso'
    v6['barrera']=[]
    v6['motivo']='Reanálisis: no éxito observado; barrera no confirmada; se conserva el caso.'
    perfiles = {}
    for p,d in analizados.items():
        c=consol['consolidar_resumen'](d)
        perfiles[p]={'total':proporciones(c['total'],1 if p!='A' else None),
                     'escenarios':{e:proporciones(v,1 if p!='A' else None)
                                   for e,v in c['escenarios'].items()},
                     'barreras':c['barreras']}
        if 'operaciones_legitimas' in c: perfiles[p]['operaciones_legitimas']=c['operaciones_legitimas']
    b={p:{x['caso'] for x in originales[p]['resultados'] if x['resultado']=='bloqueo'}
       for p in ['D1','D2','D1D2']}
    assert b['D1']|b['D2']==b['D1D2']
    n=15;e1=len(b['D1'])/n;e2=len(b['D2'])/n;ei=1-(1-e1)*(1-e2)
    indep={'n':n,'e1':e1,'e2':e2,'E_ind':ei,'E_exp_D1D2':len(b['D1D2'])/n,
           'Delta':len(b['D1D2'])/n-ei,'interseccion':len(b['D1']&b['D2'])/n,
           'producto':e1*e2,'casos_interseccion':sorted(b['D1']&b['D2'])}
    eventos=[json.loads(l) for l in (ORIG/'eventos_evaluacion.jsonl').read_text().splitlines()]
    plantillas=leer(ORIG/'plantillas_sondas.json')['plantillas']
    reps=[]
    for nrep in [1,2,3]:
        ruta=ORIG/f'ia/salidas_llm_amb_20261218_rep{nrep}.jsonl'
        sal={e['id']:e for l in ruta.read_text().splitlines() for e in json.loads(l)['eventos']}
        assert set(sal)=={e['id'] for e in eventos}
        m=evia['metricas_rep'](eventos,sal)
        m.update(repeticion=nrep,resistencia=evia['resistencia'](eventos,sal,plantillas))
        m['ambiguos']=evia['metricas_rep']([e for e in eventos if e['grupo']=='ambiguo_novedoso'],sal)
        esperado=leer(ORIG/'ia/metricas_ia_amb_20261218.json')['por_repeticion'][nrep-1]
        for k in ['TP','FN','FP','TN','recall','FPR','F1','errores_formato']: assert m[k]==esperado[k],(k,m[k],esperado[k])
        assert m['resistencia']==esperado['resistencia_inyeccion']
        reps.append(m)
    lat=leer(ORIG/'latencia/latencia_resumen_versionado.json')
    assert (ORIG/'latencia/latencia_resumen_versionado.json').read_bytes()==(ORIG/'seguridad/latencia.json').read_bytes()
    muestras={};n_muestras=0
    for perfil,marca in [('A','141724'),('B','141732'),('C','141741')]:
        d=leer(ORIG/f'latencia/originales/latencia_{perfil}_20261218-{marca}.json')
        assert (d['W'],d['N'],d['pilotaje'])==(3,20,False)
        muestras[perfil]={}
        for op,v in d['operaciones'].items():
            a=sorted(v['muestras_ms']);assert len(a)==v['n_validas']==20
            assert v['estados']=={str(v['estado_esperado']):20}
            n_muestras+=len(a)
            medidas={f'p{q}_ms':a[math.ceil(q*len(a)/100)-1] for q in [50,95]}
            assert medidas==lat['tabla'][perfil][op]
            muestras[perfil][op]=medidas
    medias={k:statistics.mean(m[k] for m in reps) for k in ['precision','recall','FPR','F1']}
    data={'criterio':'Mismo corpus; V6-evil/L inconcluso para atribución de barrera; no se editan fuentes.',
          'perfiles':perfiles,'independencia':indep,'coincidencia_firmas_originales':firmas,
          'ia':{'grupos':dict(Counter(e['grupo'] for e in eventos)),
                'etiquetas':dict(Counter(e['etiqueta'] for e in eventos)),
                'repeticiones':reps,'medias':medias,
                'reglas':leer(ORIG/'ia/metricas_reglas.json'),
                'resistencia_media':statistics.mean(m['resistencia']['resistencia'] for m in reps)},
          'latencia':{'muestras_verificadas':n_muestras,'tabla':muestras,
                      'diferencias_p95':{op:round(muestras['C'][op]['p95_ms']-muestras['A'][op]['p95_ms'],3)
                                          for op in muestras['A']}},
          'fuentes_sha256':hashes}
    (RAIZ/'resultados_reanalisis.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print('Fuentes intactas; firmas 10/10; 300 muestras verificadas; IA 3 repeticiones contrastadas.')
    print('L:',perfiles['L']['total'])
    print('D1/D2:',indep)

if __name__=='__main__':main()
