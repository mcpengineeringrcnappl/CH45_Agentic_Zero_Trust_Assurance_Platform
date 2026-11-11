import {render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {WorkflowLifecycle} from './WorkflowLifecycle';

afterEach(()=>vi.unstubAllGlobals());

it('retains failed request identity and offers explicit retry',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({id:'request-alpha',actor:'demo-operator',status:'failed',data:{attempts:1,failure:{message:'Safe dependency outage'}}})}));
  render(<WorkflowLifecycle actor="demo-operator" workspace="workspace-east" requestId="request-alpha" onUpdate={()=>{}}/>);
  expect(await screen.findByRole('button',{name:'Retry same review'})).toBeInTheDocument();
  expect(screen.getByText('Request: request-alpha')).toBeInTheDocument();
});

it('does not expose requester cancellation to another actor',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:true,json:async()=>({id:'request-alpha',actor:'demo-operator',status:'running',data:{}})}));
  render(<WorkflowLifecycle actor="demo-admin" workspace="workspace-east" requestId="request-alpha" onUpdate={()=>{}}/>);
  await screen.findByText(/Review is running/);
  expect(screen.queryByRole('button',{name:'Cancel review'})).not.toBeInTheDocument();
});