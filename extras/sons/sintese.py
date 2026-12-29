"""Sons de narrativa e de percussao feitos por sintese (nenhuma gravacao)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gerar_sons  # noqa: E402
from gerar_sons import T, chiado, em, faixa, sala, solta, tempo, varrer  # noqa: E402

rng = None


def semente(n=2026):
    """mesma semente, mesmo som"""
    global rng
    rng = gerar_sons.rng = np.random.default_rng(n)


def sino_puro(f,d,parciais=((1,1,1),(2.0,.5,1.6),(2.76,.45,2.2),(5.4,.22,4),(8.9,.1,7)),q=2.2):
    t=tempo(d); return sum(a*np.sin(2*np.pi*f*k*t+k)*np.exp(-t*q*w) for k,a,w in parciais)*np.minimum(1,t/.002)


def cascavel():
    d=2.6; t=tempo(d); y=np.zeros(len(t)); x=0.02
    while x<d-.05:
        u=x/d; k=int(.012*T); g=faixa(chiado(.012),3800,12500,2)*np.exp(-tempo(.012)*420)
        i=int(x*T); y[i:i+k]+=g[:len(y)-i]*rng.uniform(.6,1); x+=1/(46+14*min(1,u*3))*rng.uniform(.85,1.15)
    env=np.clip(t/.12,0,1)*(.75+.25*np.sin(2*np.pi*3.1*t))*np.clip((d-t)/.5,0,1)
    return sala((y+.12*faixa(chiado(d),4500,11000)*.35)*env,.25,.06,9000)


def susto():
    d=1.9; t=tempo(d); y=0
    for f in (233.1,247,349.2,370,523.3,554.4,740,784):       # cordas dissonantes, ataque seco
        vib=1+.006*np.sin(2*np.pi*(6.2+f/900)*t)
        fase=2*np.pi*np.cumsum(f*vib)/T; y=y+sum(np.sin(k*fase+k*f)/k**1.1 for k in range(1,9) if f*k<12000)
    y=faixa(y,180,9000,1)*np.minimum(1,t/.006)*np.exp(-t*2.3)
    b=tempo(.9); grave=np.sin(2*np.pi*np.cumsum(48+70*np.exp(-b*20))/T)*np.exp(-b*5)
    return sala(em([(0,y/np.abs(y).max()*.8),(0,grave*.9),(0,faixa(chiado(.12),1500,9000)*np.exp(-tempo(.12)*45)*.5)],d),1.3,.25,6000)


def virada():
    t=tempo(2.6); f=36+74*np.exp(-t*9)
    y=np.sin(2*np.pi*np.cumsum(f)/T)*np.exp(-t*1.9); y=np.tanh(2.4*y)*.8
    y+=faixa(chiado(2.6),90,1100)*np.exp(-t*13)*1.4+faixa(chiado(2.6),700,5000)*np.exp(-t*20)*.4
    y+=.22*sum(np.sin(2*np.pi*f0*t+f0)*np.exp(-t*2.6) for f0 in (110,164.8,220.5,331))
    return sala(solta(y,.6),1.8,.3,2600)


def subida():
    d=3.0; u=tempo(d)/d
    y=varrer(chiado(d),lambda k:300*2**(4.4*k**1.4),.55)*(.05+u**2.3)*1.6
    fase=2*np.pi*np.cumsum(110*2**(2*u**1.5))/T
    y+=sum(np.sin(k*fase*(1+.003*k))/k for k in range(1,7))*u**2.6*.35*(1+.4*np.sin(2*np.pi*np.cumsum(4+16*u)/T))
    y*=np.clip((1-u)/.012,0,1); return sala(y,.5,.1,7000)


def magia():
    ps=[]; esc=[1046.5,1174.7,1318.5,1568,1760,2093,2349,2637,3136,3520,4186]
    for i in range(22): ps.append((.03+i*.055+rng.uniform(0,.02),sino_puro(esc[min(10,int(i/2))]*rng.choice([1,1,1.5]),.7,q=5)*rng.uniform(.25,.6)))
    v=varrer(chiado(1.5),lambda k:1500+6500*k,.4)*np.sin(np.pi*tempo(1.5)/1.5)**2*.5
    return sala(em(ps+[(0,v)],2.1),1.3,.35,11000)


def brilho():
    return sala(em([(0,sino_puro(2637,.9,q=4)*.7),(.07,sino_puro(3951,1.1,q=3.6)*.6),(.15,sino_puro(5274,.9,q=5)*.35)],1.3),1.0,.3,12000)


def engracado():
    t=tempo(.95); f=150+170*np.abs(np.sin(2*np.pi*(9-4*t)*t))*np.exp(-t*1.5)+60*t
    y=sum(np.sin(k*2*np.pi*np.cumsum(f)/T)/k**1.3 for k in range(1,9))*np.exp(-t*3.6)*np.minimum(1,t/.004)
    return sala(y,.3,.08,6000)


def escorregao():
    t=tempo(.8); u=t/.8; f=1500*2**(-2.1*u**1.2); y=(np.sin(2*np.pi*np.cumsum(f*(1+.012*np.sin(2*np.pi*7*t)))/T)+.15*faixa(chiado(.8),800,5000)*.4)*np.sin(np.pi*np.clip(u*1.02,0,1))**.35
    k=tempo(.25); return sala(em([(0,y*.7),(.8,(np.sin(2*np.pi*np.cumsum(60+120*np.exp(-k*40))/T)*np.exp(-k*16)*1.6))],1.1),.35,.1)


def zumbido():
    d=3.4; t=tempo(d); y=np.sin(2*np.pi*3350*t)+.35*np.sin(2*np.pi*3368*t)+.12*np.sin(2*np.pi*6700*t)
    g=tempo(.7); b=np.sin(2*np.pi*np.cumsum(45+50*np.exp(-g*18))/T)*np.exp(-g*7)
    y=y*np.clip(t/.05,0,1)*np.exp(-t*.75)*np.clip((d-t)/1.0,0,1)*.5; return y+np.pad(b*1.1,(0,len(y)-len(b)))


def passagem():
    d=.75; u=tempo(d)/d; y=varrer(chiado(d),lambda k:500+3600*np.sin(np.pi*k)**2,.7,1024)*np.sin(np.pi*u)**2.2
    return sala(y+faixa(chiado(d),60,260)*np.sin(np.pi*u)**3*.9,.3,.08)


def tensao():
    d=6.0; t=tempo(d); y=0
    for f,a in ((41.2,1),(43.7,.7),(82.4,.6),(87.3,.4),(123.5,.22)):
        fase=2*np.pi*f*t; y=y+a*sum(np.sin(k*fase+f*k)/k**1.7 for k in range(1,12))*(1+.35*np.sin(2*np.pi*(.31+f/400)*t+f))
    y=np.tanh(faixa(y,35,1400,1)*.55)*np.clip(t/.5,0,1)*np.clip((d-t)/1.4,0,1); return sala(y,1.4,.2,2200)


def gaviao():
    """grito agudo e rouco que desce, como o de uma ave de rapina"""
    d=1.5; t=tempo(d); u=t/d; f=np.interp(u,[0,.06,.18,.6,1],[2300,3350,3150,2650,2050])*(1+.012*np.sin(2*np.pi*38*t))
    fase=2*np.pi*np.cumsum(f)/T; am=1+.35*np.sin(2*np.pi*62*t+2*np.sin(2*np.pi*9*t))
    y=(np.sin(fase)+.42*np.sin(2*fase+.6)+.2*np.sin(3*fase)+.10*np.sin(1.5*fase))*am
    r=varrer(chiado(d),lambda k:np.interp(k,[0,.18,1],[3600,3500,2300]),.22,1024)*1.1
    e=np.interp(u,[0,.03,.2,.7,1],[0,.9,1,.6,0]); return sala((y*.75+r)*e,1.3,.22,7000)


def terremoto():
    d=5.0; t=tempo(d); e=np.interp(t,[0,.6,1.4,3.4,d],[0,.6,1,.8,0]); tr=1+.5*np.sin(2*np.pi*7.3*t+3*np.sin(2*np.pi*1.1*t))
    y=np.tanh((faixa(chiado(d),28,95)*4+faixa(chiado(d),90,420)*1.1*tr)*e)
    for i in range(46):
        a=rng.uniform(.4,4.3); k=tempo(rng.uniform(.03,.12)); f=rng.uniform(500,2600); p=faixa(rng.normal(0,1,len(k)),f*.6,f*1.7)*np.exp(-k*rng.uniform(40,110)); j=int(a*T); y[j:j+len(p)]+=p[:len(y)-j]*rng.uniform(.1,.55)*np.interp(a,[0,1.4,4.4],[.3,1,.5])
    return sala(y,1.2,.15,1800)


def gigante():
    ps=[]
    for i,a in enumerate((.02,.98,1.94)):
        k=tempo(.9); g=np.sin(2*np.pi*np.cumsum(33+62*np.exp(-k*16))/T)*np.exp(-k*5.2); p=faixa(chiado(.9),50,700)*np.exp(-k*17)*1.3; q=faixa(chiado(.9),900,5200)*(np.exp(-k*11)*.2+.22*np.exp(-((k-.16)/.05)**2))
        ps.append((a,np.tanh(1.9*(g+p+q))*(.86+.07*i)))
    return sala(em(ps,2.9),1.3,.22,1700)


def zabumba():
    def grave(a=1): k=tempo(.42); return a*(np.sin(2*np.pi*np.cumsum(66+58*np.exp(-k*34))/T)*np.exp(-k*9)+faixa(chiado(.42),150,900)*np.exp(-k*75)*.7)
    def bacalhau(a=1): k=tempo(.09); return a*(faixa(chiado(.09),900,5200)*np.exp(-k*62)+.4*np.sin(2*np.pi*410*k)*np.exp(-k*70))
    b=60/112/2; ps=[]
    for c in range(2):
        o=.02+c*b*4; ps+=[(o,grave(1)),(o+1.5*b,bacalhau(.5)),(o+2*b,grave(.55)) if 0 else (o+1.5*b,grave(.8)),(o+3*b,bacalhau(.75))]
    ps.append((.02+8*b,grave(1))); return sala(em(ps,.02+8*b+.6),.45,.12,4000)


def triangulo():
    def ting(d,q,a): 
        k=tempo(d); return a*sum(m*np.sin(2*np.pi*f*k+f)*np.exp(-k*q*w) for f,m,w in ((3120,.8,1),(4710,.6,1.2),(5980,1,1.1),(8230,.7,1.5),(10400,.4,2)))*np.minimum(1,k/.0008)
    b=60/112/4; ps=[]
    for i in range(12): ps.append((.02+i*b,ting(.10,48,.55) if i%4 in(0,1,3) else ting(.5,7,1)))
    ps.append((.02+12*b,ting(1.1,4,1))); return sala(em(ps,.02+12*b+1.15),.4,.08,12000)


def assobio():
    """fiu-fiu de chamar alguem"""
    def fiu(d,pts):
        k=tempo(d); f=np.interp(k/d,[p[0] for p in pts],[p[1] for p in pts]); f=np.convolve(np.pad(f,(600,600),'edge'),np.hanning(1201)/np.hanning(1201).sum(),'valid')[:len(k)]
        e=np.sin(np.pi*np.clip(k/d,0,1))**.45; return (np.sin(2*np.pi*np.cumsum(f)/T)+.05*np.sin(4*np.pi*np.cumsum(f)/T)+.10*varrer(chiado(d),lambda u:np.interp(u,[p[0] for p in pts],[p[1] for p in pts]),.25,1024))*e
    return sala(em([(.02,fiu(.34,[(0,1150),(.5,1500),(1,2250)])),(.46,fiu(.52,[(0,1500),(.35,2150),(1,1050)]))],1.0),.9,.2,6000)


SONS = {"cascavel": cascavel, "susto": susto, "virada": virada, "subida": subida, "magia": magia, "brilho": brilho, "engracado": engracado, "escorregao": escorregao, "zumbido": zumbido, "passagem": passagem, "tensao": tensao, "gaviao": gaviao, "terremoto": terremoto, "passos de gigante": gigante, "zabumba": zabumba, "triangulo": triangulo, "assobio": assobio}
