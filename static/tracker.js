(function(){
  'use strict';
  const KEY='monitor_client_id_v4';
  function id(){try{let x=localStorage.getItem(KEY);if(!x){x=(crypto&&crypto.randomUUID?crypto.randomUUID():Date.now()+'-'+Math.random().toString(36).slice(2));localStorage.setItem(KEY,x)}return x}catch(e){return 'session-'+Date.now()+'-'+Math.random().toString(36).slice(2)}}
  const cid=id(), ua=navigator.userAgent||'';
  const browser=/Edg\//.test(ua)?'Edge':/Chrome\//.test(ua)?'Chrome':/Firefox\//.test(ua)?'Firefox':/Safari\//.test(ua)?'Safari':'Browser';
  const os=/Windows/.test(ua)?'Windows':/Mac OS/.test(ua)?'macOS':/Android/.test(ua)?'Android':/(iPhone|iPad)/.test(ua)?'iOS':/Linux/.test(ua)?'Linux':'Device';
  let name=os+' / '+browser+' · '+cid.slice(0,8); try{name=localStorage.getItem('monitor_device_name')||name;localStorage.setItem('monitor_device_name',name)}catch(e){}
  let last=Date.now();
  async function beat(){
    const now=Date.now(),delta=Math.max(0,Math.min(15,Math.round((now-last)/1000)));last=now;
    const q=new URLSearchParams({client_id:cid,device_name:name,url:location.href,visible:document.visibilityState==='visible'?'1':'0',delta:String(delta),day_key:new Date().toLocaleDateString('en-CA'),_t:String(now)});
    try{const r=await fetch('/api/presence/ping?'+q,{cache:'no-store',credentials:'same-origin'});if(!r.ok)console.warn('presence heartbeat HTTP',r.status,await r.text())}catch(e){console.warn('presence heartbeat failed',e)}
  }
  beat();setInterval(beat,10000);
  ['visibilitychange','focus','pageshow'].forEach(ev=>addEventListener(ev,beat));
  addEventListener('click',function(e){const a=e.target.closest&&e.target.closest('a');if(!a)return;fetch('/api/click',{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json'},keepalive:true,body:JSON.stringify({client_id:cid,day_key:new Date().toLocaleDateString('en-CA'),page_url:location.href,target_url:a.href,target_text:(a.innerText||a.textContent||'').trim().slice(0,500)})}).catch(()=>{})},true);
  window.__livePresence={client_id:cid,ping:beat};
})();
