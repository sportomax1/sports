import json, datetime as dt, urllib.request, concurrent.futures, pathlib
now=dt.datetime.now(dt.timezone.utc)
paths={'NFL':'football/nfl','NBA':'basketball/nba','MLB':'baseball/mlb','NHL':'hockey/nhl','NCAAF':'football/college-football','NCAAB':'basketball/mens-college-basketball'}
def fetch(l,i):
    a=now+dt.timedelta(days=i*14); b=a+dt.timedelta(days=13)
    url=f'https://site.api.espn.com/apis/site/v2/sports/{paths[l]}/scoreboard?dates={a:%Y%m%d}-{b:%Y%m%d}&limit=1000'
    if l=='NCAAF': url+='&groups=80'
    if l=='NCAAB': url+='&groups=50'
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=15) as r: data=json.load(r)
        assert isinstance(data['events'],list)
        out=[]
        for e in data['events']:
            c=e['competitions'][0]; s=c.get('status',e.get('status',{})).get('type',{})
            if c.get('neutralSite') or s.get('completed') or s.get('state')!='pre' or any(x in s.get('name','').lower() for x in ('cancel','postpon')): continue
            h=next(x['team'] for x in c['competitors'] if x['homeAway']=='home')
            v=next(x['team'] for x in c['competitors'] if x['homeAway']=='away')
            date=dt.datetime.fromisoformat(e['date'].replace('Z','+00:00'))
            if date<=now: continue
            out.append(dict(id=e['id'],home=h.get('displayName',''),abbr=h.get('abbreviation',''),opponent=v.get('displayName',''),time=int(date.timestamp()*1000),tbd=c.get('timeValid') is False))
        return l,out,None
    except Exception as e: return l,[],str(e)
def main():
    result={l:{'events':{},'errors':[],'successful':0} for l in paths}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for l,events,error in ex.map(lambda p:fetch(*p),[(l,i) for l in paths for i in range(27)]):
            r=result[l]
            if error:r['errors'].append(error)
            else:r['successful']+=1
            for e in events:r['events'][e['id']]=e
    for l,r in result.items():
        r['events']=sorted(r['events'].values(),key=lambda e:e['time'])
        print(l,len(r['events']),'games',r['successful'],'successful batches',len(r['errors']),'errors',flush=True)
    assert sum(len(r['events']) for r in result.values())>0,'No future games retrieved; refusing to publish empty snapshot'
    assert all(e['time']>now.timestamp()*1000 and e['home'] for r in result.values() for e in r['events'])
    pathlib.Path('roadtrip-schedules.json').write_text(json.dumps({'generated':now.isoformat(),'leagues':result},separators=(',',':')))
if __name__=='__main__':main()
