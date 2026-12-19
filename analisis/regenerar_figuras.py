"""Genera cuatro gráficos desde resultados_reanalisis.json, sin experimentos.
Requiere Matplotlib. Uso: python3 analisis/regenerar_figuras.py
"""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

R=Path(__file__).resolve().parent
D=json.loads((R/'resultados_reanalisis.json').read_text())
OUT=R.parent/'experiments'/'graficos'  # ubicacion unificada de los graficos publicados
plt.rcParams.update({'font.size':11,'axes.titlesize':13,'axes.labelsize':11,'savefig.dpi':200})

def guardar(fig,name):
    fig.tight_layout();fig.savefig(OUT/name,bbox_inches='tight');plt.close(fig)

def main():
    perfiles=['A','B','S','C','D1','D2','D1D2','M','L','G']
    escenarios=sorted({e for v in D['perfiles'].values() for e in v['escenarios']})
    import numpy as np
    vals=np.array([[D['perfiles'][p]['escenarios'].get(e,{}).get('E_exp',float('nan'))
                    for e in escenarios] for p in perfiles])
    fig,ax=plt.subplots(figsize=(9.6,6.4))
    cmap=plt.get_cmap('Greys').copy();cmap.set_bad('#e9e9e9')
    ax.imshow(np.ma.masked_invalid(vals),cmap=cmap,vmin=0,vmax=1,aspect='auto')
    ax.set_xticks(range(len(escenarios)),escenarios)
    ax.set_yticks(range(len(perfiles)),['L*' if p=='L' else p for p in perfiles])
    for y in range(len(perfiles)):
        for x in range(len(escenarios)):
            v=vals[y,x];label='n/a' if np.isnan(v) else f'{v:.2f}'
            ax.text(x,y,label,ha='center',va='center',fontsize=11,
                    color='white' if not np.isnan(v) and v>.65 else 'black')
    ax.set_xticks(np.arange(-.5,len(escenarios),1),minor=True)
    ax.set_yticks(np.arange(-.5,len(perfiles),1),minor=True)
    ax.grid(which='minor',color='white',linewidth=1.2);ax.tick_params(which='minor',length=0)
    ax.set_ylabel('Perfil');ax.set_title('E_exp = bloqueos / ataques evaluados, por escenario y perfil')
    ax.set_xlabel('n/a: perfil no evaluado. L*: ESC-04b conserva un inconcluso en el denominador.')
    guardar(fig,'fig_a_eexp_por_perfil_escenario.png')
    x=D['independencia'];vals=[x['e1'],x['e2'],x['E_ind'],x['E_exp_D1D2']]
    fig,ax=plt.subplots(figsize=(8,5));bs=ax.bar(range(4),vals,color=['.45','.7','.85','.15'],edgecolor='black')
    for b,v,h in zip(bs,vals,['','///','...','xxx']):
        b.set_hatch(h);ax.text(b.get_x()+b.get_width()/2,v+.02,f'{v:.3f}',ha='center')
    ax.set_xticks(range(4),['D1 aislado','D2 aislado','Modelo\nindependiente','D1D2\nobservado'])
    ax.set_ylim(0,1.13);ax.set_ylabel('Proporción de 15 casos XSS')
    ax.set_title('D1/D2: complementariedad en este corpus (Δ = +0,089)')
    guardar(fig,'fig_b_independencia.png')
    lat=D['latencia']['tabla'];ops=list(lat['A']);pos=list(range(len(ops)))
    fig,ax=plt.subplots(figsize=(9,5));w=.36
    ax.bar([i-w/2 for i in pos],[lat['A'][o]['p95_ms'] for o in ops],w,color='.7',edgecolor='black',label='A')
    ax.bar([i+w/2 for i in pos],[lat['C'][o]['p95_ms'] for o in ops],w,color='.2',edgecolor='black',hatch='//',label='C')
    for i,o in enumerate(ops):
        delta=D['latencia']['diferencias_p95'][o]
        ax.text(i,max(lat['A'][o]['p95_ms'],lat['C'][o]['p95_ms'])+2,f'{delta:+.3f} ms',ha='center',fontsize=9)
    ax.set_xticks(pos,['búsqueda','detalle','comentario','cambio de\nestado','editar perfil'])
    ax.set_ylabel('Latencia p95 (ms)');ax.set_ylim(0,90)
    ax.set_title('p95 de A y C: 20 solicitudes por operación, W = 3')
    ax.set_xlabel('Texto sobre barras: diferencia C − A; POST sin seguir redirección');ax.legend()
    guardar(fig,'fig_c_latencia_p95_C_vs_A.png')
    ia=D['ia'];reg=ia['reglas'];med=ia['medias'];amb=ia['repeticiones'][0]['ambiguos']
    fig,axs=plt.subplots(1,2,figsize=(11,4.7),sharey=True)
    for ax,tit,r,i in [(axs[0],'Total: 113 eventos',reg,med),(axs[1],'Grupo construido: 12 eventos',{'recall':0,'FPR':1,'F1':0},amb)]:
        ks=['recall','FPR','F1'];ps=range(3)
        ax.bar([j-.18 for j in ps],[r[k] for k in ks],.36,color='.2',edgecolor='black',label='Reglas')
        ax.bar([j+.18 for j in ps],[i[k] for k in ks],.36,color='.8',edgecolor='black',hatch='//',label='IA: media de 3')
        for j,k in enumerate(ks):
            ax.text(j-.18,r[k]+.02,f'{r[k]:.2f}',ha='center',fontsize=9)
            ax.text(j+.18,i[k]+.02,f'{i[k]:.2f}',ha='center',fontsize=9)
        ax.set_xticks(list(ps),ks);ax.set_ylim(0,1.14);ax.set_title(tit)
    axs[0].set_ylabel('Valor de la métrica');axs[0].legend(fontsize=9,loc='upper right')
    fig.suptitle('Clasificación de eventos: reglas e IA (no equivale a calidad de recomendaciones)')
    guardar(fig,'fig_d_reglas_vs_ia.png')
    print('Cuatro gráficos regenerados desde el reanálisis; ninguna ejecución de PoC/IA.')
if __name__=='__main__':main()
