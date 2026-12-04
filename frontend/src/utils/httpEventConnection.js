// Authenticated streaming fallback for networks which stall WebSocket upgrades.
export function openHttpEventConnection({ url, token, onState, onMessage, onDenied, onAlive = () => {},
  fetcher = fetch, later = setTimeout, cancelLater = clearTimeout, now = Date.now }) {
  let disposed=false, paused=false, controller, retry, deadline, attempt=0, generation=0, lastResume=-Infinity, lastManualRetry=-Infinity;
  const clearDeadline=()=>{cancelLater(deadline);deadline=undefined;};
  async function connect() {
    if(disposed||paused)return;
    cancelLater(retry);retry=undefined;
    const currentGeneration=++generation;
    const currentController=controller=new AbortController();
    const active=()=>!disposed&&!paused&&generation===currentGeneration;
    const arm=ms=>{clearDeadline();deadline=later(()=>{if(active())currentController.abort();},ms);};
    arm(12000);
    try {
      const response=await fetcher(url,{headers:{Authorization:`Bearer ${token}`,Accept:'text/event-stream'},
        cache:'no-store',signal:currentController.signal});
      if(!active())return;
      if(response.status===401||response.status===403){disposed=true;clearDeadline();onDenied(response.status===401?4401:4403);return;}
      if(!response.ok||!response.body)throw new Error('Event stream unavailable');
      const reader=response.body.getReader(), decoder=new TextDecoder();
      let buffer='',ready=false;
      while(active()){
        const {done,value}=await reader.read();if(done)break;
        if(!active())break;
        if(ready)arm(45000);
        buffer+=decoder.decode(value,{stream:true});
        let end;
        while((end=buffer.indexOf('\n\n'))>=0){
          const frame=buffer.slice(0,end);buffer=buffer.slice(end+2);
          for(const line of frame.split('\n')){
            if(!line.startsWith('data:'))continue;
            let data;try{data=JSON.parse(line.slice(5).trim())}catch{continue;}
            if(!data||typeof data!=='object')continue;
            onAlive();
            if(!ready){ready=true;attempt=0;arm(45000);onState(true);}
            if(data.type!=='ping'&&data.type!=='pong')onMessage(data);
          }
        }
        if(buffer.length>2*1024*1024)throw new Error('Event frame too large');
      }
    }catch{}finally{
      currentController.abort();
      if(active()){
        clearDeadline();onState(false);retry=later(connect,Math.min(1000*2**attempt++,15000));
      }
    }
  }
  const restart=()=>{
    paused=false;attempt=0;
    // Retire before aborting: an old reader must not clear the new deadline.
    generation++;cancelLater(retry);clearDeadline();controller?.abort();
    onState(false);void connect();
  };
  void connect();
  return {
    pause(){
      if(disposed||paused)return;
      paused=true;generation++;cancelLater(retry);clearDeadline();controller?.abort();onState(false);
    },
    resume(){
      if(disposed||(!paused&&now()-lastResume<1000))return;
      lastResume=now();restart();
    },
    retryNow(){
      if(disposed||(!paused&&now()-lastManualRetry<1000))return;
      lastManualRetry=now();restart();
    },
    dispose(){disposed=true;generation++;cancelLater(retry);clearDeadline();controller?.abort();},
  };
}
