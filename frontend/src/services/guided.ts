import api,{type AgentRun,type DiscoveryTask} from './api'
export type GuidedChoice={task_id:string;agent_id:string;mode:'trial'|'paid'}
export type GuidedStep=GuidedChoice & {task:DiscoveryTask;agent_name:string;price_units:number;charge_units:number;status:'completed'|'ready'|'pending';run:AgentRun|null}
export type GuidedPlan={id:string;request:string;configured:boolean;total_credits:number;listed_credits:number;charged_credits:number;next_task_id:string|null;steps:GuidedStep[]}
export type GuidedSummary={id:string;request:string;completed:number;total:number}
export const guidedApi={
  list:():Promise<GuidedSummary[]>=>api.get('/marketplace/guided').then(r=>r.data),
  get:(id:string):Promise<GuidedPlan>=>api.get('/marketplace/discoveries/'+id+'/guided').then(r=>r.data),
  create:(id:string,selections:GuidedChoice[]):Promise<GuidedPlan>=>api.post('/marketplace/discoveries/'+id+'/guided',{selections}).then(r=>r.data),
  inputs:(id:string,form:FormData):Promise<GuidedPlan>=>api.post('/marketplace/discoveries/'+id+'/guided/inputs',form).then(r=>r.data),
  run:(id:string,taskId:string):Promise<GuidedPlan>=>api.post('/marketplace/discoveries/'+id+'/guided/steps/'+taskId+'/run').then(r=>r.data)
}
