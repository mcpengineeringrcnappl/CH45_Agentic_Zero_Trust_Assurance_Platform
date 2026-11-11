import { ArrowRight, Database, FileCheck2, LoaderCircle, Server, ShieldCheck, Workflow } from 'lucide-react';
import { ApiError, humanize } from './api';

export function ErrorNotice({error,retry}:{error:Error|null;retry?:()=>void}) {
  if (!error) return null;
  return <div className="error" role="alert"><div><strong>{error instanceof ApiError ? humanize(error.category) : 'Request failed'}</strong><p>{error.message}</p>{error instanceof ApiError&&<code>Correlation: {error.correlation}</code>}</div>{retry&&(!(error instanceof ApiError)||error.retryable)&&<button className="secondary" onClick={retry}>Retry</button>}</div>;
}
export function Loading(){return <div className="loading" role="status"><LoaderCircle className="spin" size={19}/>Retrieving authorized context</div>;}
export function Status({value}:{value:string}) {return <span className={`status ${value}`}><span/>{humanize(value)}</span>;}
export function Flow(){const steps=[{icon:Workflow,label:'Host & schema'},{icon:Server,label:'MCP boundary'},{icon:Database,label:'Scoped context'},{icon:ShieldCheck,label:'Policy check'},{icon:FileCheck2,label:'Review & evidence'}];return <div className="flow" role="img" aria-label="Request flow: host and schema, MCP boundary, scoped context, policy check, review and evidence">{steps.map((step,index)=><div key={step.label}><span className="flow-icon"><step.icon size={21}/></span><small>0{index+1}</small><strong>{step.label}</strong>{index<steps.length-1&&<ArrowRight className="flow-arrow" size={16}/>}</div>)}</div>;}
export function Facts({value}:{value:unknown}) {
  if (value===null||typeof value!=='object') return <span className="fact-value">{String(value)}</span>;
  if(Array.isArray(value)) return <div className="fact-array">{value.map((item,index)=><div key={index}><Facts value={item}/></div>)}</div>;
  return <dl className="facts">{Object.entries(value).map(([name,item])=><div key={name}><dt>{humanize(name)}</dt><dd><Facts value={item}/></dd></div>)}</dl>;
}