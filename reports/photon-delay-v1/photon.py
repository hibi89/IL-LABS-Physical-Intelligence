"""Air & sea / two-path experiment. Python 3.11+, standard library only.
Run: python photon.py  (optional --seed 17 --shots 100000 --out run2)
No apparatus is connected. All event-level records are simulations.
"""
import argparse, csv, json, math, random, platform
from pathlib import Path
from math import cos, sin, radians, sqrt, degrees, exp, log, pi, asin

C = 299792458.0
DEFAULT_SEED = 20261230
DEFAULT_SHOTS = 100000

def ocean(w=532.0,T=20.0,S=35.0):
    """Quan & Fry (1995), atmospheric pressure. Lambda in nm, n_air ~ 1.
    Each term of degree -j is multiplied by 1+j in the group index.
    """
    if not (400 <= w <= 700 and 0 <= T <= 30 and 0 <= S <= 35):
        raise ValueError("Outside this demo's seawater model.")
    terms = (1.31405+(1.779e-4-1.05e-6*T+1.6e-8*T*T)*S-2.02e-6*T*T,
             (15.868+0.01155*S-0.00423*T)/w, -4382./w**2, 1.1455e6/w**3)
    return sum(terms),sum((j+1)*t for j,t in enumerate(terms))

def surface(theta,n):
    """s polarization. Power-normalized lossless air-water amplitudes.
    theta measured in degrees from the surface normal in air."""
    i=radians(theta)
    j=asin(sin(i)/n)
    y=cos(i)
    z=n*cos(j)
    return (y-z)/(y+z), 2*sqrt(y*z)/(y+z), degrees(j)

def half_angle(n):
    lo,hi=0.,90.
    for _ in range(66):
        mid=(lo+hi)*.5
        if surface(mid,n)[0]**2 < .5:
            lo=mid
        else:
            hi=mid
    return (lo+hi)/2

def geometry():
    n,g=ocean()
    angle=half_angle(n)
    ar,at,beta=surface(angle,n)
    return dict(model="Quan-Fry 1995, n_air=1, T=20 C, S=35 per mille, wavelength=532 nm",
                phase_index=n,group_index=g,s_from_normal_deg=angle,s_from_surface_deg=90-angle,
                water_from_normal_deg=beta,reflectance=ar**2,transmittance=at**2,
                air_ns_per_m=1e9/C,water_ns_per_m=1e9*g/C,lag_ns_per_m=(g-1)/C*1e9,
                km_equal_arm_for_30ms=.03*C/(g-1)/1e3)

def data():
    """Recalculations from published summary rates, not raw data or our measurements."""
    trig,a,b,ab=148957.1,3455.3,3162.8,2.4 # Eur J Phys, Table 3
    q={'rate_hz_T_TA_TB_TAB':[trig,a,b,ab],'B_given_trigger':b/trig,
       'B_given_trigger_and_A':ab/a,'B_given_trigger_and_no_A':(b-ab)/(trig-a),
       'alpha':ab*trig/(a*b)}
    # Ji et al. (2017), printed polarization correlations in percent. Do not treat
    # them as success probabilities. For orientation only: independent errors.
    rows=[]
    for basis,air,ea,sea,es in [('HV',95.28,.14,94.99,.42),('DA',94.15,.16,94.6,.44),
                               ('CHSH_S',2.6936,.0074,2.6695,.0203)]:
        diff=sea-air
        error=math.hypot(ea,es)
        rows.append(dict(metric=basis,air=air,se_air=ea,sea=sea,se_sea=es,
                         sea_minus_air=diff,quadrature_uncertainty=error,
                         approx_interval_if_independent_1sigma=[diff-1.96*error,diff+1.96*error]))
    return {'heralded':q,'pair':rows}

def wilson(k,n):
    if n==0:
        return [None,None]
    z=1.959963984540054
    h=z*z/n
    p=k/n
    d=z*sqrt(p*(1-p)/n+h/(4*n))
    return [(p+h/2-d)/(1+h),(p+h/2+d)/(1+h)]

