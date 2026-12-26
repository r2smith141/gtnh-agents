"""A stair up and a level tunnel through Nether rock, dug by one agent along a given way, a second one waiting some steps behind; and back on foot. Written for the way from our Nether shelf to a quartz vein.
Set nether.q (a call: q(order, **args) -> answer) and nether.say before use. The same code on the test server (portal/risetry.py) and on the real trip.

The way is a list of cells for the feet, each beside the last, level or ONE higher; the first is where the digger stands. For each step:
  1. he stands in c, all of c's own cells open since the step before, so nothing is ever dug right over his own head but at the very first step;
  2. before a block is broken: no lava seen beside it, and none seen within 2 of it;
  3. the block is broken from c with `dig`, which never walks nor sets anything; three looks in the next half second;
  4. (one try only to shut it: where lava runs already, he goes back at once and the plug is set there)
     lava behind it, or an open space of more than POCKET cells or with an end that isn't seen: the hole is shut with cobblestone from c, he goes back STEP cells, sets a plug, and all go home;
  5. the floor of the next cell is looked at: loose or slow ground (gravel, sand, soul sand) is taken out and cobblestone set; a small hollow is filled; open space or lava seen within 3 below ends it.
What ends the digging (`why`) is no failure; `ok` says that all are back at the start unhurt."""
import time,math,nether as N
SIDES=((1,0,0),(-1,0,0),(0,0,1),(0,0,-1),(0,1,0),(0,-1,0)); COB=N.COB; POCKET=6; STEP=2
LOOSE=('gravel','sand@','sand'); FLINT='~Flint Pickaxe'; BRONZE='~Bronze Pickaxe'; TORCH='minecraft:torch'
add=lambda a,b:(a[0]+b[0],a[1]+b[1],a[2]+b[2])
wet=lambda v:'lava' in str(v)
air=lambda v:v=='air' or 'torch' in str(v)
ore=lambda v:'blockores' in str(v) or 'quartz_ore' in str(v)
wanted=lambda v:'blockores2@' in str(v) and int(v.split('@')[1])%1000 in(522,22)          # nether quartz and sulfur, small ones and a vein's
vein=lambda v:'blockores2@' in str(v) and int(v.split('@')[1])%1000 in(522,523) and not N.small(int(v.split('@')[1]))
def needs(c,m):
    """The cells to be opened for the step from c to m, the one nearest the eyes first. With a step up also the one over the next step's head, so that it is opened from here and not from under it."""
    a=[(m[0],c[1]+1,m[2])] if m[1]==c[1] else [m]
    a+=[m] if m[1]==c[1] else [(m[0],m[1]+1,m[2])]
    return a
