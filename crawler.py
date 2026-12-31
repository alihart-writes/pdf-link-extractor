#!/usr/bin/env python3
"""Conservative same-origin public HTML link crawl. Never downloads PDFs."""
import argparse, collections, csv, datetime, html, ipaddress, json, re, socket, time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit, urlunsplit, unquote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

UA = 'AutonomousArchivePDFLinkCrawler/1.0'
MAX_BYTES = 2_000_000

class StopCrawl(Exception): pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl): return None

def normalize(base, raw):
    try:
        u = urlsplit(urljoin(base, raw.strip()))
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password: return None
        if u.port not in (None, 80 if u.scheme=='http' else 443): return None
        return urlunsplit((u.scheme, u.netloc.lower(), u.path or '/', u.query, ''))
    except (ValueError, AttributeError): return None

def origin(url):
    u=urlsplit(url); return (u.scheme,u.hostname,u.port or (443 if u.scheme=='https' else 80))

def pdf_path(url):
    return unquote(urlsplit(url).path).lower().endswith('.pdf')

def public_host(url):
    host=urlsplit(url).hostname
    try:
        addresses=socket.getaddrinfo(host,None,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise StopCrawl('Non-public host or address refused.')
    except socket.gaierror as exc: raise StopCrawl('DNS lookup failed.') from exc

class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.links=[]; self.current=None; self.base=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); raw=a.get('href') if tag in ('a','area','link') else a.get('src') if tag in ('embed','iframe') else a.get('data') if tag=='object' else None
        if tag=='base' and not self.base: self.base=a.get('href')
        if raw is not None:
            item={'raw':raw,'label':a.get('title') or a.get('aria-label') or '', 'type':a.get('type',''), 'tag':tag}
            self.links.append(item)
            if tag=='a':self.current=item
    def handle_data(self,data):
        if self.current is not None:self.current['label'] += ' '+data
    def handle_endtag(self,tag):
        if tag=='a':self.current=None

def challenge(text):
    # Explicit verification titles or known challenge form markers, not casual mentions.
    return bool(re.search(r'<title[^>]*>\s*(?:verify you are human|just a moment|attention required|access denied|captcha|403 forbidden)|id=["\'](?:challenge-form|cf-challenge-running|captcha-form)["\']',text,re.I))

