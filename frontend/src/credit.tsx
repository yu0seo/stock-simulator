import React,{useEffect,useRef,useState} from 'react';
import {AlertTriangle,ArrowLeft,ArrowRight,Coins,CreditCard,X} from 'lucide-react';
import {Account,api,Config,CreditPreview,Funding,Stock} from './api';

const won=(n:number)=>Math.round(n).toLocaleString('ko-KR')+'원';
const rate=(n:number)=>(n*100).toFixed(0)+'%';

export function DebtPanel({account,onRepay,onCreditRepay}:{account:Account;onRepay:()=>void;onCreditRepay:()=>void}){
  return <div className="panel debt-panel"><div className="section-heading"><h2>대출과 이자</h2><span className="tag">두 가지 이자를 따로 확인하세요</span></div>
    <section className="debt-section"><h3>난이도별 대출 <span>연 {rate(account.rate)}</span></h3><dl className="detail-list">
      <div><dt>남은 대출 원금</dt><dd>{won(account.principal)}</dd></div><div><dt>누적 대출 이자</dt><dd>{won(account.interest)}</dd></div><div><dt>하루 대출 이자</dt><dd>{won(account.loan_daily_interest)}</dd></div>
    </dl><button className="btn secondary full" onClick={onRepay}>대출 상환하기 <ArrowRight size={15}/></button></section>
    <section className="debt-section"><h3>신용융자 <span>연 {rate(account.credit_rate)}</span></h3><dl className="detail-list">
      <div><dt>남은 신용융자 원금</dt><dd>{won(account.credit_principal)}</dd></div><div><dt>누적 신용융자 이자</dt><dd>{won(account.credit_interest)}</dd></div><div><dt>하루 신용융자 이자</dt><dd>{won(account.credit_daily_interest)}</dd></div><div><dt>신용융자 한도 / 추가 융자 가능액</dt><dd>{won(account.credit_limit)} / {won(account.credit_available)}</dd></div><div><dt>현금 + 신용 매수 가능 금액</dt><dd>{won(account.credit_buying_power)}</dd></div>
    </dl><p className="fineprint">기본 한도는 시작 자금 {won(account.credit_collateral)} ÷ {rate(account.credit_ratio)}, 10만원 단위 버림이에요. 신용 매수는 현금과 융자를 한 주문에 함께 사용하고, 추가 융자 가능액은 현재 현금에 따라 달라져요.</p>
    <button className="btn secondary full" onClick={onCreditRepay} disabled={account.credit_principal+account.credit_interest<=0}>신용융자 상환하기 <ArrowRight size={15}/></button></section>
    <dl className="detail-list debt-totals"><div><dt>누적 이자 합계</dt><dd>{won(account.total_interest)}</dd></div><div><dt>하루 예상 이자 합계</dt><dd>{won(account.daily_interest)}</dd></div><div><dt>여정 종료까지</dt><dd>{account.days_left}일</dd></div></dl>
    <p className="fineprint">두 이자는 실제 경과 시간에 따라 각각 쌓이며 표시 금액은 원 단위로 반올림해요. 신용 주식을 팔면 해당 수량의 원금·이자를 매도대금과 현금으로 자동 상환해요. 부족액은 신용 잔액으로 남고, 남은 원금에는 이자가 계속 발생해요.</p>
  </div>;
}

