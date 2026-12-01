import api, {type AgentRun,type MarketplaceAgent} from './api'
export type Kind='workflow'|'arena'
export type NodeDraft={id:string;agent_id:string;capability:string;parents:string[];language:'French'|'Spanish'|'Arabic'}
export type StudioNode=NodeDraft & {agent_name:string;label:string;input_type:string;output_type:string;price_units:number;status:'completed'|'ready'|'waiting';run:AgentRun|null}
export type Plan={id:string;kind:Kind;title:string;approved:boolean;budget:number;total_credits:number;charged_credits:number;nodes:StudioNode[]}
export type PlanSummary=Pick<Plan,'id'|'kind'|'title'|'approved'>
export type PlanInput={title:string;text:string;budget:number;quality_weight:number;speed_weight:number;nodes:NodeDraft[]}
export type OptConfig={capability:string;input_type:string;budget:number;min_quality:number;max_latency:number;quality_weight:number;speed_weight:number}
export type OptCandidate=MarketplaceAgent & {pareto_optimal:boolean;dominated_by:string[];latency_seconds:number}
export type OptResult={candidates:OptCandidate[];frontier_ids:string[];recommended_id:string|null;eligible_count:number;basis:'catalog_estimates'}
export const studioApi={
  list:():Promise<PlanSummary[]>=>api.get('/studio/plans').then(r=>r.data),
  create:(kind:Kind,body:PlanInput):Promise<Plan>=>api.post('/studio/plans/'+kind,body).then(r=>r.data),
  get:(id:string):Promise<Plan>=>api.get('/studio/plans/'+id).then(r=>r.data),
  approve:(id:string,credits:number):Promise<Plan>=>api.post('/studio/plans/'+id+'/approve',{approved:true,expected_credits:credits}).then(r=>r.data),
  run:(id:string,nodeId:string):Promise<Plan>=>api.post('/studio/plans/'+id+'/nodes/'+nodeId+'/run').then(r=>r.data),
  optimize:(config:OptConfig):Promise<OptResult>=>api.get('/studio/optimization',{params:config}).then(r=>r.data),
}
