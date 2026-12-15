"""Local stand-in for the course site: home -> lessons -> chapter test. No real platform access."""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from urllib.parse import parse_qs, urlsplit

HOME = '''<!doctype html><meta charset="utf-8"><title>home</title>
<li class="blackFont">共享课</li>
<div class="item-left-course" onclick="location.href='/study?recruitAndCourseId=1&' + location.search.slice(1)">
<div class="courseName">本地课程</div></div>'''

# marker: the test entry takes over the "current" marker when clicked (the lesson loses it).
# reload: the lesson page refreshes itself when the test tab closes, so the directory is briefly missing.
# short=N: the platform shows completion marks, and v2 needs N full plays before it counts as completed.
# stale: completion marks only change after the page is refreshed.
# autonext: the platform opens the next lesson by itself when a video ends.
# popup: every page load opens the first lesson and shows a course notice that covers the directory.
# name: the course title shown on the lesson page.
STUDY = '''<!doctype html><meta charset="utf-8"><title>study</title>
<div class="course-name"></div><div id="app"></div><canvas width="320" height="180"></canvas><video muted></video>
<button class="vjs-play-control" onclick="const v=document.querySelector('video');v.paused?v.play():v.pause()">play</button>
<button class="vjs-playback-rate">倍速</button>
<script>
const q=new URLSearchParams(location.search), LEN=+(q.get('len')||3);
const LESSONS=[['v1','1.1 课程介绍'],['v2','1.2 学习方法'],['T','章节测试'],['v3','2.1 实践练习'],['v4','2.2 课程总结']];
const canvas=document.querySelector('canvas');let f=0;
setInterval(()=>{const c=canvas.getContext('2d');c.fillStyle=++f%2?'green':'white';c.fillRect(0,0,320,180)},50);
const video=document.querySelector('video');
let base=0, startedAt=null;
const now=()=>Math.min(LEN, base+(startedAt===null?0:(performance.now()-startedAt)/1000));
Object.defineProperty(video,'currentTime',{get:now,set:v=>{base=v;startedAt=video.paused?null:performance.now();over=false}});
document.querySelector('.course-name').textContent=q.get('name')||'本地课程';
let over=false, opened=null;
const plays=id=>+(sessionStorage['plays-'+id]||0), complete=id=>plays(id)>=(id==='v2'?+q.get('short'):1);
function marks(){if(!q.get('short'))return;document.querySelectorAll('[data-video-id]').forEach(e=>{
  const id=e.dataset.videoId;e.querySelector('.mark')?.remove();
  if(plays(id))e.insertAdjacentHTML('beforeend',complete(id)?'<i class="mark finish-icon"></i>':'<i class="mark" role="progressbar" aria-valuenow="60"></i>');});}
setInterval(()=>{if(!opened||over||now()<LEN)return;over=true;sessionStorage['plays-'+opened]=plays(opened)+1;fetch('/event?played='+opened);
  if(!q.get('stale'))marks();
  if(q.get('autonext')){const all=[...document.querySelectorAll('[data-video-id]')];all[all.findIndex(e=>e.dataset.videoId===opened)+1]?.click();}
},50);
Object.defineProperty(video,'duration',{get:()=>LEN});
Object.defineProperty(video,'ended',{get:()=>now()>=LEN});
video.addEventListener('play',()=>{if(startedAt===null)startedAt=performance.now()});
video.addEventListener('pause',()=>{base=now();startedAt=null});
function load(id){base=0;startedAt=null;over=false;opened=id;video.pause();video.srcObject=canvas.captureStream(10);sessionStorage.lesson=id;
  fetch('/event?open='+id);}
function mark(id){document.querySelectorAll('[data-k]').forEach(e=>e.classList.toggle('current',e.dataset.k===id));}
function build(){
  document.querySelector('#app').innerHTML='<div class="catalog"><ul>'+LESSONS.map(([k,t])=>
    k==='T'?`<li class="test-box" data-k="T">${t}</li>`:
    `<li class="chapter-item" data-k="${k}" data-video-id="${k}"><span class="video-name">${t}</span></li>`).join('')+'</ul></div>';
  document.querySelectorAll('[data-k]').forEach(e=>e.onclick=()=>{
    if(e.dataset.k==='T'){
      if(q.get('marker'))mark('T');
      if(q.get('same')){location.href='/stuExamWeb';return;}
      const w=window.open('/stuExamWeb');
      if(q.get('reload')){const t=setInterval(()=>{if(w.closed){clearInterval(t);location.reload();}},50);}
    } else {mark(e.dataset.k);setTimeout(()=>load(e.dataset.k),200);}
  });
  if(q.get('popup'))document.body.insertAdjacentHTML('beforeend','<div class="el-overlay ss2077-custom-modal" style="position:fixed;inset:0;background:#0008"><div class="el-dialog"><header>课程提醒<i class="icon" onclick="this.closest(`.el-overlay`).remove()">X</i></header></div></div>');
  marks();const id=(!q.get('popup')&&sessionStorage.lesson)||'v1'; mark(id); load(id);
}
setTimeout(build, +(q.get('slow')||300));
// Real course pages keep requests open, so the network never becomes idle.
(function poll(){fetch('/poll').finally(()=>setTimeout(poll,10))})();
</script>'''

EXAM = '''<!doctype html><meta charset="utf-8"><title>exam</title><div id="x"></div>
<script>
fetch('/doHomework').then(r=>r.json()).then(d=>{
  if(!d.rt.examBase.workExamParts.length)return;
  document.querySelector('#x').innerHTML=`<div class="examPaper_subject"><div class="subject_type"><span>【单选题】</span></div>
  <div class="subject_node"><div class="nodeLab"><div class="label"><span class="mr10">A.</span><div class="node_detail">甲</div></div></div></div></div>
  <button onclick="fetch('/event?submit=1')">提交作业</button>`;
});
</script>'''


class MockSite:
    def __init__(self, exam_done=False):
        site = self
        self.events = []
        self.exam_done = exam_done

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, body, kind='text/html; charset=utf-8'):
                data = body.encode()
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                url = urlsplit(self.path)
                try:
                    if url.path == '/event':
                        site.events.append(next((k, v[0]) for k, v in parse_qs(url.query).items()))
                        self.send('ok')
                    elif url.path == '/poll':
                        time.sleep(0.4)
                        self.send('ok')
                    elif url.path == '/doHomework':
                        parts = [] if site.exam_done else [{'questionDtos': [{
                            'questionType': {'name': '单选题'}, 'name': '模拟题',
                            'questionOptions': [{'id': 1, 'content': '甲'}]}]}]
                        self.send(json.dumps({'rt': {'examBase': {'workExamParts': parts}}}), 'application/json')
                    else:
                        self.send({'/study': STUDY, '/stuExamWeb': EXAM}.get(url.path, HOME))
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/'

    def opened(self):
        return [value for kind, value in self.events if kind == 'open']

    def plays(self):
        """每一节从头播到尾的次数"""
        return dict(Counter(value for kind, value in self.events if kind == 'played'))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
