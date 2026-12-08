"""Generate crawler-readable sharing pages on every Pages deployment."""
from pathlib import Path
from html import escape
from urllib.parse import urlencode, urlparse
import json, re, hashlib, shutil, subprocess, tempfile, os, time
ROOT=Path(__file__).resolve().parents[1]
BASE='https://bacbaqui-web.github.io/daily-k/'
IMAGE_DEADLINE=time.monotonic()+90
def key(value):
 h=14695981039346656037
 for b in value.encode(): h=((h^b)*1099511628211)&((1<<64)-1)
 return f'{h:016x}'
def slug(id,comic=False):
 m=re.fullmatch(r'aagag-(\d+)(?:-\d+)?',id)
 return ('c' if comic else '')+(m[1] if m else 's'+key(id))
def safe(url):
 return isinstance(url,str) and urlparse(url).scheme in ('https','http') and bool(urlparse(url).netloc)
def image(story):
 candidates=[story.get('coverImage'),story.get('videoPosterUrl'),story.get('imageUrl')]
 candidates += [i.get('url') if isinstance(i,dict) else i for i in story.get('bodyImages',story.get('images',[]))]
 candidates += [s.get('imageUrl') for s in story.get('sources',[])]
 return next((x for x in candidates if safe(x)),BASE+'share-default.png')
def hosted_image(url,root):
 # Cache public representative images only, never the whole image bundle.
 if urlparse(url).hostname!='i.aagag.com' or not os.environ.get('CACHE_SHARE_IMAGES'):return url
 digest=hashlib.sha256(url.encode()).hexdigest()[:24]
 cache=root/'.share-cache';cache.mkdir(exist_ok=True)
 cached=next(iter(cache.glob(digest+'.*')),None)
 if not cached and time.monotonic()>IMAGE_DEADLINE:return url
 if not cached:
  with tempfile.TemporaryDirectory() as tmp:
   body=Path(tmp)/'body';headers=Path(tmp)/'headers'
   result=subprocess.run(['curl','--fail','--silent','--show-error','--max-time','5','--max-filesize','5000000','--dump-header',str(headers),'--output',str(body),url],capture_output=True)
   mime=re.findall(r'content-type:\s*([^;\s]+)',headers.read_text().lower()) if headers.exists() else []
   extensions={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp','image/gif':'.gif'}
   if result.returncode or not mime or mime[-1] not in extensions:
    print('Preview image unavailable:',url,flush=True);return BASE+'share-default.png'
   cached=cache/(digest+extensions[mime[-1]]);shutil.copyfile(body,cached)
 dest=root/'docs/share-images'/cached.name;dest.parent.mkdir(exist_ok=True);shutil.copyfile(cached,dest)
 return BASE+'share-images/'+cached.name
def render(title,description,img,url,target):
 e=escape
 # JSON escapes '<' so external text cannot close the script element.
 redirect=json.dumps(target,ensure_ascii=False).replace('<','\\u003c')
 return f'''<!doctype html><html lang="ko" prefix="og: https://ogp.me/ns#"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)} · 데일리케이</title><link rel="canonical" href="{e(url,quote=True)}">
<meta property="og:type" content="article"><meta property="og:site_name" content="데일리케이">
<meta property="og:title" content="{e(title,quote=True)}"><meta property="og:description" content="{e(description,quote=True)}">
<meta property="og:image" content="{e(img,quote=True)}"><meta property="og:image:alt" content="{e(title,quote=True)}">
<meta property="og:url" content="{e(url,quote=True)}"><meta name="description" content="{e(description,quote=True)}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title,quote=True)}">
<meta name="twitter:description" content="{e(description,quote=True)}"><meta name="twitter:image" content="{e(img,quote=True)}">
<script>location.replace({redirect})</script></head><body><main><h1>{e(title)}</h1><p>{e(description)}</p><a href="{e(target,quote=True)}">게시물 보기</a></main></body></html>'''
def generate(root=ROOT):
 data=root/'docs/data'; pages={}; identities={}
 def add(name,story,params,identity):
  if name in identities and identities[name]!=identity:raise ValueError('Share URL collision: '+name)
  identities[name]=identity
  title=story['title']
  description=story.get('originalText') or story.get('excerpt') or ' '.join(story.get('summary',[]))
  description=' '.join(description.split())[:180] or f"{title} · 데일리케이에서 게시물을 확인하세요."
  target=BASE+'?'+urlencode(params)
  pages[name]=render(title,description,hosted_image(image(story),root),BASE+'p/'+name+'/',target)
 # Only the latest rolling feed is eligible; old posts remain subject to retention.
 index=json.loads((data/'community/index.json').read_text())
 if index.get('editions'):
  brief=json.loads((data/'community'/index['editions'][0]['path']).read_text())
  for s in brief['stories']:
   add(slug(s['id']),s,{'tab':'tagged' if s.get('category')=='ㅇㅎㅂ' else 'humor','story':s['id']},s['id'])
 feed=json.loads((data/'feed.json').read_text())
 for s in feed.get('comicPosts',[]):
  id=re.sub(r'^(aagag-\d+)-\d+$',r'\1',s['id'])
  add(slug(id,True),s,{'tab':'comics','story':id},id)
 for path in sorted((data/'news').glob('*/*.json')):
  brief=json.loads(path.read_text())
  for s in brief.get('stories',[]):
   identity=f"{brief['date']}/{brief['edition']}/{s['id']}"
   params={'tab':'news','date':brief['date'],'edition':brief['edition'],'story':s['id']}
   if brief.get('archive'):params['archive']='1'
   add('n'+key(identity),s,params,identity)
 for name,html in pages.items():
  dest=root/'docs/p'/name/'index.html';dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(html)
 print(f'Sharing pages: {len(pages)}')
 return pages
if __name__=='__main__':generate()