def score(name,guess,actual,expected):
    assert len(guess)==len(actual) and len(guess)>0
    cm=[0]*4
    for a,b in zip(guess,actual):
        cm[2*a+b]+=1
    k=cm[0]+cm[3]
    n=len(actual)
    return dict(test=name,hits=k,n=n,accuracy=k/n,model=expected,
                wilson_95=wilson(k,n),pred_true_00_01_10_11=cm)

def write_csv(path,head,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)

def single(N,seed,R,T,out):
    """One excitation in 3 output modes. Order A, B0, B1. B0/B1 form
    an optional balanced splitter at the far end. No other input photons."""
    ar=-sqrt(R)
    at=sqrt(T)
    amps=[ar,at/sqrt(2),1j*at/sqrt(2)]
    p=[abs(a)**2 for a in amps]
    if abs(sum(p)-1)>1e-12: raise ValueError('normalization')
    # The A projection leaves either the vacuum on B, or one excitation.
    rA=random.Random(seed+11)
    A=bytes(int(rA.random()<p[0]) for _ in range(N))
    pred=bytes(1-x for x in A)  # after A time window, before checking B
    # On an empty A record there is no varying predictor for B0 vs B1.
    # Use "B0" every time. Both guesses are frozen before B sampling.
    guess_port=bytes(N)
    rB=random.Random(seed+12)
    # P(B clicks | A) computed by projecting the occupied Fock modes (no loss).
    cond_b=((p[1]+p[2])/(1-p[0]),0.0)
    B=bytes(int(rB.random()<cond_b[a]) for a in A)
    idx=[i for i,v in enumerate(B) if v]
    port=bytes(int(rB.random()<p[2]/(p[1]+p[2])) for _ in idx)
    ans=[score('one_arrival',pred,B,1.),score('one_port',[guess_port[i] for i in idx],port,p[1]/(p[1]+p[2]))]
    write_csv(out/'single.csv',['trial','A','guess_B_any','B_any','guess_port_if_arrives','B_port_blank_if_no_click'],
              ((i+1,A[i],pred[i],B[i],guess_port[i],x) for i,x in enumerate(expand_ports(B,port))))
    diag={'prob_A_B0_B1':p,'A':sum(A),'B':sum(B),'both':sum(a*b for a,b in zip(A,B)),
          'neither':sum(not(a or b) for a,b in zip(A,B)), 'B0':len(port)-sum(port),'B1':sum(port)}
    return ans,diag,deadline(A,B,out,seed)

def expand_ports(mask,ports):
    p=iter(ports)
    for b in mask:
        yield next(p) if b else ''

def pulses(N,seed,R,T,out):
    """Laser pulses. Poisson statistics, independent outputs given pulse intensity.
    A click means at least one photon. Mean input photon numbers before surface.
    """
    results=[]
    for k,(tag,means) in enumerate([('fixed',(2*log(2),)*2),('modulated',(.04,8.))]):
        r=random.Random(seed+21+4*k)
        rA=random.Random(seed+22+4*k)
        rB=random.Random(seed+23+4*k)
        power=bytes(r.getrandbits(1) for _ in range(N))
        pa,pb=([1-exp(-fraction*m) for m in means] for fraction in (R,T))
        A=bytes(int(rA.random()<pa[x]) for x in power)
        pred=A
        B=bytes(int(rB.random()<pb[x]) for x in power)
        expected=sum(a*b+(1-a)*(1-b) for a,b in zip(pa,pb))/2
        results.append(score('laser_'+tag,pred,B,expected))
        # Same optical traces, mismatch by exactly one trial; exclude wraparound.
        a,b=sum(pa)/2,sum(pb)/2
        results.append(score('laser_'+tag+'_shift_one',pred[:-1],B[1:],a*b+(1-a)*(1-b)))
        write_csv(out/('laser_'+tag+'.csv'),['trial','mean_input','A_also_guess','B'],
                  ((i+1,means[x],A[i],B[i]) for i,x in enumerate(power)))
    return results

