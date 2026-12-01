import asyncio
from fastapi import HTTPException
from app.services.market import market
from app.services.store import store
from app.core.config import settings
from test_platform import client,signup


MESSAGE='토스증권 Open API의 허용 IP 등록과 이용 권한을 확인해주세요.'


async def unavailable():
    raise HTTPException(502,MESSAGE)


def test_configuration_preserves_all_difficulties_when_toss_is_unavailable(client,monkeypatch):
    monkeypatch.setattr(market,'trading_open',unavailable)
    response=client.get('/api/config')
    assert response.status_code==200
    config=response.json()
    assert config['market_open'] is False and config['market_error']==MESSAGE
    assert {k:d['loan'] for k,d in config['difficulties'].items()}=={
        'easy':10000000,'normal':30000000,'hard':50000000}
    assert [config['initial_capital']+config['difficulties'][k]['loan'] for k in ['easy','normal','hard']]==[20000000,40000000,60000000]


def test_market_outage_does_not_change_login_session_or_hard_account(client,monkeypatch):
    uid=signup(client)['id']
    assert client.post('/api/game/start',json={'difficulty':'hard'}).status_code==200
    before=asyncio.run(store.raw_account(uid))
    assert client.post('/api/auth/logout',json={}).status_code==200
    monkeypatch.setattr(market,'trading_open',unavailable)
    monkeypatch.setattr(market,'quotes',unavailable)
    response=client.post('/api/auth/login',json={'email':'learner@example.com','password':'study-test-password'})
    assert response.status_code==200 and response.json()['user']['id']==uid
    assert client.get('/api/portfolio').status_code==502
    assert client.get('/api/auth/me').json()['id']==uid
    assert client.get('/api/config').status_code==200
    after=asyncio.run(store.raw_account(uid))
    assert after==before
    assert after[0]['difficulty']=='hard' and after[0]['cash']==60000000


def test_outage_configuration_uses_configured_equity_instead_of_example_amount(client,monkeypatch):
    monkeypatch.setattr(settings,'initial_capital',17000000)
    monkeypatch.setattr(market,'trading_open',unavailable)
    config=client.get('/api/config').json()
    assert config['initial_capital']==17000000
    assert config['initial_capital']+config['difficulties']['hard']['loan']==67000000
