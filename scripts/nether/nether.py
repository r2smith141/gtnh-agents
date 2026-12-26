"""Walking in the Nether in short legs, never nearer than 3 blocks to lava that was seen, never down more than one block at a time (so every way is a way back), and fetching ore there. The same code on the test server (portal/trip4.py) and on the real trip (trip_live.py).
Set nether.q (a call: q(order, **args) -> answer) and nether.say before use."""
import math,time
q=None; say=print
S=lambda n:q('state',name=n)
SULF='gregtech:gt.blockores2@17022|~sulfur ore'
def inv(n):
    d={}
    for i in S(n).get('inventory',[]): k=(i['id'],i.get('meta')); d[k]=d.get(k,0)+i['count']
    return d
BAD=('unseen','lava','fire','portal','water','cactus','web','magma')
def box(n,r=36,h=20):
    """What has been seen round the agent, in its own world: {cell: kind}."""
    s=S(n); c=[math.floor(v) for v in s['pos']]; b=[c[0]-r,max(0,c[1]-h),c[2]-r,c[0]+r,min(255,c[1]+h),c[2]+r]
    a=q('region',name=n,box=b,dimension=s['dimension']); K=a['kinds']; C=a['cells']; G={}; i=0
    for x in range(b[0],b[3]+1):
        for z in range(b[2],b[5]+1):
            for y in range(b[1],b[4]+1): G[x,y,z]=K[C[i]]; i+=1
    return G,[k for k,v in G.items() if 'lava' in v],[k for k,v in G.items() if 'fire' in v]