def rot(theta):
    c,s=cos(radians(theta)),sin(radians(theta))
    return ((c,s),(-s,c))

def joint(alpha,beta):
    """Joint Born probabilities |<a,b|psi->|^2 in two linear polarization bases."""
    return [[(a[0]*b[1]-a[1]*b[0])**2/2 for b in rot(beta)] for a in rot(alpha)]

def singlet(N,seed,out):
    """Separate source. A known pair on each trial, ideal polarization-preserving
    channel. Not the two outputs from the first surface. H=0, V=1."""
    table={b:joint(0.,b) for b in [0.,22.5,45.,90.]}
    pA1=sum(table[0][1])
    rng=random.Random(seed+31)
    A=bytes(int(rng.random()<pA1) for _ in range(N))
    pred=bytes(1-a for a in A) # no late setting available when forecasting
    # Independent choice made after forecasts were frozen. A 90-degree analyser
    # rotation swaps the two detector labels. Same random variates across settings
    # for controlled comparisons. Each row across settings is counterfactual.
    late=random.Random(seed+32)
    hidden=bytes(90*late.getrandbits(1) for _ in range(N))
    rb=random.Random(seed+33)
    u=[rb.random() for _ in range(N)]
    cond={key:[row[1]/sum(row) for row in tab] for key,tab in table.items()}
    results=[]
    cols=[]
    for beta in (0.,22.5,45.,'hidden'):
        choices=hidden if beta=='hidden' else [beta]*N
        B=bytes(int(y<cond[b][a]) for y,b,a in zip(u,choices,A))
        cols.append(B)
        expected=0.5 if beta=='hidden' else cos(radians(beta))**2
        results.append(score('pair_'+str(beta),pred,B,expected))
    results.append(score('pair_wrong_match',pred[:-1],cols[0][1:],.5))
    # Separate active control. B is flipped when the classical A record calls for it.
    # For an ideal local delay buffer, assume a classical path with total latency 560 ns.
    raw=cols[0]
    switched=bytes(b^g for b,g in zip(raw,pred))
    write_csv(out/'pair.csv',['trial','A','guess_B','B_0','B_22.5','B_45','hidden_degrees','B_hidden','B_active_control'],
              zip(range(1,N+1),A,pred,*cols[:3],hidden,cols[3],switched))
    control={'target':'H','raw_H':N-sum(raw),'after_active_control_H':N-sum(switched),
             'N':N,'classical_latency_ns_example':560,'optical_delay_ns_example':800,
             'spare_ns_example':800-560}
    return results,control

def delay(geom,out):
    # Reuse the input records across a pure time translation of B. This is a
    # geometric estimate, not independent Monte Carlo evidence for time invariance.
    scale=geom['lag_ns_per_m']
    rows=[]
    for length in (0,0.1,1,3.3,10,100,.03*1e9/scale):
        rows.append((length,length*geom['air_ns_per_m'],length*geom['water_ns_per_m'],
                     length*scale,length*scale-560))
    write_csv(out/'delay.csv',['equal_length_m','t_A_ns','t_B_ns','B_minus_A_ns','lag_minus_560ns_concept_only'],rows)

