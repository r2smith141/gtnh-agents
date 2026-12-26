"""A stair up and a level tunnel through Nether rock, dug by one agent along a given way, a second one waiting some steps behind; and back on foot. Written for the way from our Nether shelf to a quartz vein.
Set nether.q (a call: q(order, **args) -> answer) and nether.say before use. The same code on the test server (portal/risetry.py) and on the real trip.

The way is a list of cells for the feet, each beside the last, level or ONE higher; the first is where the digger stands. For each step:
  1. he stands in c, all of c's own cells open since the step before, so nothing is ever dug right over his own head but at the very first step;
  2. before a block is broken: no lava seen beside it, and none seen within 2 of it;
  3. the block is broken from c with `dig`, which never walks nor sets anything; looks one after the other, until every side of the hole has been seen (his eyes go over what is near only twice a second);
  4. lava behind it, or an open space of more than POCKET cells or with an end that isn't seen: the hole is shut with cobblestone from c, one try only, and none where the lava is in it already. Shut or not, he goes back STEP cells at once, the second one before him, sets a plug, and all go home;
  5. the floor of the next cell is looked at: loose or slow ground (gravel, sand, soul sand) is taken out and cobblestone set; a small hollow is filled; open space or lava seen within 3 below ends it.
Lava in the Nether comes on a cell in ten ticks, a cobblestone takes seven, and STEP cells on foot some twenty: lava that starts beside the hole he looks into is five cells off the plug, so forty ticks and more behind.
What ends the digging (`why`) is no failure; `ok` says that all are back at the start unhurt."""
import time,math,nether as N
SIDES=((1,0,0),(-1,0,0),(0,0,1),(0,0,-1),(0,1,0),(0,-1,0)); COB=N.COB; POCKET=6; STEP=4; SLOW=40; SOON=7; CAPS=40
LOOSE=('gravel','sand'); FLINT='~Flint Pickaxe'; BRONZE='~Bronze Pickaxe'; TORCH='minecraft:torch'
add=lambda a,b:(a[0]+b[0],a[1]+b[1],a[2]+b[2])
wet=lambda v:'lava' in str(v).lower()
loose=lambda v:any(w in str(v).lower() for w in LOOSE)          # (Natura's heat sand is written with a capital in places)
air=lambda v:v=='air' or 'torch' in str(v)
ore=lambda v:'blockores' in str(v) or 'quartz_ore' in str(v)
wanted=lambda v:'blockores2@' in str(v) and int(v.split('@')[1])%1000 in(522,22)          # nether quartz and sulfur, small ones and a vein's
vein=lambda v:'blockores2@' in str(v) and int(v.split('@')[1])%1000 in(522,523) and not N.small(int(v.split('@')[1]))
def needs(c,m):
    """The cells to be opened for the step from c to m, the upper one first: whatever comes down over it can then be shut off, and with the lower one open already it would come in over that. With a step up also the one over the next step's head, so that it is opened from here and not from under it."""
    return [(m[0],m[1]+1,m[2]),m]
