import { RefreshCw, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { ApiError, api, query, type RequestRecord } from './api';
import { ErrorNotice, Status } from './components';

type LifecycleRecord = RequestRecord & { data: RequestRecord['data'] & {
  attempts?: number; failure?: {category:string;message:string;retryable:boolean};
  failures?: {capability?:string;server?:string;message:string}[];
}};

export function WorkflowLifecycle({actor,workspace,requestId,error,onUpdate}:{
  actor:string;workspace:string;requestId?:string|null;error?:Error|null;onUpdate:(record:RequestRecord)=>void;
}) {
  const identifier=requestId??(error instanceof ApiError?error.requestId:null);
  const [record,setRecord]=useState<LifecycleRecord|null>(null);
  const [failure,setFailure]=useState<Error|null>(null);
  const [busy,setBusy]=useState(false);
  const notify=useRef(onUpdate);
  useEffect(()=>{notify.current=onUpdate;},[onUpdate]);
  useEffect(()=>{
    setRecord(null);setFailure(null);if(!identifier)return;
    let active=true,reading=false;const controller=new AbortController();
    async function refresh(){
      if(reading||!active)return;reading=true;
      try{const response=await api<LifecycleRecord>(`/api/v1/requests/${identifier}${query(workspace)}`,actor,{signal:controller.signal});
        if(!active)return;setRecord(response);
        if(response.status!=='running'){clearInterval(timer);notify.current(response);}
      }catch(error){if(active){setFailure(error as Error);clearInterval(timer);}}
      finally{reading=false;}
    }
    const timer=setInterval(()=>void refresh(),1000);void refresh();
    return()=>{active=false;controller.abort();clearInterval(timer);};
  },[identifier,actor,workspace]);
  async function command(action:'retry'|'cancel'){
    if(!identifier)return;setBusy(true);setFailure(null);
    try{const response=await api<LifecycleRecord>(`/api/v1/requests/${identifier}/${action}${query(workspace)}`,actor,{method:'POST'});setRecord(response);notify.current(response);}
    catch(error){setFailure(error as Error);}finally{setBusy(false);}
  }
  if(!identifier)return null;
  return <section className="workflow-lifecycle" aria-label="Durable review status"><div><strong>Review lifecycle</strong>{record&&<Status value={record.status}/>}</div><code>Request: {identifier}</code>{record&&<><p aria-live="polite">{record.status==='running'?'Review is running. Cancellation prevents late results from publishing.':record.status==='partial'?'Partial review: successful facts are retained. Incomplete results cannot be approved.':record.status==='failed'?'Review failed. Its history and correlation evidence are retained.':record.status==='cancelled'?'Review cancelled. Explicit retry keeps the original request identity.':`Attempt ${record.data.attempts??1} / ${record.status}`}</p>{record.data.failure&&<p>{record.data.failure.message}</p>}{record.data.failures?.map((item,index)=><p key={index}>{item.capability??item.server}: {item.message}</p>)}{record.actor===actor&&<div>{record.status==='running'?<button className="secondary" disabled={busy} onClick={()=>command('cancel')}><X size={15}/>Cancel review</button>:['failed','partial','cancelled'].includes(record.status)&&<button className="secondary" disabled={busy} onClick={()=>command('retry')}><RefreshCw size={15}/>{busy?'Retrying review':'Retry same review'}</button>}</div>}</>}<ErrorNotice error={failure}/></section>;
}