class Crawler:
    def __init__(self, start, delay, pages):
        self.start=start;self.delay=delay;self.pages=pages;self.last=0
        self.opener=build_opener(NoRedirect());self.rows={};self.visited=set();self.errors=[];self.blocked=0
        self.requests=0;self.duplicate_links=0;self.robots=None;self.extra_disallows=[];self.status='complete';self.reason=''
        self.scope=origin(start)
    def fetch(self,url,robots=False):
        if origin(url)!=self.scope:raise StopCrawl('Cross-origin request refused.')
        public_host(url)
        if self.last: time.sleep(max(0,self.delay-(time.monotonic()-self.last)))
        self.last=time.monotonic();self.requests+=1
        print('Request', self.requests, url, flush=True)
        request=Request(url,headers={'User-Agent':UA,'Accept':'text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1'})
        try:
            with self.opener.open(request,timeout=25) as response:
                content_type=response.headers.get_content_type()
                if not robots and content_type not in ('text/html','application/xhtml+xml'):return 'skip','',None
                if robots and content_type not in ('text/plain','text/html','application/octet-stream'):raise StopCrawl('Unsupported robots.txt format.')
                data=response.read(MAX_BYTES+1)
                if len(data)>MAX_BYTES:raise StopCrawl('Response exceeds 2 MB crawl limit.')
                text=data.decode(response.headers.get_content_charset() or 'utf-8','replace')
                if challenge(text):raise StopCrawl('Human verification or explicit access-denial page detected.')
                return 'ok',text,None
        except HTTPError as e:
            if e.code in (401,403,429,451,503):
                retry=e.headers.get('Retry-After')
                raise StopCrawl('HTTP '+str(e.code)+' access, rate or availability restriction.'+(' Retry-After: '+retry if retry else ''))
            if e.code in (301,302,303,307,308):
                new=normalize(url,e.headers.get('Location',''))
                if not new or origin(new)!=self.scope:raise StopCrawl('Cross-origin redirect refused; use permitted canonical origin.')
                return 'redirect','',new
            if robots and e.code==404:return 'missing','',None
            if robots:raise StopCrawl('robots.txt returned HTTP '+str(e.code))
            self.errors.append({'url':url,'reason':'HTTP '+str(e.code)})
            return 'skip','',None
        except (URLError, TimeoutError) as e:raise StopCrawl('Network error: '+str(e.reason if hasattr(e,'reason') else e))
    def setup_robots(self):
        root=urlunsplit((*urlsplit(self.start)[:2],'/robots.txt','',''))
        status,content,new=self.fetch(root,robots=True)
        if status=='redirect':raise StopCrawl('robots.txt redirected; use the canonical origin.')
        if status=='ok' and re.search(r'<(?:html|!doctype)',content[:500],re.I):raise StopCrawl('robots.txt returned HTML, not a verifiable policy.')
        self.robots=RobotFileParser();self.robots.parse(content.splitlines() if status=='ok' else [])
        # The stdlib parser does not fully implement wildcard/end-anchor rules.
        # Apply additional conservative disallows from applicable agent groups.
        agents=[]; group_has_rules=False
        for line in content.splitlines():
            field, sep, value=line.split('#',1)[0].partition(':')
            if not sep:continue
            field=field.strip().lower();value=value.strip()
            if field=='user-agent':
                if group_has_rules:agents=[];group_has_rules=False
                agents.append(value.lower())
            elif field in ('allow','disallow','crawl-delay','request-rate'):
                group_has_rules=True
                if field=='disallow' and value and ('*' in value or '$' in value) and any(x=='*' or x in UA.lower() for x in agents):
                    end=value.endswith('$')
                    matcher=re.escape(value[:-1] if end else value).replace(r'\*','.*')
                    self.extra_disallows.append(re.compile('^'+matcher+('$' if end else '')))
        delay=self.robots.crawl_delay(UA) or self.robots.crawl_delay('*') or 0
        rate=self.robots.request_rate(UA) or self.robots.request_rate('*')
        if rate and rate.requests:self.delay=max(self.delay,rate.seconds/rate.requests)
        self.delay=max(self.delay,delay)
        if self.delay>120:raise StopCrawl('Site requests a delay over 120 seconds; not crawling.')
    def add(self,url,item,source):
        kind='PDF-pattern' if pdf_path(url) else 'PDF-labelled candidate'
        if url in self.rows:
            self.duplicate_links+=1;return
        self.rows[url]={'url':url,'title':' '.join(item['label'].split()) or unquote(urlsplit(url).path.rsplit('/',1)[-1]) or url,
                        'classification':kind,'source':source,'validation':'URL pattern/label only; file not retrieved'}
    def run(self):
        try:
            self.setup_robots()
            queue=collections.deque([self.start]);queued={self.start}
            while queue and len(self.visited)<self.pages:
                url=queue.popleft()
                if url in self.visited:continue
                if not self.robots.can_fetch(UA,url) or any(r.search(urlsplit(url).path+('?' + urlsplit(url).query if urlsplit(url).query else '')) for r in self.extra_disallows):
                    self.blocked+=1
                    if url==self.start:raise StopCrawl('Starting page disallowed by robots.txt.')
                    continue
                self.visited.add(url)
                if pdf_path(url):
                    self.add(url,{'label':''},url);continue
                status,body,new=self.fetch(url)
                if status=='redirect':
                    if new not in queued:queue.appendleft(new);queued.add(new)
                    continue
                if status!='ok':continue
                parser=Links();parser.feed(body)
                base=normalize(url,parser.base) if parser.base else url
                for item in parser.links:
                    u=normalize(base or url,item['raw'])
                    if not u:continue
                    label=item['label']+' '+item['type']
                    if pdf_path(u) or re.search(r'\bpdf\b',label,re.I):
                        # Never request PDF targets, even if linked across origins.
                        self.add(u,item,url);continue
                    if item['tag'] not in ('a','area') or origin(u)!=self.scope:continue
                    if re.search(r'\.(?:zip|epub|mobi|jpg|jpeg|png|gif|svg|mp4|mp3|woff2?|css|js|xml|csv|docx?)$',urlsplit(u).path,re.I):continue
                    if re.search(r'/(?:login|logout|register|signup|signin|account|cart|checkout|download)(?:/|$)',urlsplit(u).path,re.I):continue
                    if u not in queued and len(queued)<self.pages*30:queue.append(u);queued.add(u)
            if queue:self.status='page_limit';self.reason='Page limit reached; results are partial.'
        except StopCrawl as exc:
            self.status='stopped';self.reason=str(exc);print('Stopped:',self.reason)
        return {'started_from':self.start,'finished_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'status':self.status,'reason':self.reason,'pages_visited':len(self.visited),'request_count':self.requests,
                'robots_disallowed':self.blocked,'delay_seconds':self.delay,'duplicate_links':self.duplicate_links,
                'errors':self.errors,'links':list(self.rows.values())}

def export(result, directory):
    out=Path(directory);out.mkdir(parents=True,exist_ok=True)
    rows=result['links']; direct=[r for r in rows if r['classification']=='PDF-pattern']
    (out/'crawl-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'pdf-links.txt').write_text(''.join(r['url']+'\n' for r in direct),encoding='utf-8')
    with (out/'pdf-index.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['title','url','classification','source','validation']);w.writeheader();w.writerows(rows)
    (out/'pdf-links.html').write_text('<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">\n<TITLE>PDF links</TITLE>\n<H1>PDF links</H1>\n<DL><p>\n'+''.join('<DT><A HREF="'+html.escape(r['url'],quote=True)+'">'+html.escape(r['title'])+'</A>\n' for r in direct)+'</DL><p>\n',encoding='utf-8')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('url');p.add_argument('--pages',type=int,default=25);p.add_argument('--delay',type=float,default=10);p.add_argument('--output',default='public');p.add_argument('--permission-confirmed',action='store_true');a=p.parse_args()
    if not a.permission_confirmed:p.error('Confirm the site permits automated crawling and publication of links.')
    u=normalize('',a.url)
    if not u or not 1<=a.pages<=100 or not 10<=a.delay<=120:p.error('Require HTTP(S), 1–100 pages, and 10–120 seconds delay.')
    result=Crawler(u,a.delay,a.pages).run();export(result,a.output)
    print('Result:',result['status'],len(result['links']),'unique PDF-related links')
if __name__=='__main__':main()
