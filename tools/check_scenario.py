"""Offline checks for the Russia Divided start, Python 3.9+, no game or packages required."""
from pathlib import Path
from collections import Counter
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return (ROOT / path).read_text(encoding='utf-8-sig')

def value(key, text):
    result = re.search(r'\b' + key + r'\s*=\s*"?([\w.]+)', text)
    assert result, (key, text[:100])
    return result[1]

def body(key, text):
    result = re.search(r'\b' + key + r'\s*=\s*\{([^{}]+)\}', text)
    assert result, (key, text[:100])
    return result[1]

def unique(mapping, key, val):
    assert key not in mapping, (key, val)
    mapping[key] = val

def check():
    for folder in ('common', 'history', 'map/strategicregions', 'interface'):
        for path in (ROOT/folder).rglob('*'):
            if path.suffix not in ('.txt', '.gfx'):
                continue
            text = re.sub(r'"[^"\n]*"|#[^\n]*', '', read(path))
            level = 0
            for br in re.findall('[{}]', text):
                level += 1 if br == '{' else -1
                assert level >= 0, path
            assert not level, path

    loc = {}
    for lang in ('russian','english'):
        langloc = {}
        path = ROOT/f'localisation/{lang}/replace/rd_l_{lang}.yml'
        assert path.read_bytes()[:3] == b'\xef\xbb\xbf'
        header,*rows = read(path).splitlines()
        assert header == f'l_{lang}:'
        for line in rows:
            entry = re.fullmatch(r' (\w+):0 "([^"]+)"', line)
            assert entry, line
            unique(langloc, entry[1], entry[2])
        if loc:
            assert loc.keys() == langloc.keys()
        loc = langloc

    tags = {}
    for tag, file in re.findall(r'^(\w{3}) = "([^"]+)"', read('common/country_tags/00_countries.txt'),re.M):
        unique(tags, tag, read('common/'+file))
    assert len(tags) == 42
    province, colors = {}, {}
    for row in read('map/definition.csv').splitlines():
        i,r,g,b,kind,*_ = row.split(';')
        if int(i):
            unique(province,int(i),kind)
            unique(colors,bytes([int(b),int(g),int(r)]),int(i))
    bmp = (ROOT/'map/provinces.bmp').read_bytes()
    offset, = struct.unpack_from('<I',bmp,10)
    w,h,_,depth = struct.unpack_from('<iiHH',bmp,18)
    assert depth==24 and w%256==h%256==0
    def pixel(x,y):
        pos = offset + 3*(int(x)+w*int(y))
        return colors[bmp[pos:pos+3]]

    strategic = {}
    for path in (ROOT/'map/strategicregions').glob('*.txt'):
        text = read(path)
        sid = int(value('id', text))
        assert value('name',text) in loc
        for p in body('provinces',text).split():
            unique(strategic,int(p),sid)
    assert strategic.keys()==province.keys()
    by_prov, states, owners, points = {},{}, {}, {}
    for path in (ROOT/'history/states').glob('*.txt'):
        text = read(path)
        sid = int(value('id',text))
        ids = list(map(int,body('provinces',text).split()))
        unique(states,sid,ids)
        assert len({strategic[p] for p in ids}) == 1
        assert value('name',text) in loc
        for p in ids:
            unique(by_prov,p,sid)
        if sid == 1:
            continue
        tag = value('owner',text)
        assert tag in tags and value('add_core_of',text)==tag
        unique(owners,tag,sid)
        vp = re.findall(r'victory_points\s*=\s*\{\s*(\d+)\s+\d+',text)
        assert vp, tag
        for point in vp:
            assert int(point) in ids and 'VICTORY_POINTS_'+point in loc
            unique(points,int(point),sid)
    assert by_prov.keys()=={i for i,k in province.items() if k!='sea'}
    assert set(states)==set(range(1,len(states)+1))
    assert owners.keys()==tags.keys()
    for file in ['airports','rocketsites']:
        for s,p in re.findall(r'(\d+) = \{ (\d+) \}',read('map/'+file+'.txt')):
            assert by_prov[int(p)]==int(s)
    counts = Counter()
    for row in read('map/buildings.txt').splitlines():
        sid,k,x,_,y,_,ref = row.split(';')
        p = int(ref) if k=='floating_harbor' else pixel(float(x),float(y))
        assert by_prov[p]==int(sid),row
        counts[k]+=1

    groups = {}
    specs=read('common/ideologies/00_ideologies.txt')
    for match in re.finditer(r'^    (\w+) = \{\n(.*?)^    \}',specs,re.M|re.S):
        unique(groups,match[1],set(re.findall(r'^            (rd_\w+) = \{',match[2],re.M)))
    assert len(groups)==12
    gfx=read('interface/zz_RD.gfx')
    for file in re.findall(r'texturefile = "([^"]+)"',gfx):
        assert (ROOT/file).read_bytes()[:4] == b'DDS ', file
    flags=set()
    active={}
    for tag in tags:
        for folder,width,height in [('',82,52),('medium/',41,26),('small/',10,7)]:
            f=(ROOT/f'gfx/flags/{folder}{tag}.tga').read_bytes()
            assert f[2]==2 and struct.unpack_from('<HHB',f,12)==(width,height,24)
            if not folder:
                flags.add(f)
        hst=read('history/countries/'+tag+' - RD.txt')
        assert int(value('capital',hst)) == owners[tag]
        group=value('ruling_party',hst)
        active[tag]=group
        votes={k:int(v) for k,v in re.findall(r'(\w+)\s*=\s*(\d+)',body('set_popularities',hst))}
        assert sum(votes.values())==100 and votes.keys()<=groups.keys()
        assert votes[group]==max(votes.values())
        char=read('common/characters/RD_'+tag+'.txt')
        assert value('recruit_character',hst)+' = {' in char
        assert value('ideology',char) in groups[group]
        assert value('large',char) in gfx and value('name',char) in loc
        for key in [tag,tag+'_'+group,tag+'_'+group+'_party',value('desc',char)]:
            assert key in loc, key
    assert len(flags)==len(tags)
    start=read('common/bookmarks/rd_1991.txt')
    assert value('date',start)=='1991.10.1.12' and value('date',start) in read('common/defines/RD_dates.lua')
    assert value('default_country',start) in active
    for tag,history,key in re.findall(r'(\w{3}) = \{ history = (\w+) ideology = (\w+)',start):
        assert active[tag]==key and history in loc
    print('Countries',len(tags),'flags',len(flags)*3,'groups',len(groups),'types',sum(map(len,groups.values())))
    print('States',len(states),'strategic regions',len(set(strategic.values())),'provinces',len(province))
    print('Assigned land',sum(len(states[s]) for s in owners.values()),'VPs',len(points),'building positions',sum(counts.values()))
    print('Static checks passed. Run a separate in-game smoke test with HOI4.')
if __name__=='__main__':
    check()