CAP='cap'
class Dig:
    def __init__(s,n,way,mate=None,secs=900,back=4,lights=6,take=True,on=None):
        s.n=n; s.way=[tuple(w) for w in way]; s.mate=mate; s.secs=secs; s.lights=lights; s.take=take; s.on=on; s.behind=back; s.t0=time.time(); s.i=0; s.open=set(); s.got={}; s.seen={}
        s.h={a:N.S(a)['health'] for a in s.all()}; s.R=dict(ok=False,why=None,steps=0,dug=0,cobble=0,low=dict(s.h),ores=0,shut=0); c=s.way[0]; s.open|={c,add(c,(0,1,0))}; s.inv0=N.inv(n); s.now=set(); s.cut=set(); s.hole=None; s.lit=set(); s.err=None; s.still=False; s.follows=False; s.fell=False; s.took={}; s.aim=0
        G=s.box(); todo=[c]                                   # the open place he stands in, three cells round: it is no find when the first holes join it
        while todo:
            k=todo.pop()
            for d in SIDES:
                b=add(k,d)
                if b not in s.open and max(abs(b[i]-c[i]) for i in range(3))<=3 and G.get(b) not in(None,'unseen') and not wet(G[b]) and not N.solid(G[b]) and not ore(G[b]): s.open.add(b); todo.append(b)
    def all(s): return [s.n]+([s.mate] if s.mate else [])
    def box(s,r=6,h=5): return N.box(s.n,r,h)[0]
    def ill(s):
        """Why both go home now, whatever they are at."""
        for a in s.all():
            st=N.S(a); s.R['low'][a]=min(s.R['low'][a],st['health'])
            if st['health']<s.h[a]: return '%s lost health: %s of %s'%(a,st['health'],s.h[a])
            if not st.get('alive',True): return a+' is dead'
        if time.time()-s.t0>s.secs: return 'time'
        near=[(e.get('type'),e.get('distance')) for e in N.q('entities',name=s.n,range=5).get('entities',[]) if e.get('type') not in('EntityPlayerMP','EntityItem','EntityXPOrb','Item','XPOrb')]
        if near: return 'something near: %s'%near[:3]
    def hurt(s):
        """Why it ends in the midst of a step."""
        for a in s.all():
            h=N.S(a)['health']; s.R['low'][a]=min(s.R['low'][a],h)
            if h<s.h[a]: return '%s lost health: %s of %s'%(a,h,s.h[a])
    def put(s,a,what=COB,tries=3):
        """A block into cell a, from where he stands."""
        for _ in range(tries):
            c=s.way[s.i] if s.still else N.cell(s.n); r=N.q('place',name=s.n,at=list(a),what=what,wait=1.2,**{'from':list(c)}); u=time.time()
            # (Seven ticks where he stands in his cell. Pushed out of it, `place` would walk and dig its way back: that is ended. Still in it, it is the server that is slow.)
            while r.get('running') and r.get('ticks',0)<SLOW and time.time()-u<10 and 'breaking' not in str(r.get('doing')) and N.cell(s.n)==c: r=N.q('wait',name=s.n,wait=.3)
            if r.get('running'): N.q('stop',name=s.n); r=dict(ok=False,error='not set in time: stopped')
            if r.get('ok'): s.R['cobble']+=what==COB; return True          # (the mod has looked whether it lies there)
        N.say('     ',s.n,'could not set',what,'at',a,str(r.get('error'))[:140],'there is',s.box().get(a)); return False
    def hollow(s,a,G):
        """The open cells joined to a that he did not dig himself, whether every end of them is seen, and lava that touches them."""
        todo=[a]; H={a}
        while todo and len(H)<=POCKET+1:
            k=todo.pop()
            for d in SIDES:
                b=add(k,d); v=G.get(b)
                if b in H or b in s.open or b in s.now: continue
                if v is None or v=='unseen': return len(H),False,None
                if wet(v): return len(H),True,b
                if not N.solid(v) and not ore(v): H.add(b); todo.append(b)
        return len(H)-1,True,None
    def behind_(s,a):
        """Why the open cell a has to be shut, or None."""
        n_,end,w=s.hollow(a,s.box())
        if w: return 'lava behind %s, at %s'%(a,w)
        if not end or n_>POCKET: return 'open space behind %s (%s)'%(a,'its end is not seen' if not end else '%d cells'%n_)
    def danger(s,a,G):
        for d in SIDES:
            k=add(a,d)
            if wet(G.get(k)): return 'lava beside %s'%(a,)+s.runs(k,G)
        for k,v in G.items():
            if wet(v) and max(abs(k[i]-a[i]) for i in range(3))<=2: return 'lava two from %s, at %s'%(a,k)+s.runs(k,G)
    def runs(s,k,G):
        """Said of lava that is on its way in, for `home` to set the plug: it stands in what he opened, or where gravel came down in this step."""
        s.fell|=any(loose(G.get(c)) for c in s.now); return ', NOT SHUT: it runs in' if s.fell or k in s.open or k in s.now else ''
    def tick(s):
        r=N.q('time').get('tick'); return time.time()*20 if r is None else r
    def look(s,a,was,t,calm=True,peek=True):
        """After the block 'was' in a is broken, at tick t or a little later: lava in it or at its sides as soon as it is seen, and whether there is still time to shut it; or None once all its sides have been seen (or a second and a half has gone by).
        CAP if a is to be shut again at once: gravel has come down past it, or what lay over it has (not if `calm`: that is known), and lava may follow; or, with `peek`, his eyes haven't been there in time to shut it if there is any."""
        u=time.time()
        while True:
            h=time.time(); G=s.box(4,4); w=[b for b in[a]+[add(a,d) for d in SIDES] if wet(G.get(b))]
            n_=s.tick()-t; next_=n_+(time.time()-h)*20         # (when the next look will be over)
            if w: return w[0],w[0]!=a and n_<=SOON
            if s.came(a,G) or not calm and s.bare(a,G) or peek and next_>SOON and G.get(a)==was: return CAP
            if n_>=30 or time.time()-u>6 or n_>=17 and G.get(a)!=was and not any(G.get(add(a,d)) in(None,'unseen') for d in SIDES): return None
            time.sleep(.03)
    def came(s,a,G): return any(loose(G.get(b)) for b in s.cut if b[1]<a[1])          # (gravel has come down past a)
    def bare(s,a,G): u=add(a,(0,1,0)); return G.get(u)=='air' and u not in s.open and u not in s.now          # (nothing lies on a, and he did not open that)
    def dig(s,a,tool=FLINT):
        """Opens cell a. None when it is open and nothing is behind it, else why the digging ends; the hole is shut then."""
        # (Where gravel lies there may be lava on it, and nobody sees that before the gravel is gone. And his eyes go over a new hole only twice a second. So no hole stays open that he hasn't seen into in time, nor one that gravel comes down into or past: a cobblestone goes in at once, before lava can follow (ten ticks a cell), and what has come down is taken out under it. By then whatever follows stands on that cobblestone, and it is opened again for a look, as often as it takes.)
        fell=calm=hid=False
        for turn in range(CAPS):
            G=s.box()
            for b in sorted((b for b in s.cut if b[1]<a[1] and loose(G.get(b))),key=lambda b:-b[1]):      # (gravel fell past a into a cell opened before, and hides what is over it)
                why=s.dig(b)
                if why: return why
                fell=True; G=s.box()
            v=G.get(a)
            if air(v):
                if not hid: break
                hid=False; w=s.look(a,None,s.tick(),peek=False)          # (open since before the gravel under it was taken out: nobody has looked into it yet)
                if w==CAP: hid=True; continue
                if w: return s.shut(a,'lava behind %s, at %s'%(a,w[0]),False)
                break
            if wet(v): return s.shut(a,'lava in %s'%(a,))
            fell|=loose(v); s.fell|=fell; why=s.hurt() or s.danger(a,G)
            if why: return why
            good=ore(v); r=N.q('equip',name=s.n,what=BRONZE if good else tool)
            if not r.get('ok'): N.q('equip',name=s.n,what='TConstruct:pickaxe')
            if wanted(v): s.R['ores']+=1
            # (His eyes go over what is near every tenth tick: the block is to be out right before that. When that is he learns from hole to hole.)
            timed=v in s.took
            if timed: time.sleep((s.aim-s.tick()-s.took[v])%10/20)
            t=s.tick(); r=N.q('dig',name=s.n,at=list(a),ticks=400,wait=25); t+=r.get('ticks',0); s.took[v]=r.get('ticks',0)
            if r.get('running'): N.q('stop',name=s.n)
            k=add(a,(0,1,0)); up=G.get(k)                      # (air over it that he did not open himself is no comfort: the gravel came from there)
            if loose(v) and r.get('ok') and k not in s.open and k not in s.now and (loose(up) or not N.solid(up)):
                calm=False                                    # (not looked at first: either the cobblestone goes in, or the next gravel is there already)
                if s.cap(a,4): time.sleep(1); continue
                x=s.box().get(a)
                if wet(x): return s.shut(a,"lava in %s"%(a,),False)
                if not air(x): continue
            w=s.look(a,v,t,calm)
            if w==CAP:
                if timed: s.aim+=3
                G=s.box(); fell|=s.came(a,G) or s.bare(a,G); s.fell|=fell; calm=not s.came(a,G) and s.bare(a,G)
                if s.cap(a,4 if fell else 1): time.sleep(2 if calm else .5); continue
                x=s.box().get(a)
                if wet(x): return s.shut(a,"lava in %s"%(a,),False)
                if not air(x): continue
                w=s.look(a,v,t,peek=False)
                if w==CAP: hid=True; continue                 # (on a climb the gravel that lies under a now hides it, so that no cobblestone goes in, and keeps it shut: that is taken out first)
            if w: return s.shut(a,'lava behind %s, at %s'%(a,w[0]),w[1])
            if not r.get('ok') or r.get('running'):
                if s.box().get(a)!=v: continue                 # (gravel that slid while he dug)
                return 'would not break %s (%s): %s'%(a,v,str(r.get('error'))[:120])
            s.R['dug']+=1
        else: return s.shut(a,'loose ground without end over %s'%(a,))
        s.cut.add(a)
        why=s.behind_(a)
        lid=add(a,(0,1,0))
        if why and fell and not why.startswith('lava') and air(s.box().get(lid)) and s.put(lid,tries=1):          # (a shaft where the gravel was: a lid on it)
            for _ in range(12):
                if N.solid(s.box().get(lid)): break           # (his eyes are half a second late)
                time.sleep(.1)
            why=s.behind_(a)
        if why: return s.shut(a,why)
    def cap(s,a,tries=1):
        """A cobblestone into a: whether it is there. (No block goes where gravel is on its way down.)"""
        for left in range(tries-1,-1,-1):
            s.still=True; ok=s.put(a,tries=1); s.still=False
            if ok or not left or not air(s.box().get(a)): return ok
    def shut(s,a,why,time_=True):
        # (Ten ticks after the hole is opened the lava is in it, ten more and it is where he stands, and it burns for 19 of 20 health: too late for a cobblestone he runs, and the plug has to hold it. At the first step there is nowhere to run to.)
        s.hole=a
        if not time_ and s.i: return why+', NOT SHUT for want of time'
        s.still=True; ok=s.put(a,tries=1); s.still=False; s.R['shut']+=ok; return why+(', shut' if ok else ', NOT SHUT')
    def floor(s,m):
        """The ground of cell m made such as one may stand on, from the cell before it. None or why not."""
        f=(m[0],m[1]-1,m[2]); G=s.box(); v=G.get(f)
        if v in(None,'unseen'): return 'the floor %s is not seen'%(f,)
        if wet(v): return s.shut(m,'lava under %s'%(m,))
        if loose(v):
            why=s.dig(f)
            if why: return why
            v='air'
        if not N.solid(v) and not ore(v):
            s.now|={f}; why=s.behind_(f)
            if why: return s.shut(m,why.replace('behind','under',1))
            if not s.put(f): return 'no floor under %s'%(m,)
        G=s.box(); thin=[k for k in((f[0],f[1]-j,f[2]) for j in(1,2,3)) if wet(G.get(k)) or G.get(k)=='air' and k not in s.open]
        if thin: return s.shut(m,'the rock under %s is thin: %s at %s'%(m,G.get(thin[0]),thin[0]))
    def go(s,a,w,wait=True):
        """Agent a to the middle of cell w, on foot. Never left running, unless it isn't waited for."""
        r=N.q('goto',name=a,to=[w[0]+.5,w[1],w[2]+.5],range=.4,walk=True,maxFall=1,wait=.3 if wait else 0); u=time.time()
        while wait and r.get('running') and time.time()-u<15: r=N.q('wait',name=a,wait=.3)
        if wait and r.get('running'): N.q('stop',name=a)
        return r
    def near(s,a): c=N.cell(a); return min(range(len(s.way)),key=lambda i:math.dist(s.way[i],c))
    def to(s,a,k,tries=3):
        """Agent a to the middle of the way's cell k, in legs of four cells."""
        while True:
            if N.cell(a)==s.way[k]: return True
            j=s.near(a); w=s.way[j+max(-4,min(4,k-j))]; r=s.go(a,w)
            if N.cell(a)!=w:
                tries-=1
                if tries<0: s.err='%s stays at %s, wants %s: %s'%(a,N.cell(a),w,str(r.get('error'))[:100]); N.say('     ',s.err); return False
                time.sleep(.4)
    def step(s):
        c,m=s.way[s.i],s.way[s.i+1]; nx=s.way[s.i+2] if s.i+2<len(s.way) else None
        if m[1]-c[1] not in(0,1) or abs(m[0]-c[0])+abs(m[2]-c[2])!=1: return 'the way itself is wrong at %s'%(m,)
        todo=needs(c,m)
        if m[1]>c[1] and add(c,(0,2,0)) not in s.open: todo.insert(0,add(c,(0,2,0)))       # (over his own head at the foot of a climb, and first: from the cell before, under a closed roof, he can't see into it; later ones are opened a step ahead)
        if nx and nx[1]>m[1]>c[1]: todo.insert(-1,(m[0],m[1]+2,m[2]))
        s.now=set(todo); s.cut=set(); s.fell=False
        for _ in range(4):                                    # (gravel over the uppermost falls past it into those below)
            for a in todo:
                why=s.dig(a)
                if why: return why
            G=s.box()
            if all(air(G.get(a)) for a in todo): break
        else: return s.shut(todo[-1],'loose ground without end over %s'%(todo[-1],))
        why=s.floor(m)
        if why: return why
        s.open|=set(todo)
        if nx and nx[1]>m[1]==c[1] and not s.i+1 in s.lit:     # (the foot of a climb: gravel over it would fall on him there and smother him. On a torch it breaks up)
            if not s.put(m,TORCH,1): return 'no torch at the foot of the climb, %s'%(m,)
            s.lit.add(s.i+1)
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
                    if wanted(G.get(b)) and b not in s.open and not s.danger(b,G):
                        s.now={b}; s.cut=set(); why=s.dig(b,BRONZE)
                        # (Beside the feet the far side can't be seen under the rock over it: `dig` has shut that hole, and it is no reason to end. Any other is shut too: three side by side would lead lava round the plug.)
                        if why and not(why.startswith('open space') and why.endswith(', shut')): return why
                        N.say('     ',s.n,'took',G[b],'at',b); time.sleep(.5)
                        if not why and not s.put(b): return 'the hole of the ore at %s would not be shut'%(b,)
                        s.hole=None
        if s.lights and s.i%s.lights==3:
            if s.put(s.way[s.i-1],TORCH,1): s.lit.add(s.i-1)
        if s.mate and s.i-s.behind>=2 and s.i%2==0:
            s.follows=True
            if not s.to(s.mate,s.i-s.behind): return s.err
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
        """Both at once, the mate ahead; a plug behind them where the digging ended for lava, open space or anything unforeseen. Then all the way: a hole that would not shut gives nobody time to wait for the other.
        The plug is two cobblestones, for feet and head, though a step up is opened three high: lava that comes down on a floor on its way stays a cell deep, and falling it runs to the floor before it spreads."""
        s.still=False                                          # (a fault in the midst of `shut` leaves it set: he would be sent back to the hole to set the plug)
        R=s.R; t=time.time(); why=str(R['why']); ok=True; k=max(0,s.i-STEP); end=0
        if any(w in why.lower() for w in('shut','health','near','fault','not where','stays')) and s.i:
            if k+1 in s.lit: k=k-1 if k else 1                 # (no cobblestone goes where a torch stands)
            for _ in range(2):                                 # the digger first, with nothing asked before: the lava may be ten ticks behind him, and the mate is four cells ahead
                if s.go(s.n,s.way[k],False).get('ok'): break
                N.q('stop',name=s.n)
            if s.mate and s.follows: N.q('stop',name=s.mate); s.go(s.mate,s.way[max(0,k-4)],False)
            r=N.q('wait',name=s.n,wait=8)
            if r.get('running'): N.q('stop',name=s.n)
            if s.to(s.n,k):
                p=s.way[k+1]; L=[p,add(p,(0,1,0))]             # (first where the lava comes in: at the head from a step up or from a hole as high, else at the feet)
                if s.way[k+2][1]>p[1] if k+2<=s.i else s.hole and s.hole[1]>p[1]: L.reverse()
                if k+1>=s.i-2 and add(p,(0,2,0)) in s.open and(not s.hole or s.hole[1]>p[1]+1): L.insert(0,add(p,(0,2,0)))          # (so near the end of the digging it comes in as high as that, and over the two)
                R['plug']=[s.put(a) for a in L]
        for a in s.all(): N.q('stop',name=a)
        if s.mate and s.follows: ok=s.to(s.mate,0); end=min(1,k)          # (not both in one cell: they push each other out of it. A mate that never set out stands where it stood.)
        ok=s.to(s.n,end) and ok
        for a in s.all(): R['low'][a]=min(R['low'][a],N.S(a)['health'])
        i1=N.inv(s.n); R['got']={k[0].split(':')[-1]+'@%s'%k[1]:v-s.inv0.get(k,0) for k,v in i1.items() if v>s.inv0.get(k,0)}
        R['seen']={str(k):v.split('@')[-1] for k,v in s.seen.items() if wanted(v) or vein(v)}; R['back secs']=round(time.time()-t); R['home']=ok; R['ok']=ok and all(R['low'][a]>=s.h[a] for a in s.all()) and 'FAULT' not in why and all(R.get('plug',['NOT SHUT' not in why])); return R
def way(start,legs):
    """The cells from start on: legs are (dx, dz, rise, count)."""
    w=[tuple(start)]
    for dx,dz,up,k in legs:
        for _ in range(k): c=w[-1]; w.append((c[0]+dx,c[1]+up,c[2]+dz))
    return w
