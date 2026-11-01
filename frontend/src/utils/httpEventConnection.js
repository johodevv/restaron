// Authenticated streaming fallback for networks which stall WebSocket upgrades.
export function openHttpEventConnection({ url, token, onState, onMessage, onDenied,
  fetcher = fetch, later = setTimeout, cancelLater = clearTimeout }) {
  let disposed=false, controller, retry, deadline, attempt=0;
  const clearDeadline=()=>{cancelLater(deadline);deadline=undefined;};
  const arm=ms=>{clearDeadline();deadline=later(()=>controller?.abort(),ms);};
  async function connect() {
    if(disposed)return;
    controller=new AbortController();arm(12000);
    try {
      const response=await fetcher(url,{headers:{Authorization:`Bearer ${token}`,Accept:'text/event-stream'},
        cache:'no-store',signal:controller.signal});
      if(disposed)return;
      if(response.status===401||response.status===403){disposed=true;clearDeadline();onDenied(response.status===401?4401:4403);return;}
      if(!response.ok||!response.body)throw new Error('Event stream unavailable');
      const reader=response.body.getReader(), decoder=new TextDecoder();
      let buffer='',ready=false;
      while(!disposed){
        const {done,value}=await reader.read();if(done)break;
        if(ready)arm(45000);
        buffer+=decoder.decode(value,{stream:true});
        let end;
        while((end=buffer.indexOf('\n\n'))>=0){
          const frame=buffer.slice(0,end);buffer=buffer.slice(end+2);
          for(const line of frame.split('\n')){
            if(!line.startsWith('data:'))continue;
            let data;try{data=JSON.parse(line.slice(5).trim())}catch{continue;}
            if(!data||typeof data!=='object')continue;
            if(!ready){ready=true;attempt=0;arm(45000);onState(true);}
            if(data.type!=='ping'&&data.type!=='pong')onMessage(data);
          }
        }
        if(buffer.length>2*1024*1024)throw new Error('Event frame too large');
      }
    }catch{}finally{
      clearDeadline();controller?.abort();
      if(!disposed){onState(false);retry=later(connect,Math.min(1000*2**attempt++,15000));}
    }
  }
  void connect();
  return {dispose(){disposed=true;cancelLater(retry);clearDeadline();controller?.abort();}};
}
