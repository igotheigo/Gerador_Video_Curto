"""Vinhetas nossas, tocadas com notas avulsas CC0 (VSCO 2 Community Edition, de Samulis, no Freesound)."""
import numpy as np
from gerar_sons import T as S
from gerar_sons import sala, solta, tempo

# {instrumento: {numero no Freesound: altura medida, em notas MIDI}}
NOTAS = {
 "trompete_c": {
  "374115": 67.06
 },
 "trompete_l": {
  "374161": 76.93,
  "374162": 67.06,
  "374169": 73.94
 },
 "trombone_s": {
  "374010": 40.96,
  "374022": 52.99,
  "374029": 49.99,
  "375026": 61.94
 },
 "trombone": {
  "374036": 59.95,
  "374039": 61.94
 },
 "cello": {
  "372815": 47.03,
  "372822": 39.98,
  "372824": 53.06
 },
 "harpa": {
  "373556": 68.86,
  "373560": 82.86,
  "373563": 71.95,
  "373568": 75.95,
  "373573": 79.06
 },
 "glock": {
  "373364": 83.21,
  "373366": 96.72,
  "373368": 90.23,
  "373369": 91.35
 },
 "cello_t": {
  "372842": 47.17
 },
 "pizz": {
  "372715": 50.05,
  "372726": 47.95,
  "372728": 49.89,
  "372734": 43.06,
  "372745": 53.12
 },
 "flauta_c": {
  "373333": 80.86,
  "373336": 83.95
 },
 "flauta_l": {
  "373290": 80.86,
  "373299": 75.95
 }
}
USADAS = []
fonte = None                                     # montar.py liga aqui a funcao que baixa e le um arquivo


def ler(k):
    """a nota sem o silencio do comeco"""
    x = fonte(k)
    e = np.convolve(np.abs(x), np.ones(240) / 240, "same")
    return x[max(0, int(np.argmax(e > e.max() * 0.12)) - 240):] / (np.abs(x).max() + 1e-9)

def nota(b,m,d,g=1.0,solta_s=.12,curva=None):
    k, t = min(NOTAS[b].items(), key=lambda z: abs(z[1] - m)); x = ler(k); USADAS.append(k); n=int(d*S); c=np.zeros(n) if curva is None else np.interp(np.arange(n)/S,*zip(*curva)); pos=np.cumsum(2**((m-t+c)/12)); y=np.interp(pos,np.arange(len(x)),x,right=0)
    y=y/(np.abs(y).max()+1e-9); j=min(n//2,int(solta_s*S)); y[n-j:]*=np.cos(np.linspace(0,np.pi/2,j))**2; return y*g
def junta(ps,eco=1.2,q=.22,br=6000):
    n=max(int(t*S)+len(x) for t,x in ps); y=np.zeros(n)
    for t,x in ps: y[int(t*S):int(t*S)+len(x)]+=x
    return sala(y,eco,q,br)
def tum(g=1,d=.8): k=tempo(d); return solta(np.sin(2*np.pi*np.cumsum(62+38*np.exp(-k*28))/S)*np.exp(-k*6)*g,.1)
def vitoria(): b='trompete_c'; l='trompete_l'; return junta([(0,nota(b,67,.22)),(.15,nota(b,67,.22)),(.30,nota(b,67,.24)),(.45,nota(l,72,.5)),(.45,nota('trombone_s',60,.5,.5)),(.45,tum(.8)),(.93,nota(b,67,.24)),(1.12,nota(l,76,1.3,.9,.35)),(1.12,nota(l,72,1.3,.8,.35)),(1.12,nota(l,67,1.3,.7,.35)),(1.12,nota('trombone_s',48,1.3,.8,.35)),(1.12,tum(1.1))],1.6,.28)
def derrota(): b='trombone'; return junta([(0,nota(b,62,.42)),(.42,nota(b,61,.42)),(.84,nota(b,60,.42)),(1.26,nota(b,59,1.35,1.05,.3,[(0,0),(.5,0),(1.35,-1.2)]))],.9,.16)
def triste(): b='cello'; return junta([(0,nota(b,57,1.15,.85,.3)),(1.0,nota(b,60,1.05,.9,.3)),(1.9,nota(b,59,1.0,.85,.3)),(2.75,nota(b,52,1.9,1,.8)),(0,nota(b,45,2.9,.45,.6)),(2.75,nota(b,40,1.9,.5,.8))],1.8,.3)
def misterio(): h='harpa'; g='glock'; return junta([(a,nota(h,m,1.7,.8,.8)) for a,m in((0,69),(.42,72),(.84,75),(1.26,78),(1.95,77))]+[(a,nota(g,m+12,1.4,.28,.8)) for a,m in((0,69),(.84,75),(1.95,77))]+[(0,nota('cello_t',45,3.3,.35,1.2))],1.8,.3)
def descoberta(): h='harpa'; g='glock'; return junta([(a,nota(h,m,1.5,.8,.7)) for a,m in((0,72),(.13,76),(.26,79),(.39,84))]+[(a,nota(g,m,1.6,.4,.8)) for a,m in((0,84),(.13,88),(.26,91),(.39,96))],1.3,.25,9000)
def sorrateiro(): b='pizz'; e=.27; return junta([(i*e,nota(b,m,.4,g,.2)) for i,m,g in((0,45,1),(1,52,.7),(2,45,.9),(3,51,.7),(4,45,1),(5,50,.7),(6,49,.9),(7,48,.7),(8,45,1.1))],.6,.14)
def flauta(): b=.19; return junta([(.02+a*b,nota('flauta_l' if n>1 else 'flauta_c',m,n*b*1.1+.08,.9,.09)) for a,m,n in((0,79,1),(1,81,1),(2,83,2),(4,85,1),(5,83,1),(6,81,1),(7,79,1),(8,77,2),(10,79,5))],1.2,.22)
def berrante(): return junta([(0,nota('trombone_s',53,3.0,1,.5,[(0,-3.2),(.22,-.4),(.5,0),(2.15,0),(2.4,2),(3,1.6)])),(0,nota('trombone_s',41,3.0,.35,.5,[(0,-3.2),(.22,-.4),(.5,0),(2.15,0),(2.4,2),(3,1.6)]))],2.0,.32,3800)


SONS = dict(vitoria=vitoria, derrota=derrota, triste=triste, misterio=misterio, descoberta=descoberta, sorrateiro=sorrateiro, flauta=flauta, berrante=berrante)
