"""웹 브금과 전투 효과음. 원본 MP3/M4A를 브라우저가 직접 재생합니다."""
import base64
import json
import sys
import time
from pathlib import Path

ENGINE_JS = r"""
(() => {
 if(window.__gameAudio)return;
 const ctx=new (window.AudioContext||window.webkitAudioContext)({latencyHint:'playback'});
 const master=ctx.createGain(), musicGain=ctx.createGain(), sfxGain=ctx.createGain();
 const limiter=ctx.createDynamicsCompressor();
 limiter.threshold.value=-10;limiter.knee.value=18;limiter.ratio.value=10;
 master.gain.value=.75;musicGain.gain.value=.32;sfxGain.gain.value=.65;
 musicGain.connect(master);sfxGain.connect(master);master.connect(limiter);limiter.connect(ctx.destination);
 const media=new Audio();media.loop=true;media.preload='auto';
 ctx.createMediaElementSource(media).connect(musicGain);
 const a={ctx,media,buffers:{},urls:{},voices:new Set(),last:{},track:null,sequence:0,errors:[],closed:false};
 a.addSfx=(key,data)=>{
  const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  ctx.decodeAudioData(bytes.buffer).then(b=>{a.buffers[key]=b;}).catch(()=>{a.errors.push(key);console.warn('Game audio decode failed:',key);});
 };
 a.addMusic=(key,data,mime)=>{
  const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
  a.urls[key]=URL.createObjectURL(new Blob([bytes],{type:mime}));
 };
 a.tryPlay=()=>{
  if(a.closed||document.hidden)return;
  if(ctx.state==='suspended')ctx.resume().catch(()=>{});
  if(a.track&&media.paused)media.play().catch(()=>{});
 };
 a.setTrack=key=>{
  if(a.track===key)return;
  a.track=key;const seq=++a.sequence;
  const now=ctx.currentTime;
  musicGain.gain.cancelScheduledValues(now);
  musicGain.gain.setValueAtTime(musicGain.gain.value,now);
  musicGain.gain.linearRampToValueAtTime(0,now+.08);
  setTimeout(()=>{
   if(seq!==a.sequence||a.closed)return;
   media.pause();
   if(!key)return;
   media.src=a.urls[key];media.load();
   musicGain.gain.setTargetAtTime(a.musicVolume||0,ctx.currentTime,.08);
   a.tryPlay();
  },90);
 };
 a.setVolume=(values,soft)=>{
  const now=ctx.currentTime;
  master.gain.setTargetAtTime(.75*values[0]/100,now,.025);
  sfxGain.gain.setTargetAtTime(.65*values[1]/100,now,.025);
  a.musicVolume=.32*values[2]/100*(soft ? .55 : 1);
  musicGain.gain.setTargetAtTime(a.musicVolume,now,.025);
 };
 const intervals={attack:.09,blast:.14,chain:.12,levelup:.35,warning:.5};
 const volumes={attack:.3,blast:.5,chain:.38,levelup:.65,warning:.7};
 a.effects=events=>{
  for(const key of new Set(events)){
   const buffer=a.buffers[key];if(!buffer)continue;
   const now=ctx.currentTime;
   if(now-(a.last[key]??-100)<(intervals[key]||.1))continue;
   const same=[...a.voices].filter(s=>s.effectKey===key).length;
   if(same>=((key==='levelup'||key==='warning')?1:2)||a.voices.size>=12)continue;
   a.last[key]=now;
   const source=ctx.createBufferSource(),gain=ctx.createGain();
   source.effectKey=key;source.buffer=buffer;gain.gain.setValueAtTime(0,now);
   gain.gain.linearRampToValueAtTime(volumes[key]||.4,now+.008);
   gain.gain.setValueAtTime(volumes[key]||.4,now+Math.max(.009,buffer.duration-.02));
   gain.gain.linearRampToValueAtTime(0,now+buffer.duration);
   source.connect(gain);gain.connect(sfxGain);a.voices.add(source);
   source.onended=()=>{a.voices.delete(source);source.disconnect();gain.disconnect();};
   source.start();
  }
 };
 a.stopEffects=()=>{for(const s of a.voices){try{s.stop();}catch(_){}}a.voices.clear();};
 a.visibility=()=>{if(document.hidden){media.pause();a.stopEffects();}else a.tryPlay();};
 document.addEventListener('pointerdown',a.tryPlay,true);
 document.addEventListener('keydown',a.tryPlay,true);
 document.addEventListener('visibilitychange',a.visibility);
 media.addEventListener('error',()=>{a.errors.push(a.track||'music');console.warn('Game music failed:',a.track);});
 a.finish=()=>{
  a.closed=true;++a.sequence;media.pause();media.removeAttribute('src');media.load();a.stopEffects();
  document.removeEventListener('pointerdown',a.tryPlay,true);document.removeEventListener('keydown',a.tryPlay,true);
  document.removeEventListener('visibilitychange',a.visibility);
  for(const url of Object.values(a.urls))URL.revokeObjectURL(url);
  ctx.close().catch(()=>{});delete window.__gameAudio;
 };
 window.__gameAudio=a;
})();
"""