def wave(out):
    """Propagate a weak Gaussian wavepacket twice by frequency quadrature.
    No n_group or predicted time shift enters these sums. Integrated centroids
    are a numerical cross-check of the group-index calculation. For one photon,
    squared amplitudes are ensemble densities, not two clicks on one shot.
    """
    import cmath
    f0=C/532e-9
    sigma=70e-12  # standard deviation of the input intensity in time
    theta=half_angle(ocean()[0])
    tones=[]
    for k in range(-75,76):
        df=k*2.0e8
        f=f0+df
        w=C*1e9/f
        n=ocean(w)[0]
        r,t,_=surface(theta,n)
        amp=math.exp(-(2*pi*sigma*df)**2)
        # Drop an arbitrary carrier phase in each arm. Lengths are both 1 m.
        a=amp*r*cmath.exp(2j*pi*df/C)
        b=amp*t*cmath.exp(2j*pi*(f*n-f0*ocean()[0])/C)
        tones.append((-2j*pi*df,a,b))
    trace=[]
    for ps in range(2500,5401,2):
        E_A=E_B=0j
        for omega,a,b in tones:
            phase=cmath.exp(omega*(ps*1e-12))
            E_A+=a*phase
            E_B+=b*phase
        trace.append((ps/1000,abs(E_A)**2,abs(E_B)**2))
    peak=max(max(a,b) for _,a,b in trace)
    write_csv(out/'waveform.csv',['time_ns','A_intensity_rel','B_intensity_rel'],
              ((t,a/peak,b/peak) for t,a,b in trace))
    def center(i):
        s=sum(row[i] for row in trace)
        return sum(row[0]*row[i] for row in trace)/s
    a,b=center(1),center(2)
    return {'sigma_intensity_ps':70,'t_A_ns':a,'t_B_ns':b,
            'centroid_lag_ns':b-a,'sample_period_ps':2,'spectrum_step_MHz':200}

def deadline(A,B,out,seed):
    """Finite time to act on the first record in a hypothetical folded dual
    path. Models one photon prepared at a known time, A clicks registered after
    uniform independent 0.5-1.5 ns electronics latencies, B photon target.
    The delay sweep reuses the same records. Illustrative, not hardware specs.
    """
    g=geometry()
    # Positive latency uses the simulation seed in caller.
    clock=random.Random(seed+70)
    lat=[clock.uniform(.5,1.5) if a else math.inf for a in A]
    counts=[]
    for m in (0.,.25,.5,.75,1.,1.25,1.5,1.75,2.):
        delta=m*g['lag_ns_per_m']
        n_ok=sum(int(d>=delta)==v for d,v in zip(lat,B))
        counts.append((m,delta,n_ok,len(A),n_ok/len(A),.5+.5*min(1.,max(0.,delta-.5))))
    write_csv(out/'deadline.csv',['m','lag_ns','hits','N','score','analytic_uniform_latency'],counts)
    return [dict(m=m,lag_ns=t,score=q,expected=e) for m,t,_,_,q,e in counts]

def experiment(out,N=DEFAULT_SHOTS,seed=DEFAULT_SEED):
    if N<1000: raise ValueError('use 1000 or more trials')
    out=Path(out)
    out.mkdir(exist_ok=True,parents=True)
    g=geometry()
    R,T=g['reflectance'],g['transmittance']
    results,counts,windows=single(N,seed,R,T,out)
    results.extend(pulses(N,seed,R,T,out))
    p,control=singlet(N,seed,out)
    results.extend(p)
    delay(g,out)
    result=dict(kind='standard-model numerical simulation + published summary recalculation',
                physical_experiment=False,python=platform.python_version(),seed=seed,shots=N,
                geometry=g,wave=wave(out),deadline=windows,sim=results,single=counts,feedforward=control,literature=data())
    (out/'results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    write_csv(out/'scores.csv',['test','hits','n','accuracy','model','wilson_low','wilson_high','p0y0','p0y1','p1y0','p1y1'],
              ((d['test'],d['hits'],d['n'],d['accuracy'],d['model'],*d['wilson_95'],*d['pred_true_00_01_10_11']) for d in results))
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shots',type=int,default=DEFAULT_SHOTS)
    parser.add_argument('--seed',type=int,default=DEFAULT_SEED)
    parser.add_argument('--out',type=Path,default=Path('rerun'))
    arg=parser.parse_args()
    print(json.dumps(experiment(arg.out,arg.shots,arg.seed),indent=2))