class Dig:
    def __init__(s,n,way,mate=None,secs=900,back=4,lights=6,take=True,on=None):
        s.n=n; s.way=[tuple(w) for w in way]; s.mate=mate; s.secs=secs; s.lights=lights; s.take=take; s.on=on; s.behind=back; s.t0=time.time(); s.i=0; s.open=set(); s.got={}; s.seen={}
        s.h={a:N.S(a)['health'] for a in s.all()}; s.R=dict(ok=False,why=None,steps=0,dug=0,cobble=0,low=dict(s.h),ores=0,shut=0); c=s.way[0]; s.open|={c,add(c,(0,1,0))}; s.inv0=N.inv(n)
    def all(s): return [s.n]+([s.mate] if s.mate else [])
    def box(s,r=6,h=5): return N.box(s.n,r,h)[0]
    def ill(s):
        """Why both go home now, whatever they are at."""
        for a in s.all():
            st=N.S(a); s.R['low'][a]=min(s.R['low'][a],st['health'])
            if st['health']<s.h[a]: return '%s lost health: %s of %s'%(a,st['health'],s.h[a])
            if not st.get('alive',True): return a+' is dead'
        if time.time()-s.t0>s.secs: return 'time'
        near=[(e.get('type'),e.get('distance')) for e in N.q('entities',name=s.n,range=5).get('entities',[]) if e.get('type') not in('EntityPlayerMP','EntityItem','EntityXPOrb')]
        if near: return 'something near: %s'%near[:3]
    def put(s,a,what=COB,tries=3):
        """A block into cell a, from where he stands."""
        for _ in range(tries):
            c=N.cell(s.n); r=N.q('place',name=s.n,at=list(a),what=what,wait=12,**{'from':list(c)}); G=s.box()
            if what==COB and G.get(a)==COB+'@0' or what!=COB and r.get('ok'): s.R['cobble']+=what==COB; return True
        N.say('     ',s.n,'could not set',what,'at',a,str(r.get('error'))[:140],'there is',G.get(a)); return False
    def hollow(s,a,G):
        """The open cells joined to a that he did not dig himself, and whether every end of them is seen."""
        todo=[a]; H={a}
        while todo and len(H)<=POCKET+1:
            k=todo.pop()
            for d in SIDES:
                b=add(k,d); v=G.get(b)
                if b in H or b in s.open or b in s.now: continue
                if v is None or v=='unseen': return len(H),False
                if not N.solid(v) and not ore(v): H.add(b); todo.append(b)
        return len(H)-1,True
    def danger(s,a,G):
        for d in SIDES:
            if wet(G.get(add(a,d))): return 'lava beside %s'%(a,)
        for k,v in G.items():
            if wet(v) and max(abs(k[i]-a[i]) for i in range(3))<=2: return 'lava two from %s, at %s'%(a,k)
    def dig(s,a,tool=FLINT):
        """Opens cell a. None when it is open and nothing is behind it, else why the digging ends; the hole is shut then."""
        for turn in range(10):                                # (gravel comes down into it again)
            G=s.box(); v=G.get(a)
            if air(v): break
            if wet(v): return s.shut(a,'lava in %s'%(a,))
            why=s.danger(a,G)
            if why: return why
            good=ore(v); r=N.q('equip',name=s.n,what=BRONZE if good else tool)
            if not r.get('ok'): N.q('equip',name=s.n,what='TConstruct:pickaxe')
            if wanted(v): s.R['ores']+=1
            r=N.q('dig',name=s.n,at=list(a),ticks=400,wait=25)
            if not r.get('ok'): return 'would not break %s (%s): %s'%(a,v,str(r.get('error'))[:120])
            s.R['dug']+=1
            for _ in range(4):
                G=s.box(4,4); w=[b for b in[a]+[add(a,d) for d in SIDES] if wet(G.get(b))]
                if w: return s.shut(a,'lava behind %s, at %s'%(a,w[0]))
                time.sleep(.13)
        else: return s.shut(a,'loose ground without end over %s'%(a,))
        n_,end=s.hollow(a,s.box())
        if not end or n_>POCKET: return s.shut(a,'open space behind %s (%s)'%(a,'its end is not seen' if not end else '%d cells'%n_))
    def shut(s,a,why):
        s.R['shut']+=1; ok=s.put(a,tries=1); return why+(', shut' if ok else ', NOT SHUT')
    def floor(s,m):
        """The ground of cell m made such as one may stand on, from the cell before it. None or why not."""
        f=(m[0],m[1]-1,m[2]); G=s.box(); v=G.get(f)
        if v in(None,'unseen'): return 'the floor %s is not seen'%(f,)
        if wet(v): return s.shut(m,'lava under %s'%(m,))
        if any(w in v for w in LOOSE):
            why=s.dig(f)
            if why: return why
            v='air'
        if not N.solid(v) and not ore(v):
            s.now|={f}; n_,end=s.hollow(f,s.box())
            if not end or n_>POCKET: return s.shut(m,'open space under %s'%(m,))
            if not s.put(f): return 'no floor under %s'%(m,)
        G=s.box(); thin=[k for k in((f[0],f[1]-j,f[2]) for j in(1,2,3)) if wet(G.get(k)) or G.get(k)=='air' and k not in s.open]
        if thin: return s.shut(m,'the rock under %s is thin: %s at %s'%(m,G.get(thin[0]),thin[0]))
    def to(s,a,k,tries=3):
        """Agent a to the middle of the way's cell k, in legs of four cells."""
        r={}
        while True:
            c=N.cell(a); j=min(range(len(s.way)),key=lambda i:math.dist(s.way[i],c)); 
            if c==s.way[k]: return True
            j=j+max(-4,min(4,k-j)); w=s.way[j]
            r=N.q('goto',name=a,to=[w[0]+.5,w[1],w[2]+.5],range=.4,walk=True,maxFall=1,wait=15)
            if N.cell(a)!=w:
                tries-=1
                if tries<0: s.err='%s stays at %s, wants %s: %s'%(a,N.cell(a),w,str(r.get('error'))[:100]); N.say('     ',s.err); return False
                time.sleep(.4)
    def step(s):
        c,m=s.way[s.i],s.way[s.i+1]; nx=s.way[s.i+2] if s.i+2<len(s.way) else None
        if m[1]-c[1] not in(0,1) or abs(m[0]-c[0])+abs(m[2]-c[2])!=1: return 'the way itself is wrong at %s'%(m,)
        todo=needs(c,m)
        if m[1]>c[1] and add(c,(0,2,0)) not in s.open: todo.append(add(c,(0,2,0)))       # (only at the first step up: later ones are opened a step ahead)
        if nx and nx[1]>m[1]: todo.append((m[0],m[1]+2,m[2]))
        s.now=set(todo)
        for a in todo:
            why=s.dig(a)
            if why: return why
        why=s.floor(m)
        if why: return why
        s.open|=set(todo)
        if N.cell(s.n)!=c: return 'not where he should be: %s, not %s'%(N.cell(s.n),c)
        if not s.to(s.n,s.i+1): return s.err
        s.i+=1; s.R['steps']+=1
        G=s.box(8,6)                                          # what came to light
        for k,v in G.items():
            if ore(v): s.seen[k]=v
        if s.take:
            for a in(m,add(m,(0,1,0))):
                for d in SIDES[:4]:
                    b=add(a,d)
                    if wanted(G.get(b)) and b not in s.open:
                        s.now={b}; why=s.dig(b,BRONZE)
                        if why: return why
                        s.open.add(b); N.say('     ',s.n,'took',G[b],'at',b); time.sleep(.5)
        if s.lights and s.i%s.lights==3:
            N.q('place',name=s.n,at=list(s.way[s.i-1]),what=TORCH,wait=10,**{'from':list(m)})
        if s.mate and s.i-s.behind>=2 and s.i%2==0 and not s.to(s.mate,s.i-s.behind): return s.err
        if [k for k,v in G.items() if vein(v)]: return 'VEIN'
        if s.on: return s.on(s)
    def run(s):
        R=s.R
        try:
            while s.i+1<len(s.way):
                R['why']=s.ill() or s.step()
                if R['why']: break
            else: R['why']='all of it is dug'
        except Exception as e: R['why']='FAULT '+repr(e)[:200]
        R['dug secs']=round(time.time()-s.t0); R['at']=s.way[s.i]
        return s.home()
    def home(s):
        """The mate first, then the digger; a plug behind them where the digging ended for lava or open space."""
        R=s.R; t=time.time(); bad='shut' in str(R['why']).lower(); ok=True
        if s.mate: ok=s.to(s.mate,0)
        if bad and s.i>=STEP and s.to(s.n,s.i-STEP):
            p=s.way[s.i-STEP+1]; R['plug']=[s.put(p),s.put(add(p,(0,1,0)))]
        ok=s.to(s.n,1 if s.mate and s.i else 0) and ok            # (not both in one cell: they push each other out of it)
        for a in s.all(): R['low'][a]=min(R['low'][a],N.S(a)['health'])
        i1=N.inv(s.n); R['got']={k[0].split(':')[-1]+'@%s'%k[1]:v-s.inv0.get(k,0) for k,v in i1.items() if v>s.inv0.get(k,0)}
        R['seen']={str(k):v.split('@')[-1] for k,v in s.seen.items() if wanted(v) or vein(v)}; R['back secs']=round(time.time()-t); R['home']=ok; R['ok']=ok and all(R['low'][a]>=s.h[a] for a in s.all()) and 'NOT SHUT' not in R['why'] and 'FAULT' not in R['why']; return R
def way(start,legs):
    """The cells from start on: legs are (dx, dz, rise, count)."""
    w=[tuple(start)]
    for dx,dz,up,k in legs:
        for _ in range(k): c=w[-1]; w.append((c[0]+dx,c[1]+up,c[2]+dz))
    return w
