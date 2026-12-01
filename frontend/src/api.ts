export type User = {id:string;nickname:string};
export type Valuation = {symbol:string;price:number;per:number|null;pbr:number|null;source:string;year:string|null;as_of:string|null;statement:string|null;eps:number|null;bps:number|null;eps_source?:string|null;bps_source?:string|null;per_reason:string|null;pbr_reason:string|null;filing_url:string|null};
export type Stock = {symbol:string;name:string;sector:string;color:string;price:number;change:number|null;per:number|null;pbr:number|null;source:string;updated_at:string;valuation?:Valuation};
export type Config = {market_mode:string;auth_mode:string;financial_mode:string;initial_capital:number;game_days:number;market_open:boolean;market_error?:string|null;poll_seconds:number;difficulties:Record<string,{label:string;loan:number;rate:number}>};
export type Funding = 'cash'|'credit';
export type Position = {symbol:string;name:string;quantity:number;average:number;price:number;value:number;profit:number;color:string;cash_quantity:number;credit_quantity:number;cash_average:number;credit_average:number;credit_principal:number;credit_interest:number};
export type Trade = {id:string;symbol:string;side:string;quantity:number;price:number;amount:number;created_at:number;funding?:Funding;cash_used?:number;credit_used?:number;principal_repaid?:number;interest_repaid?:number};
export type Account = {difficulty:string;initial:number;cash:number;principal:number;rate:number;interest:number;rewards:number;positions:Position[];trades:Trade[];completed:string[];source:string;net_assets:number;profit:number;return_rate:number;daily_interest:number;days_left:number;status:string;started_at:number;ends_at:number;stock_value:number;credit_collateral:number;credit_ratio:number;credit_rate:number;credit_limit:number;credit_available:number;credit_buying_power:number;credit_principal:number;credit_interest:number;credit_daily_interest:number;loan_daily_interest:number;total_principal:number;total_interest:number};
export type CreditPreview = {symbol:string;quantity:number;price:number;amount:number;credit_limit:number;credit_available:number;credit_buying_power:number;credit_principal:number;credit_interest:number;credit_daily_interest:number;remaining_after:number;cash_used:number;credit_used:number;cash_after:number;buying_power_after:number;annual_rate:number;collateral:number;collateral_ratio:number;initial_capital:number;loss_at_five_percent:number;loss_rate_of_initial:number;loss_rate_of_cash:number;unleveraged_loss_at_five_percent:number;additional_loss_at_five_percent:number;additional_daily_interest:number;loan_daily_interest:number;total_daily_interest_after:number;preview_token:string};
export type Lesson = {id:string;title:string;category:string;minutes:number;reward:number;text:string;question:string;options:string[]};
export type Rank = {id:string;nickname:string;rank:number;difficulty:string;return_rate:number;net_assets:number;completed:number};
export async function api<T>(path:string,body?:unknown):Promise<T>{
  const url='/api'+path;
  let r:Response;
  try{
    r=await fetch(url,{method:body===undefined?'GET':'POST',credentials:'include',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  }catch{
    throw new Error('백엔드에 접속할 수 없어요. start.cmd를 실행하고 http://127.0.0.1:8000 에서 다시 열어주세요.');
  }
  // A plain-text 500 is an application error, not evidence that the server is off.
  const data:unknown=await r.json().catch(()=>null);
  if(!r.ok){
    if(data&&typeof data==='object'&&'detail' in data&&typeof data.detail==='string')throw new Error(data.detail);
    if([502,503,504].includes(r.status))throw new Error(`백엔드 응답을 받지 못했어요. 실행 창의 오류를 확인해주세요. (HTTP ${r.status}, ${url})`);
    if(r.status>=500)throw new Error(`서버 내부 처리 중 오류가 발생했어요. 실행 창의 오류를 확인해주세요. (HTTP ${r.status}, ${url})`);
    throw new Error(`요청을 처리하지 못했어요. (HTTP ${r.status}, ${url})`);
  }
  if(data===null)throw new Error(`API 대신 잘못된 응답을 받았어요. start.cmd를 실행하고 http://127.0.0.1:8000 에서 다시 열어주세요. (${url})`);
  return data as T;
}
