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
def native(l):
    out=[]
    def get(url):
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as r:return json.load(r)
    if l=='MLB':
        j=get('https://statsapi.mlb.com/api/v1/schedule?sportId=1&startDate='+now.date().isoformat()+'&endDate='+(now+dt.timedelta(days=370)).date().isoformat())
        for d in j['dates']:
            for g in d['games']:
                if g['status']['abstractGameState']!='Preview':continue
                date=dt.datetime.fromisoformat(g['gameDate'].replace('Z','+00:00'))
                if date<=now:continue
                out.append(dict(id=str(g['gamePk']),home=g['teams']['home']['team']['name'],abbr='',opponent=g['teams']['away']['team']['name'],time=int(date.timestamp()*1000),tbd=g['status'].get('startTimeTBD',False)))
    elif l=='NBA':
        j=get('https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json')
        for d in j['leagueSchedule']['gameDates']:
            for g in d['games']:
                if g.get('gameStatus')!=1:continue
                date=dt.datetime.fromisoformat(g['gameDateTimeUTC'].replace('Z','+00:00'))
                if date<=now:continue
                h=g['homeTeam'];a=g['awayTeam']
                out.append(dict(id=g['gameId'],home=h['teamCity']+' '+h['teamName'],abbr=h['teamTricode'],opponent=a['teamCity']+' '+a['teamName'],time=int(date.timestamp()*1000),tbd=False))
    elif l=='NHL':
        season=now.year if now.month>=7 else now.year-1
        for abbr in 'ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH'.split():
            try:
                j=get(f'https://api-web.nhle.com/v1/club-schedule-season/{abbr}/{season}{season+1}')
                for g in j['games']:
                    if g['gameState'] not in ('FUT','PRE') or g['homeTeam']['abbrev']!=abbr:continue
                    date=dt.datetime.fromisoformat(g['startTimeUTC'].replace('Z','+00:00'))
                    if date<=now:continue
                    out.append(dict(id=str(g['id']),home=g['homeTeam'].get('placeName',{}).get('default',abbr),abbr=abbr,opponent=g['awayTeam'].get('placeName',{}).get('default','')+' '+g['awayTeam'].get('commonName',{}).get('default',''),time=int(date.timestamp()*1000),tbd=g.get('gameScheduleState')!='OK'))
            except Exception as e:print('NHL',abbr,str(e),flush=True)
    elif l=='NFL':
        for year in (now.year,now.year+1):
            try:
                import csv,io
                with urllib.request.urlopen('https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv',timeout=20) as r: rows=list(csv.DictReader(io.StringIO(r.read().decode())))
                for g in rows:
                    if g['season']!=str(year) or g.get('home_score') or not g.get('gametime'):continue
                    from zoneinfo import ZoneInfo
                    date=dt.datetime.fromisoformat(g['gameday']+'T'+g['gametime']).replace(tzinfo=ZoneInfo('America/New_York'))
                    if date<=now:continue
                    out.append(dict(id=g['game_id'],home=g['home_team'],abbr=g['home_team'],opponent=g['away_team'],time=int(date.timestamp()*1000),tbd=False))
            except Exception as e:print('NFL',str(e),flush=True)
    return out
def main():
    result={l:{'events':{},'errors':[],'successful':0} for l in paths}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for l,events,error in ex.map(lambda p:fetch(*p),[(l,i) for l in paths for i in range(27)]):
            r=result[l]
            if error:r['errors'].append(error)
            else:r['successful']+=1
            for e in events:r['events'][e['id']]=e
    for l in ('MLB','NBA','NHL','NFL'):
        r=result[l]
        if not r['events']:
            try:
                games=native(l)
                if games:
                    r['events']={e['id']:e for e in games}
                    r['successful']+=1
            except Exception as e:r['errors'].append(str(e))
    for l,r in result.items():
        print(l,'sample errors',r['errors'][:3],flush=True)
        r['events']=sorted(r['events'].values(),key=lambda e:e['time'])
        print(l,len(r['events']),'games',r['successful'],'successful batches',len(r['errors']),'errors',flush=True)
    assert sum(len(r['events']) for r in result.values())>0,'No future games retrieved; refusing to publish empty snapshot'
    assert all(e['time']>now.timestamp()*1000 and e['home'] for r in result.values() for e in r['events'])
    pathlib.Path('roadtrip-schedules.json').write_text(json.dumps({'generated':now.isoformat(),'leagues':result},separators=(',',':')))
if __name__=='__main__':main()