export function OrderPanel({stock,account,config,onOrder}:{stock:Stock;account:Account|null;config?:Config;onOrder:(side:string,quantity:number,funding:Funding,token?:string)=>Promise<void>}){
  const [side,setSide]=useState('buy');
  const [quantity,setQuantity]=useState('1');
  const [sellFunding,setSellFunding]=useState<Funding>('cash');
  const [step,setStep]=useState<'choice'|'risk'|null>(null);
  const [preview,setPreview]=useState<CreditPreview>();
  const [acknowledged,setAcknowledged]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const dialog=useRef<HTMLDivElement>(null);
  const previousFocus=useRef<HTMLElement|null>(null);
  const holding=account?.positions.find(p=>p.symbol===stock.symbol);
  const qty=Number(quantity),total=Number.isFinite(qty)?qty*stock.price:0;
  const cashQuantity=holding?.cash_quantity??0,creditQuantity=holding?.credit_quantity??0;
  const held=sellFunding==='cash'?cashQuantity:creditQuantity;
  const marketClosed=config?.market_mode==='toss'&&!config.market_open;
  useEffect(()=>{setQuantity('1');setStep(null);setError('');setSellFunding('cash');},[stock.symbol]);
  useEffect(()=>{
    if(side!=='sell')return;
    if(sellFunding==='cash'&&!cashQuantity&&creditQuantity)setSellFunding('credit');
    if(sellFunding==='credit'&&!creditQuantity&&cashQuantity)setSellFunding('cash');
  },[side,cashQuantity,creditQuantity,sellFunding]);
  useEffect(()=>{
    if(!step){previousFocus.current=null;return;}
    const previous=document.activeElement as HTMLElement;
    if(!previousFocus.current)previousFocus.current=previous;
    dialog.current?.querySelector<HTMLElement>('button:not(:disabled)')?.focus();
    return()=>{previousFocus.current?.focus();};
  },[step]);
  const close=()=>{if(!busy){setStep(null);setPreview(undefined);setAcknowledged(false);setError('');}};
  async function execute(funding:Funding,token?:string){
    setBusy(true);setError('');
    try{await onOrder(side,qty,funding,token);setStep(null);setPreview(undefined);setAcknowledged(false);}
    catch(e){setError((e as Error).message);if(funding==='credit'&&side==='buy'){setStep('choice');setPreview(undefined);setAcknowledged(false);}}
    finally{setBusy(false);}
  }
  async function showRisk(){
    setBusy(true);setError('');setAcknowledged(false);
    try{const result=await api<CreditPreview>('/trades/preview',{symbol:stock.symbol,side:'buy',quantity:qty,funding:'credit'});if(result.credit_used===0){await execute('cash');return;}setPreview(result);setStep('risk');}
    catch(e){setError((e as Error).message);}
    finally{setBusy(false);}
  }
  return <>
    <form className="order-panel" inert={!!step} onSubmit={async e=>{e.preventDefault();setError('');if(side==='buy'&&account){setStep('choice');return;}await execute(side==='sell'?sellFunding:'cash');}}>
      <h3>모의 주문</h3><div className="segmented order-tabs"><button type="button" className={side==='buy'?'selected buy-tab':''} onClick={()=>{setSide('buy');setError('');}}>매수</button><button type="button" className={side==='sell'?'selected sell-tab':''} onClick={()=>{setSide('sell');setError('');}}>매도</button></div>
      {side==='sell'&&<div className="sell-funding"><span>매도할 보유분</span><div className="segmented"><button type="button" className={sellFunding==='cash'?'selected':''} onClick={()=>setSellFunding('cash')}>현금 {cashQuantity}주</button><button type="button" className={sellFunding==='credit'?'selected':''} onClick={()=>setSellFunding('credit')}>신용 {creditQuantity}주</button></div></div>}
      <dl className="detail-list compact"><div><dt>현금 + 신용 매수 가능 금액</dt><dd>{won(account?.credit_buying_power??0)}</dd></div><div><dt>보유 현금</dt><dd>{won(account?.cash??0)}</dd></div><div><dt>추가 융자 가능액</dt><dd>{won(account?.credit_available??0)}</dd></div><div><dt>보유 수량</dt><dd>현금 {cashQuantity}주 · 신용 이용 {creditQuantity}주</dd></div></dl>
      <label>주문 수량<div className="quantity-input"><input type="number" min="1" max="1000000" step="1" required value={quantity} onChange={e=>setQuantity(e.target.value)} aria-label="주문 수량"/><span>주</span></div></label>
      <div className="quantity-shortcuts">{[1,5,10].map(n=><button type="button" key={n} onClick={()=>setQuantity(String(n))}>{n}주</button>)}<button type="button" onClick={()=>setQuantity(String(side==='buy'?Math.floor((account?.cash??0)/stock.price):held))}>{side==='buy'?'현금 최대':'최대'}</button></div>
      {side==='buy'&&<button type="button" className="text-btn credit-max" onClick={()=>setQuantity(String(Math.floor((account?.credit_buying_power??0)/stock.price)))}>현금 + 신용으로 최대 수량</button>}
      <div className="order-total"><span>예상 주문 금액</span><strong>{won(total)}</strong></div>
      {error&&!step&&<p className="form-error" role="alert">{error}</p>}
      <button className={'btn full '+(side==='buy'?'buy-button':'sell-button')} disabled={busy||qty<=0||!Number.isInteger(qty)||marketClosed}>{busy?'처리 중…':`${side==='buy'?'매수':'매도'}하기`}</button>
      <p className="fineprint">{side==='buy'?'매수하기를 누르면 현금·신용융자 중 선택할 수 있어요.':'신용 보유분은 매도와 함께 해당 원금·이자를 자동 상환해요.'}<br/>조회 시세로 체결하는 모의 주문이에요.{marketClosed&&' 정규장 종료로 주문이 제한돼요.'}</p>
    </form>
    {step&&<div className="credit-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)close();}}>
      <div className="credit-dialog" role={step==='risk'?'alertdialog':'dialog'} aria-modal="true" aria-labelledby="credit-order-title" ref={dialog} onKeyDown={e=>{
        if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close();}
        if(e.key==='Tab'){e.stopPropagation();const els=Array.from(dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled)')??[]);const first=els[0],last=els[els.length-1];if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}
      }}>
        <button className="icon-btn credit-close" aria-label="매수 선택 닫기" disabled={busy} onClick={close}><X size={20}/></button>
        {step==='choice'?<>
          <span className="modal-kicker">매수 방식 선택</span><h2 id="credit-order-title">어떤 자금으로 매수할까요?</h2><p className="modal-description">{stock.name} {qty}주 · 예상 {won(total)}</p>
          <button className="funding-choice" disabled={busy||total>(account?.cash??0)} onClick={()=>execute('cash')}><Coins size={23}/><span><strong>현금으로 매수</strong><small>사용 가능한 현금 {won(account?.cash??0)}</small></span><ArrowRight size={18}/></button>
          <button className="funding-choice" disabled={busy||total>(account?.credit_buying_power??0)||!(account?.credit_available)} onClick={showRisk}><CreditCard size={23}/><span><strong>현금 + 신용융자로 매수</strong><small>합산 매수 가능 {won(account?.credit_buying_power??0)} · 융자 연 {rate(account?.credit_rate??.09)}</small></span><ArrowRight size={18}/></button>
          <p className="fineprint">현금 선택 시 바로 주문해요. 신용융자는 손실과 이자 안내를 확인한 후 주문해요.</p>
        </>:preview&&<>
          <span className="credit-warning-icon"><AlertTriangle size={27}/></span><h2 id="credit-order-title">빌린 돈으로 투자하면<br/>손실과 이자가 함께 남아요</h2>
          <p className="modal-description">{stock.name} {preview.quantity}주 · 총 매수 {won(preview.amount)}</p>
          <div className="credit-funding-breakdown"><div><span>사용할 현금</span><strong>{won(preview.cash_used)}</strong></div><span aria-hidden="true">+</span><div><span>실제 빌릴 금액</span><strong>{won(preview.credit_used)}</strong></div></div>
          <div className="credit-loss"><span>이번 매수분의 주가가 5% 하락하면</span><strong>−{won(preview.loss_at_five_percent)}</strong><p>이번에 사용하는 현금 대비 <b>{preview.loss_rate_of_cash.toFixed(2)}%</b>, 초기 자기자본 대비 <b>{preview.loss_rate_of_initial.toFixed(2)}%</b> 손실이에요.</p><p>현금 {won(preview.cash_used)}만 투자했을 때의 손실 {won(preview.unleveraged_loss_at_five_percent)}보다 <b>{won(preview.additional_loss_at_five_percent)}</b> 더 잃게 돼요.</p></div>
          <dl className="detail-list"><div><dt>매수 후 남는 현금</dt><dd>{won(preview.cash_after)}</dd></div><div><dt>매수 후 추가 융자 가능액</dt><dd>{won(preview.remaining_after)}</dd></div><div><dt>매수 후 현금 + 신용 매수 가능액</dt><dd>{won(preview.buying_power_after)}</dd></div><div><dt>신용융자 이자율</dt><dd>연 {rate(preview.annual_rate)}</dd></div><div><dt>실제 빌릴 금액의 하루 이자</dt><dd>+{won(preview.additional_daily_interest)}</dd></div><div><dt>기존 난이도 대출 하루 이자</dt><dd>{won(preview.loan_daily_interest)}</dd></div><div><dt>기존 신용융자 하루 이자</dt><dd>{won(preview.credit_daily_interest)}</dd></div><div><dt>매수 후 하루 이자 합계</dt><dd>{won(preview.total_daily_interest_after)}</dd></div></dl>
          <p className="credit-explanation">현금과 융자를 함께 써서 주식을 매수해요. 연 {rate(preview.annual_rate)} 이자는 실제 빌린 금액에만 적용되며, 손실 예시에는 이자가 포함되지 않았어요. 주가가 내려도 융자 원금과 이자는 갚아야 해요. 하루 이자는 원 단위로 반올림한 예상값이에요.</p>
          <label className="checkbox-label credit-ack"><input type="checkbox" checked={acknowledged} onChange={e=>setAcknowledged(e.target.checked)}/>손실 가능성과 두 종류의 이자 부담을 확인했어요.</label>
          <div className="credit-actions"><button className="btn secondary" disabled={busy} onClick={()=>{setStep('choice');setPreview(undefined);}}><ArrowLeft size={15}/>다시 선택</button><button className="btn buy-button" disabled={busy||!acknowledged} onClick={()=>execute('credit',preview.preview_token)}>{busy?'체결 중…':'확인하고 신용 매수'}</button></div>
        </>}
        {error&&<p className="form-error" role="alert">{error}</p>}
      </div>
    </div>}
  </>;
}