free=lambda v:v=='air'
solid=lambda v:v is not None and v!='air' and not any(w in v for w in BAD) and not any(w in v for w in('torch','Cloud','ash@','mushroom','shroom','vine','wart','plant','flower','foliage','grass_','tallgrass','sapling','bush','carpet','snow_layer','slab','skull','stick'))
def bucketed(cells):
    d={}
    for c in cells: d.setdefault((c[0]//4,c[1]//4,c[2]//4),[]).append(c)
    return d
def gap(k,B):
    """Blocks between somebody standing in cell k (his middle, feet to head) and the nearest of the cells: their centres, less half a block."""
    best=99
    for dx in(-1,0,1):
        for dy in(-1,0,1):
            for dz in(-1,0,1):
                for c in B.get((k[0]//4+dx,k[1]//4+dy,k[2]//4+dz),()):
                    y=min(max(c[1],k[1]),k[1]+1); best=min(best,math.sqrt((c[0]-k[0])**2+(c[1]-y)**2+(c[2]-k[2])**2)-.5)
    return best
def gapat(p,B): return gap((p[0]-.5,p[1],p[2]-.5),B) if False else gap(tuple(math.floor(v+.2) if i==1 else math.floor(v) for i,v in enumerate(p)),B)
def ray(G,a,b,skip=()):
    """Whether nothing that was seen, nor anything unseen, stands in the straight line from the eyes of one in cell a to the eyes of one in cell b."""
    e=(a[0]+.5,a[1]+1.62,a[2]+.5); o=(b[0]+.5,b[1]+1.62,b[2]+.5); d=math.dist(e,o)
    for i in range(1,int(d*6)):
        t=i/(d*6); c=tuple(math.floor(e[j]+(o[j]-e[j])*t) for j in range(3))
        if c in skip or free(G.get(c)) or 'portal' in str(G.get(c)): continue
        return False
    return True
DIRS=((1,0),(-1,0),(0,1),(0,-1)); COB='minecraft:cobblestone'
def column(G,m,top):
    """The cells under m to be filled with cobblestone before one can stand in m, lowest first: [] with ground there, None where it will not do (no ground within three under 'top', or not seen)."""
    L=[]; y=m[1]-1
    while free(G.get((m[0],y,m[2]))):
        L.append((m[0],y,m[2])); y-=1
        if top-y>4: return None
    return L[::-1] if solid(G.get((m[0],y,m[2]))) else None
soul=lambda G,k:'soul_sand' in str(G.get((k[0],k[1]-1,k[2])))
def flood(G,B,FB,start,keep,cob=0,post=None):
    """All cells that can be walked to: ground that was seen, 'keep' or more from lava and 1.5 from fire, up or down one block at a time, over at most 'cob' blocks of cobblestone set on the way,
    and (with post) in sight of whoever stands there. {cell: (cost, cobblestone, from)}"""
    import heapq
    ok={}
    def good(k):
        if k not in ok: ok[k]=free(G.get(k)) and free(G.get((k[0],k[1]+1,k[2]))) and gap(k,B)>=keep and gap(k,FB)>=1.5 and (not post or math.dist(k,post)<=3 or ray(G,k,post))
        return ok[k]
    if gap(start,B)<keep: return {}
    D={start:(0,0,None)}; Q=[(0,0,start)]; done=set()
    while Q:
        d,c,k=heapq.heappop(Q)
        if k in done: continue
        done.add(k)
        for dx,dz in DIRS:
            for dy in(0,1,-1):
                m=(k[0]+dx,k[1]+dy,k[2]+dz)
                if m in done or not good(m): continue
                if dy==1 and (not free(G.get((k[0],k[1]+2,k[2]))) or soul(G,k)): continue
                if dy==-1 and (not free(G.get((m[0],k[1]+1,m[2]))) or soul(G,m)): continue
                col=column(G,m,k[1]-1)
                if col is None or c+len(col)>cob: continue
                e=d+1+4*len(col)
                if m not in D or e<D[m][0]: D[m]=(e,c+len(col),k); heapq.heappush(Q,(e,c+len(col),m))
    return D
def path(D,k):
    w=[]
    while k: w.append(k); k=D[k][2]
    return w[::-1]
def cell(n):
    p=S(n)['pos']; return (math.floor(p[0]),math.floor(p[1]+.2),math.floor(p[2]))
def carried(n,what='cobblestone'): return sum(v for k,v in inv(n).items() if what in k[0])
def start(G,c):
    """His cell, or the nearest beside it he can stand in (he may be on the edge of a block)."""
    if free(G.get(c)) and solid(G.get((c[0],c[1]-1,c[2]))): return c
    near_=[m for m in((c[0]+dx,c[1]+dy,c[2]+dz) for dx in(-1,0,1) for dy in(0,1,-1) for dz in(-1,0,1)) if free(G.get(m)) and free(G.get((m[0],m[1]+1,m[2]))) and solid(G.get((m[0],m[1]-1,m[2])))]
    return min(near_,key=lambda m:math.dist(m,c)) if near_ else c
def legs(n,goal,title,keep=3.0,secs=100,cob=None,post=None):
    """There in legs of four cells at the most, the way worked out anew after each, cobblestone set where the way wants it. (True or why not, lowest health, least distance to lava, legs)."""
    t=time.time(); low=S(n)['health']; least=99; done=0; miss=0
    while time.time()-t<secs:
        G,L,F=box(n); B=bucketed(L); c=start(G,cell(n))
        if goal(c) and math.dist(S(n)['pos'],(c[0]+.5,c[1],c[2]+.5))<.8: return True,low,least,done
        D=flood(G,B,bucketed(F),c,keep,min(cob if cob is not None else 40,max(0,carried(n)-8)),post); E=[k for k in D if goal(k)]
        if not E: return 'no way that keeps %.1f from lava (here %.1f)'%(keep,gap(c,B)),low,least,done
        w=path(D,min(E,key=lambda k:D[k][0])); i=1
        while i<len(w) and i<4 and not column(G,w[i],w[i-1][1]-1): i+=1
        if i<len(w) and column(G,w[i],w[i-1][1]-1): i-=1
        if i==0:                                                # the next cell wants cobblestone under it: set from where he stands
            for b in column(G,w[1],w[0][1]-1):
                r=q('place',name=n,at=list(b),what=COB,wait=20,**{'from':list(c)}); s=S(n); low=min(low,s['health'])
                if not r.get('ok'):
                    miss+=1; say('     ',n,'cobblestone at',b,'from',c,str(r.get('error'))[:110])
                    if miss>3: return 'cobblestone would not go to %s'%(b,),low,least,done
                    break
            time.sleep(.4); done+=1; continue
        m=w[min(i,len(w)-1)]; r=q('goto',name=n,to=[m[0]+.5,m[1]-(.125 if soul(G,m) else 0),m[2]+.5],walk=True,maxFall=1,wait=0); u=time.time()
        while r.get('running') and time.time()-u<15:
            time.sleep(.15); s=S(n); g=gapat(s['pos'],B); least=min(least,g); low=min(low,s['health'])
            if g<keep-1: q('stop',name=n); return 'STOPPED %.1f from lava'%g,low,least,done
            if s['health']<=10 and title!='home': q('stop',name=n); return 'STOPPED at health %.0f'%s['health'],low,least,done
            if title!='home' and 'ire' in str((s.get('hurt') or {}).get('by')) and s['hurt'].get('ticksAgo',999)<40: q('stop',name=n); return 'STOPPED on fire',low,least,done
            r=q('wait',name=n,wait=0)
        done+=1
        if not r.get('ok'):
            miss+=1; say('     ',n,'leg failed to',m,'ground',G.get((m[0],m[1]-1,m[2])),'way',w[:5],str(r.get('error'))[:60])
            if miss>2: return 'leg to %s: %s'%(m,str(r.get('error'))[:120]),low,least,done
            time.sleep(.5)
    return 'time',low,least,done
def touch(ore,G):
    """Whether the ore can be touched from a cell: the eyes within 4.3 of its middle and nothing in the straight line."""
    def f(k):
        e=(k[0]+.5,k[1]+1.62,k[2]+.5); o=(ore[0]+.5,ore[1]+.5,ore[2]+.5); d=math.dist(e,o)
        if d>4.3 or (k[0],k[2])==(ore[0],ore[2]): return False
        for i in range(1,int(d*8)):
            t=i/(d*8); c=tuple(math.floor(e[j]+(o[j]-e[j])*t) for j in range(3))
            if c!=tuple(ore) and not free(G.get(c)): return False
        return True
    return f
CERT='~certus quartz ore'
QUARTZ='gregtech:gt.blockores2@1522|gregtech:gt.blockores2@9522|gregtech:gt.blockores2@17522|gregtech:gt.blockores2@25522|~nether quartz ore'
def ores(n,what=None,r=48):
    # (the game's own quartz ore wants a pickaxe of level 5 in this pack: left out)
    return [(tuple(h['at']),h.get('meta') or 0) for h in q('find',name=n,what=what or SULF,radius=r,limit=200).get('nearest',[]) if h.get('id')!='minecraft:quartz_ore']
small=lambda meta:(meta//1000)&16>0          # GregTech: 16000 more is a small ore, 8000 more one that grew there
def choose(n,home,used=(),what=None,watch=True,keep=3.0):
    """The ore with the easiest safe way: (ore, meta, its way), and why the others are not: a count."""
    G,L,F=box(n); B=bucketed(L); LS=set(L); c=start(G,cell(n)); D=flood(G,B,bucketed(F),c,keep,min(40,max(0,carried(n)-8)),home if watch else None); why={}; best=None; n_=0
    for o,meta in ores(n,what):
        if o in used: continue
        n_+=1
        if o not in G: why['far']=why.get('far',0)+1; continue
        if any((o[0]+a,o[1]+b,o[2]+c_) in LS for a,b,c_ in((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))): why['lava against it']=why.get('lava against it',0)+1; continue
        f=touch(o,G); E=[k for k in((o[0]+x,o[1]+y,o[2]+z) for x in range(-5,6) for y in range(-7,5) for z in range(-5,6)) if k in D and f(k)]
        if not E: why['no safe way']=why.get('no safe way',0)+1; continue
        k=min(E,key=lambda k:D[k][0])
        if best is None or D[k][0]<best[0]: best=(D[k][0],o,meta,D[k][1],len(path(D,k)))
        why['SAFE']=why.get('SAFE',0)+1
    return best,why,n_
def fetch(n,used,home,what=None,watch=True):
    """The ore with the easiest safe way mined, and brought to the portal. What came of it."""
    b,why,seen=choose(n,home,used,what,watch)
    if not b: return dict(ore=None,why=why,seen=seen)
    _,o,meta,cob,far=b; used.append(o); h0=S(n)['health']; post=home if watch else None; G,L,F=box(n)
    r=legs(n,lambda k:touch(o,G)(k),'ore',post=post); say('   ',n,'to the','small' if small(meta) else 'VEIN','ore',o,meta,'%d cells, %d cobblestone ->'%(far,cob),r); g={}; r2={}
    if r[0] is True:
        i0=inv(n); r2=q('break',name=n,at=list(o),wait=60); time.sleep(.7); g={k:v-i0.get(k,0) for k,v in inv(n).items() if v>i0.get(k,0)}; G2,L,F=box(n)
        say('   ',n,'break ->',r2.get('ok'),str(r2.get('error') or r2.get('note') or '')[:160],'got',g,'health',S(n)['health'],'now there',G2.get(o),'nearest lava %.1f'%gapat(S(n)['pos'],bucketed(L)))
    r3=legs(n,lambda k:math.dist(k,home)<=1.5,'home'); say('   ',n,'back at the portal ->',r3)
    return dict(ore=o,small=small(meta),got={str(k):v for k,v in g.items()},ok=bool(r2.get('ok')) and any('gregtech' in k[0] for k in g) and r3[0] is True,health=S(n)['health']-h0,least=min(r[2],r3[2]))
def bagged(n,mat): return sum(v for k,v in inv(n).items() if k[0]=='gregtech:gt.metaitem.03' and k[1]%1000==mat)
def haul(n,used,home,what,blocks,secs=300,watch=True):
    """One goes from the portal, mines so many blocks of an ore, from as few places as may be, and comes back. Every way 3 from lava; nothing with lava seen against it."""
    t0=time.time(); H0=S(n)['health']; mined=0; got={}; low=H0; least=99; stops=0; why=None; tmine=0
    while mined<blocks and time.time()-t0<secs:
        s=S(n)
        if s['health']<=10: why='half health'; break
        if len(s.get('inventory',[]))>=34: why='bag full'; break
        b,w,seen=choose(n,home,used,what,watch)
        if not b: why=w or 'none seen'; break
        _,o,meta,cob,far=b; G,L,F=box(n); r=legs(n,lambda k:touch(o,G)(k),'ore',post=home if watch else None); stops+=1; low=min(low,r[1]); least=min(least,r[2])
        if stops<4 or r[0] is not True: say('   ',n,'to the','small' if small(meta) else 'VEIN','ore',o,meta,'%d cells, %d cobblestone ->'%(far,cob),r)
        if r[0] is not True:
            used.append(o)
            if 'STOPPED' in str(r[0]): why=r[0]; break
            continue
        # all that can be touched from here, this one first
        first=True
        while mined<blocks and time.time()-t0<secs:
            G,L,F=box(n,8,8); LS=set(L); c=cell(n)
            T=[(o,meta)] if first else sorted((e for e in ores(n,what,6) if e[0] not in used and touch(e[0],G)(c) and not any((e[0][0]+a,e[0][1]+b_,e[0][2]+c_) in LS for a,b_,c_ in((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)))),key=lambda e:math.dist(e[0],c))
            first=False
            if not T: break
            e,m=T[0]; used.append(e); i0=inv(n); t=time.time(); r2=q('break',name=n,at=list(e),wait=40); time.sleep(.4); tmine+=time.time()-t; now=S(n); low=min(low,now['health'])
            g={k:v-i0.get(k,0) for k,v in inv(n).items() if v>i0.get(k,0) and 'pickaxe' not in k[0] and 'metatool' not in k[0]}
            if r2.get('ok'): mined+=1; D_.setdefault(('small ' if small(m) else 'VEIN ')+str(m%1000),[]).append(g)
            else: say('   ',n,'break',e,m,str(r2.get('error') or r2.get('note'))[:140])
            for k,v in g.items(): got[str(k)]=got.get(str(k),0)+v
            G,L,F=box(n,8,8)
            if gapat(now['pos'],bucketed(L))<2: why='lava came near'; break
        if why: break
    r3=legs(n,lambda k:math.dist(k,home)<=1.5,'home'); say('   ',n,'back at the portal ->',r3)
    return dict(mined=mined,got=got,stops=stops,why=why,secs=round(time.time()-t0),breaking=round(tmine),back=r3[0] is True,lowest=min(low,r3[1]),least=round(min(least,r3[2]),1))
D_={}
def doors(G,p):
    """The cells before and behind the lowest row of the portal at p, from which one steps into it: level with it, or one lower."""
    P=[k for k,v in G.items() if 'portal' in str(v) and abs(k[0]-p[0])<=2 and abs(k[2]-p[2])<=2]; y=min((k[1] for k in P),default=p[1]); P=[k for k in P if k[1]==y]
    ax=(0,1) if any((k[0]+1,y,k[2]) in P for k in P) else (1,0)
    return y,[(k[0]+s*ax[0],k[2]+s*ax[1]) for k in P for s in(1,-1)]
def wayback(n,p,keep=3.0):
    """Whether there is a way back into the portal at p from where he stands, laid with cobblestone if there is none yet. (ok, what was done)"""
    for tries in range(3):
        G,L,F=box(n,10,8); B=bucketed(L); c=start(G,cell(n)); y,E=doors(G,p); kp=min(keep,max(1.0,gap(c,B)-.01)); D=flood(G,B,bucketed(F),c,kp,max(0,carried(n)-4))
        good=[k for k in D if (k[0],k[2]) in E and k[1] in(y,y-1) and not(k[1]==y-1 and soul(G,k))]
        if good:
            k=min(good,key=lambda k:D[k][0]); cob=D[k][1]
            if not cob: return True,'open, %d cells, portal %d higher than his feet'%(len(path(D,k)),y-c[1])
            r=legs(n,lambda m:m==k,'home',keep=kp); say('   ',n,'cobblestone laid to the portal:',cob,r)
            if r[0] is not True: return False,r
            continue
        # ground of soul sand before it, an eighth lower than a block, so that the step up is too high: half a step of cobblestone on it
        low_=[(k[0],y-1,k[1]) for k in E if free(G.get((k[0],y-1,k[1]))) and free(G.get((k[0],y,k[1]))) and solid(G.get((k[0],y-2,k[1])))]
        if any('slab' in str(G.get(k)) for k in((k[0],y-1,k[1]) for k in E)): return True,'half a step lies there'
        if not low_: return False,'no cell before the portal will do (portal at height %d, he at %s)'%(y,c)
        e=min(low_,key=lambda k:(k==c,math.dist(k,c)))
        if not carried(n,'stone_slab'): return False,'half a step is wanted at %s, and none carried'%(e,)
        r=q('place',name=n,at=list(e),what='minecraft:stone_slab|etfuturum:stone_slab',wait=30); say('   ',n,'half a step set at',e,r.get('ok'),str(r.get('error') or '')[:120]); time.sleep(.6)
    return False,'three tries'
def through(n,at,lim=100):
    r=q('through',name=n,at=list(at),wait=0); t=time.time(); low=99; d=S(n)['dimension']
    while r.get('running') and time.time()-t<lim: time.sleep(.3); low=min(low,S(n)['health']); r=q('wait',name=n,wait=0)
    say('   ',n,'through',at,'->',{k:r.get(k) for k in('ok','error','pos','portal','note') if r.get(k) is not None},'%.0f s, lowest health %s'%(time.time()-t,low)); return r if S(n)['dimension']!=d else dict(r,ok=False)
def home(n,back):
    """Home, with cobblestone laid for it if that is what is wanting."""
    for i in range(4):
        if S(n)['dimension']==0: return True
        if through(n,back).get('ok'): return True
        say('   ',n,'way back:',wayback(n,back,1.5))
    return S(n)['dimension']==0
def kitted(n):
    """What he carries, and what is wanting: nobody goes without."""
    def good(i):
        t=i.get('tool') or {}
        if 'ickaxe' in i['id'] and i['id'].startswith('TConstruct'): return t.get('HarvestLevel',0)>=1 and t.get('TotalDurability',0)-t.get('Damage',0)>=60
        return i['id']=='gregtech:gt.metatool.01' and i.get('meta')==2 and t.get('MaxDamage',0)-t.get('Damage',0)>=6000
    I=S(n).get('inventory',[]); p=[i for i in I if good(i)]
    f=sum(i['count'] for i in I if i.get('food') or any(w in i['id'].lower() for w in('bread','beef','steak','food','potato','grilled','asparagus','eggplant')))
    w=[t for t,b in(('pickaxe',p),('48 cobblestone',carried(n)>=48),('8 food',f>=8),('4 slabs',carried(n,'stone_slab')>=4)) if not b]
    return w,[(i['id'],i['count'],i.get('label')) for i in I]
def trip(A,B,at,what=None,blocks=16,limit=720,extra=()):
    """The trip: A alone, looks, proves the way back; only with an ore in safe reach both go, and one mines while the other stands at the portal. 'blocks' for each. extra: other ores counted only."""
    what=what or QUARTZ; t0=time.time(); R=dict(at=at,home=True,mined=0,why=None); start_={n:inv(n) for n in(A,B)}
    for n in(A,B):
        w,has=kitted(n)
        if w: say('  kit WANTING',n,w,has); R['why']='kit'; return R
    r=through(A,at); back=r.get('portal')
    if not r.get('ok') or not back: R['why']='not through'; R['home']=home(A,back or at); return R
    c=cell(A); R['came_out']=back; R['ledge']=back[1]-c[1]; h=start(box(A,6,6)[0],c); ok=wayback(A,back); say('  WAY BACK',A,ok,'he',c,'portal',back)
    c=start(box(A,6,6)[0],cell(A)); b,why,seen=choose(A,c,(),what); b2,why2,_=choose(A,c,(),what,False); G,L,F=box(A); O=ores(A,what); R['lava']=round(gapat(S(A)['pos'],bucketed(L)),1)
    R.update(seen=len(O),vein=sum(not small(m) for o,m in O),safe=why.get('SAFE',0),safe_out=why2.get('SAFE',0)); say('  LOOK',{k:R[k] for k in('lava','seen','vein','safe','safe_out')},why,why2)
    for name,k in extra:
        O=ores(A,k); e=choose(A,c,(),k)[1]; R[name]=(len(O),sum(not small(m) for o,m in O),e.get('SAFE',0))
    if not home(A,back): R.update(home=False,why='A STRANDED'); return R
    if not ok[0] or not b: R['why']='nothing safe in reach' if ok[0] else 'no way back laid'; return R
    used=[]; H={}
    for n in(A,B):
        r=through(n,at)
        if not r.get('ok'): R['why']='second going failed'; break
        ok=wayback(n,r.get('portal') or back); say('  WAY BACK',n,ok); H[n]=start(box(n,6,6)[0],cell(n)); time.sleep(.5)
        if not ok[0]: R['why']='no way back laid'; break
    else:
        for n in(A,B):
            x=haul(n,used,H[n],what,blocks,max(30,(limit-(time.time()-t0))/(2 if n==A else 1))); say('  >>',n,x); R[n]=x; R['mined']+=x['mined']
            if not x['back']: break
    for n in(B,A):
        if S(n)['dimension']==0: continue
        if not home(n,back): R['home']=False; say(n,'STRANDED')
    R['health']={n:S(n)['health'] for n in(A,B)}; R['bag']={n:{str(k):v-start_[n].get(k,0) for k,v in inv(n).items() if v>start_[n].get(k,0) and 'pickaxe' not in k[0] and 'metatool' not in k[0]} for n in(A,B)}; R['secs']=round(time.time()-t0); return R
