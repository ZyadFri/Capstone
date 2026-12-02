import api from './api'
export type HistoryStatus='completed'|'in_progress'|'not_started'
export type HistoryKind='guided'|'workflow'|'arena'|'individual'
export type HistoryItem={id:string;kind:HistoryKind;title:string;agents:string[];completed:number;total:number;status:HistoryStatus;charged_credits:number;created_at:string;updated_at:string;href:string}
export type WorkspaceData={stats:{total_workflows:number;completed:number;in_progress:number;not_started:number;individual_runs:number;credits_spent:number;balance:number};history:HistoryItem[]}
export const workspaceApi={get:():Promise<WorkspaceData>=>api.get('/workspace').then(r=>r.data)}