def run_js(source):
    from platform import window
    return window.eval('eval('+json.dumps(source,ensure_ascii=True)+')')


class GameAudio:
    def __init__(self, root):
        self.root=Path(root)
        self.manifest=json.loads((self.root/'manifest.json').read_text())
        self.web=sys.platform=='emscripten'
        self.started=False
        self.loaded_music=set()
        self.current_track=None
        self.last_controls=None
        self.message='브금과 효과음의 음량을 조절할 수 있습니다.'
        self.sounds={}
        self.last_effect={}
        self.frame=0

    def start(self):
        if self.started:return
        if self.web:
            run_js(ENGINE_JS)
            for key,entry in self.manifest.items():
                if entry['kind']=='sfx':
                    data=base64.b64encode((self.root/entry['file']).read_bytes()).decode('ascii')
                    run_js(f'window.__gameAudio.addSfx({json.dumps(key)},{json.dumps(data)});')
        else:
            import pygame as pg
            try:
                if not pg.mixer.get_init():pg.mixer.init(buffer=2048)
                for key,entry in self.manifest.items():
                    if entry['kind']=='sfx':
                        try:self.sounds[key]=pg.mixer.Sound(str(self.root/entry['file']))
                        except pg.error:self.message='일부 효과음은 웹에서 재생됩니다.'
            except pg.error:self.message='오디오 장치를 열지 못했습니다.'
        self.started=True

    @staticmethod
    def track_for(app):
        page=app.settings_back if app.page=='settings' else app.page
        g=app.g
        if page!='game' or g.state in ('over','clear'):return 'lobby'
        boss=any(e.boss and e.hp>0 for e in g.enemies)
        if boss or g.state in ('boss_warning','victory'):return 'boss'
        return 'stage'+str(max(1,min(3,g.stage)))

    def update(self, app):
        self.start()
        controls=(tuple(app.volume),bool(app.esc or app.tab or app.focus_pause or app.g.choices))
        if controls!=self.last_controls:
            self.last_controls=controls
            if self.web:run_js(f'window.__gameAudio.setVolume({json.dumps(app.volume)},{json.dumps(controls[1])});')
            else:self.set_native_volume(app.volume,controls[1])
        track=self.track_for(app)
        if track!=self.current_track:
            self.current_track=track
            entry=self.manifest[track]
            if self.web:
                if track not in self.loaded_music:
                    data=base64.b64encode((self.root/entry['file']).read_bytes()).decode('ascii')
                    run_js(f'window.__gameAudio.addMusic({json.dumps(track)},{json.dumps(data)},{json.dumps(entry["mime"])});')
                    self.loaded_music.add(track)
                run_js(f'window.__gameAudio.setTrack({json.dumps(track)});')
            else:
                import pygame as pg
                try:
                    pg.mixer.music.load(str(self.root/entry['file']),'mp3')
                    pg.mixer.music.play(-1)
                except pg.error:self.message='브금을 재생하지 못했습니다.'
        events=list(dict.fromkeys(app.g.audio_events));app.g.audio_events.clear()
        if app.page!='game' or app.g.state in ('over','clear'):events=[]
        if self.web:
            if events:run_js(f'window.__gameAudio.effects({json.dumps(events)});')
            self.frame+=1
            if self.frame%120==0 and run_js('window.__gameAudio.errors.length'):
                self.message='일부 음원 재생 실패: 브라우저 콘솔을 확인해 주세요.'
        else:
            self.play_native(events,app.volume)

    def set_native_volume(self, values, soft):
        import pygame as pg
        if pg.mixer.get_init():pg.mixer.music.set_volume(.32*values[0]*values[2]/10000*(.55 if soft else 1))

    def play_native(self, events, values):
        volumes={'attack':.3,'blast':.5,'chain':.38,'levelup':.65,'warning':.7}
        now=time.monotonic()
        for key in events:
            if key not in self.sounds or now-self.last_effect.get(key,-100)<.12:continue
            self.last_effect[key]=now
            sound=self.sounds[key];sound.set_volume(volumes[key]*.65*values[0]*values[1]/10000);sound.play()

    def close(self):
        if not self.started:return
        if self.web:run_js('window.__gameAudio?.finish();')
        else:
            import pygame as pg
            if pg.mixer.get_init():pg.mixer.music.stop();pg.mixer.stop()
        self.started=False
