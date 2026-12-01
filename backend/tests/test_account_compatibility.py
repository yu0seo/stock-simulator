import asyncio
import copy
import json
import pytest
from fastapi import HTTPException
from app.core.config import settings
from app.services.game import create_account
from app.services.store import Store, store
from test_platform import client, signup


def wrapped(account=None):
    return {'schema':2,'campaign':{'id':'historical','stage':4,'cash':1234},
            'archives':[account] if account else []}


def seed(uid, data):
    with store.connect() as db:
        db.execute('INSERT INTO accounts VALUES(?,?,1)',(uid,json.dumps(data)))


def raw(uid):
    return asyncio.run(store.raw_account(uid))[0]


def test_archived_original_portfolio_reads_without_changing_campaign(client):
    uid=signup(client)['id']
    account=create_account('easy','sample')
    account['positions']={'005930':{'quantity':2,'average':70000}}
    data=wrapped(account)
    seed(uid,data)
    response=client.get('/api/portfolio')
    assert response.status_code==200
    assert response.json()['account']['positions'][0]['quantity']==2
    assert asyncio.run(store.accounts())[0]['data']==account
    assert raw(uid)==data


@pytest.mark.parametrize('action', ['trade','restart'])
def test_original_writes_preserve_historical_campaign_and_archive(client,action):
    uid=signup(client)['id']
    data=wrapped(create_account('easy','sample'))
    seed(uid,data)
    if action=='trade':
        response=client.post('/api/trades',json={'symbol':'005930','side':'buy','quantity':2})
    else:
        response=client.post('/api/game/restart',json={'difficulty':'hard'})
    assert response.status_code==200,response.text
    saved=raw(uid)
    assert saved['campaign']==data['campaign'] and saved['archives']==data['archives']
    if action=='trade':assert saved['original_account']['positions']['005930']['quantity']==2
    else:assert saved['original_account']['difficulty']=='hard'
    assert client.get('/api/portfolio').status_code==200


def test_rework_only_user_can_start_original_game_without_data_loss(client):
    uid=signup(client)['id']
    data=wrapped()
    seed(uid,data)
    assert client.get('/api/portfolio').json()['account'] is None
    assert client.post('/api/game/start',json={'difficulty':'easy'}).status_code==200
    saved=raw(uid)
    assert saved['campaign']==data['campaign'] and saved['archives']==[]
    assert saved['original_account']['difficulty']=='easy'


def test_dedicated_original_slot_takes_priority_and_is_detached():
    data=wrapped(create_account('easy','sample'))
    data['original_account']=create_account('hard','sample')
    account=Store.original_account(data)
    assert account['difficulty']=='hard'
    account['cash']=0
    assert data['original_account']['cash']>0
    data['original_account']=None
    assert Store.original_account(data) is None


def test_supabase_write_preserves_wrapper_and_rejects_stale_version(monkeypatch):
    monkeypatch.setattr(settings,'auth_mode','auto')
    monkeypatch.setattr(settings,'supabase_url','https://example.supabase.co')
    monkeypatch.setattr(settings,'supabase_anon_key','anon')
    monkeypatch.setattr(settings,'supabase_service_role_key','server-key')
    own=Store()
    data=wrapped(create_account('easy','sample'))
    writes=[]
    async def cloud(path,method='GET',payload=None,**kwargs):
        assert kwargs['admin']
        if method=='GET':return [{'data':copy.deepcopy(data),'version':4}]
        assert path=='/rest/v1/rpc/save_account'
        writes.append(payload)
        return True
    monkeypatch.setattr(own,'cloud',cloud)
    async def run():
        account,version=await own.account('user-id')
        account['cash']-=100
        await own.save('user-id',account,version)
        with pytest.raises(HTTPException) as exc:await own.save('user-id',account,version-1)
        assert exc.value.status_code==409
    asyncio.run(run())
    assert len(writes)==1
    saved=writes[0]['p_data']
    assert saved['campaign']==data['campaign'] and saved['archives']==data['archives']
    assert saved['original_account']['cash']==data['archives'][0]['cash']-100


def test_shared_ranking_projects_wrapped_accounts_with_local_auth(monkeypatch):
    monkeypatch.setattr(settings,'auth_mode','local')
    monkeypatch.setattr(settings,'supabase_url','https://example.supabase.co')
    monkeypatch.setattr(settings,'supabase_service_role_key','server-key')
    own=Store()
    async def accounts():return []
    async def cloud(path,**kwargs):
        return [
            {'user_id':'original','profiles':{'nickname':'투자자'},'data':wrapped(create_account('easy','sample'))},
            {'user_id':'historical','profiles':{'nickname':'과거투자자'},'data':wrapped()},
        ]
    monkeypatch.setattr(own,'accounts',accounts)
    monkeypatch.setattr(own,'cloud',cloud)
    rows=asyncio.run(own.ranking_accounts())
    assert len(rows)==1 and rows[0]['id']=='original'
    assert rows[0]['data']['difficulty']=='easy'
